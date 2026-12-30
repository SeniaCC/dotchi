# dotchi · どっち？

> 同一句话，两个 skill 都想接。到底哪个？

给 Claude Code 用的 skill 冲突检查。装了新 skill，它会看看有没有和已有的撞上：重名、触发词相同、描述重叠、引用失效。

どっち（dotchi）是日语“哪一个？”的意思。

## 安装

```bash
git clone https://github.com/SeniaCC/dotchi.git ~/.claude/skills/dotchi
```

需要 Python 3，不用装其他东西。在 macOS 上测试过。

## 使用

对 Claude 说“检查 skill 冲突”，或者“这两个 skill 会不会打架”。

也可以自己运行脚本，不写名字就检查全部：

```bash
python3 ~/.claude/skills/dotchi/scripts/dotchi.py <skill 名>
```

## 开启自动检查（可选）

只安装 skill 不会自动检查。想在新增 skill 时自动提醒，对 Claude 说“按 dotchi 的 README 帮我开启自动触发”，或者自己把下面的内容合并进 `~/.claude/settings.json`（已有的 hook 要保留）：

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$HOME/.claude/skills/dotchi/scripts/dotchi.py\" --hook",
            "timeout": 10
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Write|Edit|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$HOME/.claude/skills/dotchi/scripts/dotchi.py\" --hook",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

开启后，每次打开会话，以及 Claude 写文件或运行命令之后，会快速比对一次 skill 清单。有新增或描述改动才提醒，同一改动只提醒一次。第一次运行只建立记录，不提醒。

不想要了，删掉这两段配置就行。

## 检查范围

- Claude：`~/.claude/skills` 和已启用的插件
- Codex：`~/.codex/skills` 和 `~/.agents/skills`。在 Codex 里新增的 skill，会在下次打开 Claude 时发现。

## 局限

- 脚本只比较文字，意思相同但用词不同的要靠 Claude 判断。
- 脚本看不到 Claude 自带的 skill，也不检查项目文件夹里的 skill。
- 发现冲突只给建议，不会擅自修改你已有的 skill。
- 只读取本机文件，不联网。

## 搭配

[danshari](https://github.com/SeniaCC/danshari)：归档半年没用过的 skill。
