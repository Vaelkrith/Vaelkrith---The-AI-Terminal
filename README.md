# Vaelkrith - AI Terminal

A production-grade terminal shell with AI built in. Runs real commands with intelligent assistance.

## Install

```bash
pip install -r requirements.txt
python vaelkrith.py
```

Or install as a global command:
```bash
pip install -e .
vaelkrith
```

## Usage

All normal commands work. AI is available through shortcuts:

| Command | Action |
|---------|--------|
| `?<query>` | Ask AI anything (weather, code, concepts) |
| `><task>` | AI generates a command, confirm to run |
| `!!` | Explain last command output |
| `!fix` | Fix last failed command |
| `alias set <name> <cmd>` | Create command shortcut |
| `alias list` | Show all aliases |
| `/status` | Show usage stats |
| `/activate <key>` | Activate Pro license |

## Features

- Real-time streaming output
- Auto error diagnosis
- Weather, news, and web search
- Response caching (saves API calls)
- Command history with cross-session memory
- Git branch in prompt
- Project detection (Node, Python, Rust, Go, Docker, .NET)
- Alias system
- Free tier (25 queries/day) and Pro tier (unlimited)
- System tray with auto-start on Windows

## Tiers

| | Free | Pro |
|---|---|---|
| AI queries/day | 25 | Unlimited |
| Command execution | Unlimited | Unlimited |
| Error diagnosis | Included | Included |
| Response caching | Included | Included |
| Web search (weather/news) | Included | Included |
| Priority model | - | Coming soon |
| Team sharing | - | Coming soon |

## Config

Environment variables:
```
VAELKRITH_GROQ_API_KEY=your_key
VAELKRITH_GROQ_MODEL=llama-3.1-8b-instant
```

## License

MIT
