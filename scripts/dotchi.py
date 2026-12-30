#!/usr/bin/env python3
"""检查 skill 之间的冲突。--hook：发现新增或描述改动时，给 Claude 一条提醒。"""
import glob, hashlib, json, os, re, sys, tempfile

HOME = os.environ.get("SKILL_HOME") or os.path.expanduser("~")
STATE = os.path.join(HOME, ".claude/dotchi-state.json")
WATCH = {"claude": ".claude/skills", "codex": ".codex/skills", "agents": ".agents/skills"}


def parse(path):
    """读取 frontmatter 里的 name 和 description，支持单行、引号和折行写法。"""
    with open(path, errors="ignore") as fh:
        text = fh.read()
    m = re.match(r"\ufeff?---\s*\n(.*?)\n---\s*(\n|$)", text, re.S)
    out, key = {}, None
    for line in (m.group(1).split("\n") if m else []):
        k = re.match(r"([A-Za-z_-]+):\s*(.*)$", line)
        if k:
            key = k.group(1)
            out[key] = "" if re.fullmatch(r"[>|][+-]?", k.group(2).strip()) else k.group(2).strip()
        elif key and line.startswith((" ", "\t")):
            out[key] = (out[key] + " " + line.strip()).strip()
    return {k: v.strip("\"'") for k, v in out.items()}, text


def item(where, path, prefix=""):
    meta, text = parse(path)
    folder = os.path.basename(os.path.dirname(path))
    return dict(where=where, folder=folder, name=prefix + (meta.get("name") or folder), raw=meta.get("name", ""),
                desc=meta.get("description", ""), path=path, text=text)


def own():
    out = []
    for where, rel in WATCH.items():
        for p in sorted(glob.glob(os.path.join(HOME, rel, "*", "SKILL.md"))):
            try:
                out.append(item(where, p))
            except OSError:
                pass
    return out


def plugins():
    def load(rel):
        try:
            with open(os.path.join(HOME, rel)) as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}
    enabled = load(".claude/settings.json").get("enabledPlugins", {})
    out = []
    for pid, inst in load(".claude/plugins/installed_plugins.json").get("plugins", {}).items():
        if enabled.get(pid) is not True:
            continue
        for i in inst if isinstance(inst, list) else [inst]:
            for p in glob.glob(os.path.join(i.get("installPath", "/nonexistent"), "skills", "*", "SKILL.md")):
                out.append(item("plugin", p, pid.split("@")[0] + ":"))
    return out


def hook():
    raw = "" if sys.stdin.isatty() else sys.stdin.read()
    try:
        event = json.loads(raw).get("hook_event_name") or "PostToolUse"
    except ValueError:
        event = "PostToolUse"
    now = {f'{s["where"]}/{s["folder"]}': hashlib.sha256((s["raw"] + "\0" + s["desc"]).encode()).hexdigest()[:16]
           for s in own() if s["desc"]}  # 还没写完描述的先不提醒
    try:
        with open(STATE) as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = None
    if now == old:
        return
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(STATE))
    with os.fdopen(fd, "w") as fh:
        json.dump(now, fh, indent=1)
    os.replace(tmp, STATE)
    if old is None:  # 第一次运行只建立记录
        return
    changed = sorted(k for k in now if old.get(k) != now[k])
    # 文件夹名来自外部，只放行普通字符
    names = [k for k in changed if re.fullmatch(r"[\w./-]{1,100}", k)]
    if names:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext":
              "检测到新增 skill 或描述有改动：" + "、".join(names) +
              "。请使用 dotchi 检查它们与其他 skill 是否冲突；先完成用户当前的任务，再简短告知结果。"}},
              ensure_ascii=False))


def grams(s):
    s = re.sub(r"[^\w\u4e00-\u9fff]+", " ", s.lower())
    zh = re.sub(r"[^\u4e00-\u9fff]", " ", s)
    g = {w[i:i + 2] for w in zh.split() for i in range(len(w) - 1)}
    stop = {"the", "and", "for", "use", "when", "with", "this", "that", "user", "from", "any", "not", "into", "skill"}
    return (g - {"用于", "用户", "户说", "使用", "时使"}) | {w for w in re.findall(r"[a-z]{3,}", s) if w not in stop}


def quoted(s):
    return {q.strip().lower() for q in re.findall(r"[“「\"]([^”」\"]{2,40})[”」\"]", s)}


def audience(s):
    return {"claude": {"claude"}, "plugin": {"claude"}, "codex": {"codex"}, "agents": {"codex"}}[s["where"]]


def report(targets):
    mine, rest = own(), plugins()
    every = mine + rest
    focus = [s for s in mine if not targets or s["folder"] in targets or s["name"] in targets]
    missing = [t for t in targets if not any(t in (s["folder"], s["name"]) for s in focus)]
    must, maybe, seen = [f"没找到 skill：{t}" for t in missing], [], set()
    for s in focus:
        label = f'{s["where"]}/{s["folder"]}'
        if not s["raw"] or not s["desc"]:
            must.append(f"{label}：缺少 name 或 description")
        elif s["raw"] != s["folder"]:
            must.append(f'{label}：name 写的是 {s["raw"]}，与文件夹名不一致')
        for ref in sorted(set(re.findall(r"(?:~|/Users/[^/\s`]+)/(\.(?:claude|codex|agents)/skills/[\w-]+/SKILL\.md)", s["text"]))):
            if not os.path.exists(os.path.join(HOME, ref)):
                must.append(f"{label}：引用的 ~/{ref} 不存在")
        for o in every:
            pair = frozenset((s["path"], o["path"]))
            if len(pair) == 1 or pair in seen:
                continue
            seen.add(pair)
            other = o["name"] if o["where"] == "plugin" else f'{o["where"]}/{o["folder"]}'
            if s["folder"] == o["folder"] and o["where"] != "plugin":
                if s["text"] != o["text"]:
                    maybe.append((2, f"{label} 与 {other}：同一 skill 的两份，内容不一致"))
                continue
            if not audience(s) & audience(o):
                continue
            if s["name"].split(":")[-1] == o["name"].split(":")[-1]:
                must.append(f"{label} 与 {other}：重名")
            a, b = grams(s["desc"]), grams(o["desc"])
            sim = len(a & b) / min(len(a), len(b)) if a and b else 0
            same = quoted(s["desc"]) & quoted(o["desc"])
            if same or sim >= 0.2:
                yields = o["folder"] in s["desc"] or s["folder"] in o["desc"]
                maybe.append((sim + len(same), f"{label} 与 {other}：描述重合 {sim:.0%}"
                              + (f'，相同触发词：{"、".join(sorted(same))}' if same else "")
                              + ("（描述里已写明分工）" if yields else "")))
    print(f"检查了 {len(focus)} 个 skill，对照 {len(every)} 个（含插件 {len(rest)} 个）\n\n必须处理：")
    print("\n".join("- " + x for x in must) or "- 无")
    print("\n需要判断：")
    print("\n".join("- " + t for _, t in sorted(maybe, reverse=True)) or "- 无")


if __name__ == "__main__":
    if "--hook" in sys.argv:
        try:
            hook()
        except Exception as e:  # hook 出错不能影响正常工作
            print(f"dotchi: {e}", file=sys.stderr)
    else:
        report([a for a in sys.argv[1:] if not a.startswith("-")])
