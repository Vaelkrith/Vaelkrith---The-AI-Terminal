"""
Vaelkrith - AI Terminal
A production-grade terminal shell with integrated AI assistance.
"""

import os
import sys
import subprocess
import time
import json
import signal
import shutil
import re
from pathlib import Path
from datetime import datetime

import httpx
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.theme import Theme
import colorama

colorama.init()

# ─── Configuration ───────────────────────────────────────────────────────────

GROQ_API_KEY = os.environ.get("VAELKRITH_GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("VAELKRITH_GROQ_MODEL", "llama-3.1-8b-instant")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

DATA_DIR = Path.home() / ".vaelkrith"
DATA_DIR.mkdir(exist_ok=True)
HISTORY_FILE = DATA_DIR / "history.json"
CACHE_FILE = DATA_DIR / "cache.json"
USAGE_FILE = DATA_DIR / "usage.json"
ALIASES_FILE = DATA_DIR / "aliases.json"
SNIPPETS_FILE = DATA_DIR / "snippets.json"

VERSION = "0.2.0"
FREE_DAILY_QUERIES = 25
PRO_DAILY_QUERIES = 999999

# ─── Console Setup ───────────────────────────────────────────────────────────

theme = Theme({
    "info": "cyan",
    "warn": "yellow",
    "err": "bold red",
    "ok": "green",
    "ai": "blue",
    "ai.h": "bold blue",
    "dim": "dim white",
    "cmd": "bold white",
})

console = Console(theme=theme, highlight=False)


# ─── Project Detection ───────────────────────────────────────────────────────

PROJECT_MARKERS = {
    "package.json": "node", "requirements.txt": "python",
    "pyproject.toml": "python", "Cargo.toml": "rust",
    "go.mod": "go", "pom.xml": "java", "Makefile": "make",
    "Dockerfile": "docker", "docker-compose.yml": "docker", ".sln": "dotnet",
}


def detect_project(cwd: str) -> dict | None:
    path = Path(cwd)
    for marker, ptype in PROJECT_MARKERS.items():
        if (path / marker).exists():
            name = path.name
            if ptype == "node" and (path / "package.json").exists():
                try:
                    name = json.loads((path / "package.json").read_text()).get("name", path.name)
                except Exception:
                    pass
            return {"type": ptype, "name": name}
    return None


# ─── Memory ──────────────────────────────────────────────────────────────────

class Memory:
    def __init__(self):
        self.commands = []
        self.load()

    def load(self):
        if HISTORY_FILE.exists():
            try:
                self.commands = json.loads(HISTORY_FILE.read_text()).get("cmds", [])[-200:]
            except Exception:
                self.commands = []

    def save(self):
        try:
            HISTORY_FILE.write_text(json.dumps({"cmds": self.commands[-200:]}))
        except Exception:
            pass

    def add(self, cmd: str, exit_code: int, cwd: str, output: str = ""):
        self.commands.append({
            "c": cmd, "e": exit_code, "d": cwd,
            "o": output[:500], "t": datetime.now().isoformat()
        })
        self.save()

    def recent(self, n=10):
        return [c["c"] for c in self.commands[-n:]]


# ─── Usage Tracking (Free/Pro Tier) ──────────────────────────────────────────

class UsageTracker:
    """Track daily AI queries. Free tier: 25/day. Pro: unlimited."""

    def __init__(self):
        self.data = {"date": "", "count": 0, "tier": "free"}
        self.load()

    def load(self):
        if USAGE_FILE.exists():
            try:
                self.data = json.loads(USAGE_FILE.read_text())
            except Exception:
                pass

    def save(self):
        USAGE_FILE.write_text(json.dumps(self.data))

    def can_query(self) -> bool:
        today = datetime.now().strftime("%Y-%m-%d")
        if self.data["date"] != today:
            self.data["date"] = today
            self.data["count"] = 0
            self.save()
        limit = PRO_DAILY_QUERIES if self.data["tier"] == "pro" else FREE_DAILY_QUERIES
        return self.data["count"] < limit

    def increment(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if self.data["date"] != today:
            self.data["date"] = today
            self.data["count"] = 0
        self.data["count"] += 1
        self.save()

    def remaining(self) -> int:
        limit = PRO_DAILY_QUERIES if self.data["tier"] == "pro" else FREE_DAILY_QUERIES
        return max(0, limit - self.data["count"])

    def is_pro(self) -> bool:
        return self.data["tier"] == "pro"

    def activate_pro(self, key: str) -> bool:
        # Placeholder for license validation
        if key and len(key) > 8:
            self.data["tier"] = "pro"
            self.save()
            return True
        return False


# ─── Response Cache ──────────────────────────────────────────────────────────

class Cache:
    """Cache AI responses to avoid redundant API calls."""

    def __init__(self, max_size: int = 100):
        self.max_size = max_size
        self.entries = {}
        self.load()

    def load(self):
        if CACHE_FILE.exists():
            try:
                self.entries = json.loads(CACHE_FILE.read_text())
            except Exception:
                self.entries = {}

    def save(self):
        # Keep only recent entries
        if len(self.entries) > self.max_size:
            items = sorted(self.entries.items(), key=lambda x: x[1].get("ts", 0))
            self.entries = dict(items[-self.max_size:])
        CACHE_FILE.write_text(json.dumps(self.entries))

    def get(self, key: str) -> str | None:
        entry = self.entries.get(key)
        if entry:
            # Cache valid for 1 hour
            if time.time() - entry.get("ts", 0) < 3600:
                return entry["val"]
        return None

    def set(self, key: str, value: str):
        self.entries[key] = {"val": value, "ts": time.time()}
        self.save()


# ─── Aliases ─────────────────────────────────────────────────────────────────

class Aliases:
    """User-defined command shortcuts."""

    def __init__(self):
        self.data = {}
        self.load()

    def load(self):
        if ALIASES_FILE.exists():
            try:
                self.data = json.loads(ALIASES_FILE.read_text())
            except Exception:
                self.data = {}

    def save(self):
        ALIASES_FILE.write_text(json.dumps(self.data, indent=2))

    def set(self, name: str, command: str):
        self.data[name] = command
        self.save()

    def get(self, name: str) -> str | None:
        return self.data.get(name)

    def remove(self, name: str):
        self.data.pop(name, None)
        self.save()

    def list_all(self) -> dict:
        return self.data


# ─── Teachable Memory (User Preferences) ────────────────────────────────────

PREFS_FILE = DATA_DIR / "preferences.json"


class Preferences:
    """Permanent user corrections and preferences that shape all future AI responses."""

    def __init__(self):
        self.rules = []
        self.load()

    def load(self):
        if PREFS_FILE.exists():
            try:
                self.rules = json.loads(PREFS_FILE.read_text()).get("rules", [])
            except Exception:
                self.rules = []

    def save(self):
        PREFS_FILE.write_text(json.dumps({"rules": self.rules}, indent=2))

    def add(self, rule: str):
        if rule not in self.rules:
            self.rules.append(rule)
            self.save()

    def remove(self, index: int):
        if 0 <= index < len(self.rules):
            self.rules.pop(index)
            self.save()

    def get_context(self) -> str:
        if not self.rules:
            return ""
        return "User preferences (ALWAYS follow these):\n" + "\n".join(f"- {r}" for r in self.rules)


# ─── AI Engine ───────────────────────────────────────────────────────────────

SYS_CHAT = """You are Vaelkrith, a terminal AI assistant. Rules:
- Max 4-5 lines. Terminal space is limited.
- Be direct. No filler. No "I'm an AI" disclaimers.
- Answer the question with facts. If you have web results, use them.
- If you genuinely cannot answer, say so in one line.
- No sign-offs like "let me know if you need more".
- For code questions, include the command."""

SYS_CMD = """Convert the request to a PowerShell command. Rules:
- Output ONLY the raw command. Nothing else.
- No markdown. No backticks. No explanation.
- If destructive, prefix line with: # WARNING:
- ALWAYS respect user preferences listed in context."""

SYS_AGENT = """You are an AI agent planning a multi-step task in PowerShell on Windows.
Given a complex task, break it into numbered steps. For each step, provide ONLY the command.
Format:
1. <command>
2. <command>
3. <command>
Rules:
- No explanations. Only numbered commands.
- Each line is one executable command.
- If a step could fail, it's fine — the system handles errors.
- Max 10 steps.
- ALWAYS respect user preferences."""

SYS_DIAG = """Diagnose this terminal error. Rules:
- Line 1: What went wrong.
- Line 2: The fix command.
- Nothing else."""


def ai_call(messages: list[dict], max_tokens: int = 250) -> str:
    # Generate cache key from last user message
    cache_key = None
    for m in reversed(messages):
        if m["role"] == "user":
            cache_key = m["content"][:100]
            break

    # Check cache
    if cache_key and _cache:
        cached = _cache.get(cache_key)
        if cached:
            return cached

    # Check usage
    if _usage and not _usage.can_query():
        return f"Daily limit reached ({FREE_DAILY_QUERIES} queries). Upgrade to Pro for unlimited access: vaelkrith --activate <key>"

    try:
        resp = httpx.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": GROQ_MODEL, "messages": messages, "temperature": 0.2, "max_tokens": max_tokens},
            timeout=20.0,
        )
        resp.raise_for_status()
        result = resp.json()["choices"][0]["message"]["content"]

        # Save to cache and increment usage
        if cache_key and _cache:
            _cache.set(cache_key, result)
        if _usage:
            _usage.increment()

        return result
    except httpx.TimeoutException:
        return "[timeout] Check your connection."
    except Exception as e:
        return f"[error] {e}"


# Module-level instances (initialized in main)
_cache: Cache | None = None
_usage: UsageTracker | None = None
_prefs: Preferences | None = None


def web_search(query: str) -> str:
    """Fetch real-time data: weather via wttr.in, news via Google News RSS, general via DuckDuckGo."""
    # Weather
    weather_kw = ["weather", "temperature", "forecast", "rain", "sunny", "humid"]
    if any(w in query.lower() for w in weather_kw):
        location = query.lower()
        stopwords = {"what", "is", "the", "weather", "temperature", "forecast",
                     "rain", "sunny", "humid", "in", "at", "for", "of", "today",
                     "current", "whats", "how", "tell", "me", "about", "show",
                     "get", "check", "like", "right", "now"}
        words = [w for w in re.split(r'\s+', location) if w not in stopwords and len(w) > 1]
        location = " ".join(words).strip()
        if location:
            try:
                r = httpx.get(f"https://wttr.in/{location}?format=%l:+%C+%t+%h+%w", timeout=5)
                if r.status_code == 200 and "Unknown" not in r.text:
                    return r.text.strip()
            except Exception:
                pass

    # News
    news_kw = ["news", "headlines", "update"]
    if any(w in query.lower() for w in news_kw):
        stopwords = {"news", "headlines", "latest", "recent", "update", "give",
                     "me", "about", "the", "what", "is", "are", "show", "tell",
                     "any", "on", "of", "in", "reccent", "current"}
        words = [w for w in re.split(r'\s+', query.lower()) if w not in stopwords and len(w) > 1]
        topic = "+".join(words).strip("+") if words else "world"
        try:
            r = httpx.get(f"https://news.google.com/rss/search?q={topic}&hl=en&gl=US",
                          timeout=8, follow_redirects=True)
            if r.status_code == 200:
                titles = re.findall(r'<title>(.*?)</title>', r.text)[2:6]
                if titles:
                    return "Recent headlines:\n" + "\n".join(f"- {t}" for t in titles)
        except Exception:
            pass

    # General via DuckDuckGo
    try:
        r = httpx.get("https://api.duckduckgo.com/",
                      params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}, timeout=8)
        d = r.json()
        if d.get("AbstractText"):
            return d["AbstractText"][:400]
        if d.get("Answer"):
            return d["Answer"]
        topics = d.get("RelatedTopics", [])
        return "\n".join(t.get("Text", "")[:120] for t in topics[:3] if isinstance(t, dict) and t.get("Text"))
    except Exception:
        return ""


def ai_ask(query: str, context: str = "", use_web: bool = False) -> str:
    web_data = ""
    if use_web:
        web_data = web_search(query)

    msgs = [{"role": "system", "content": SYS_CHAT}]
    if web_data:
        msgs.append({"role": "user", "content": f"[Web data]\n{web_data}"})
        msgs.append({"role": "assistant", "content": "Got it."})
    if context:
        msgs.append({"role": "user", "content": f"[Context] {context}"})

    if use_web and not web_data:
        msgs.append({"role": "user", "content": f"{query}\n\n(No web results available. Answer from your knowledge or say you cannot provide real-time data.)"})
    else:
        msgs.append({"role": "user", "content": query})
    return ai_call(msgs, 250)


def ai_translate(task: str, cwd: str, project: dict = None) -> str:
    ctx = f"CWD: {cwd} | Shell: PowerShell"
    if project:
        ctx += f" | Project: {project['type']}"
    if _prefs and _prefs.get_context():
        ctx += f"\n{_prefs.get_context()}"
    msgs = [
        {"role": "system", "content": SYS_CMD},
        {"role": "user", "content": f"[{ctx}]\n{task}"},
    ]
    return ai_call(msgs, 150)


def ai_diagnose(cmd: str, error: str, cwd: str) -> str:
    msgs = [
        {"role": "system", "content": SYS_DIAG},
        {"role": "user", "content": f"$ {cmd}\n{error[:600]}"},
    ]
    return ai_call(msgs, 120)


def ai_explain(cmd: str, output: str) -> str:
    msgs = [
        {"role": "system", "content": SYS_CHAT},
        {"role": "user", "content": f"Explain briefly:\n$ {cmd}\nOutput: {output[:500]}"},
    ]
    return ai_call(msgs, 200)


def ai_plan_steps(task: str, cwd: str, project: dict = None) -> list[str]:
    """Agent mode: plan multi-step execution."""
    ctx = f"CWD: {cwd} | Shell: PowerShell"
    if project:
        ctx += f" | Project: {project['type']}"
    if _prefs and _prefs.get_context():
        ctx += f"\n{_prefs.get_context()}"
    msgs = [
        {"role": "system", "content": SYS_AGENT},
        {"role": "user", "content": f"[{ctx}]\nTask: {task}"},
    ]
    raw = ai_call(msgs, 500)
    # Parse numbered steps
    steps = []
    for line in raw.strip().split("\n"):
        line = line.strip()
        # Remove numbering like "1. " or "1) "
        cleaned = re.sub(r'^\d+[\.\)]\s*', '', line)
        if cleaned and not cleaned.startswith("#"):
            steps.append(cleaned)
    return steps


def ai_pipe(cmd_output: str, instruction: str) -> str:
    """Pipe command output into AI for analysis/transformation."""
    msgs = [
        {"role": "system", "content": SYS_CHAT},
        {"role": "user", "content": f"Command output:\n```\n{cmd_output[:1500]}\n```\n\n{instruction}"},
    ]
    return ai_call(msgs, 300)


# ─── Shell Execution ─────────────────────────────────────────────────────────

INTERACTIVE = {"python", "python3", "node", "irb", "vim", "nvim", "nano",
               "less", "more", "ssh", "cmd", "powershell", "pwsh", "wsl"}


def run_command(cmd: str, cwd: str) -> tuple[str, int, float]:
    start = time.time()
    output = []
    try:
        proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NoLogo", "-Command", cmd],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=cwd, text=True, bufsize=1, env=os.environ.copy(),
        )
        for line in iter(proc.stdout.readline, ''):
            sys.stdout.write(line)
            sys.stdout.flush()
            output.append(line)
        proc.wait()
        return ''.join(output), proc.returncode, time.time() - start
    except KeyboardInterrupt:
        proc.kill()
        print()
        return "Interrupted.", -1, time.time() - start
    except Exception as e:
        return str(e), -1, time.time() - start


def run_interactive(cmd: str, cwd: str) -> int:
    try:
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NoLogo", "-Command", cmd],
            cwd=cwd, env=os.environ.copy(),
        ).returncode
    except Exception:
        return -1


# ─── Main Terminal ───────────────────────────────────────────────────────────

REALTIME_KW = {"weather", "news", "headlines", "price", "stock", "score", "today",
               "current", "latest", "recent", "now", "live", "update"}


class Vaelkrith:
    def __init__(self):
        global _cache, _usage, _prefs
        self.cwd = str(Path.home())
        os.chdir(self.cwd)
        self.memory = Memory()
        self.project = detect_project(self.cwd)
        self.aliases = Aliases()
        _cache = Cache()
        _usage = UsageTracker()
        _prefs = Preferences()
        self.last_output = ""
        self.last_cmd = ""
        self.last_exit = 0

    def prompt(self) -> str:
        home = str(Path.home())
        path = self.cwd.replace(home, "~")
        parts = Path(path).parts
        if len(parts) > 3:
            path = os.path.join("...", *parts[-2:])
        branch = self._git_branch()
        b = f" \033[33m({branch})\033[0m" if branch else ""
        p = f" \033[36m[{self.project['type']}]\033[0m" if self.project else ""
        return f"\033[1;34mvaelkrith\033[0m \033[37m{path}\033[0m{b}{p} \033[1;34m>\033[0m "

    def _git_branch(self) -> str:
        try:
            r = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                               capture_output=True, text=True, cwd=self.cwd, timeout=2)
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""

    def banner(self):
        w = shutil.get_terminal_size().columns
        console.print()
        console.print(f"  [ai.h]Vaelkrith[/ai.h] [dim]{VERSION}[/dim]" + (" [ok]PRO[/ok]" if _usage.is_pro() else ""))
        console.print("  [dim]" + "-" * min(50, w - 4) + "[/dim]")
        console.print("  [dim]?<query>  ask AI  |  ><task>  generate cmd  |  !!  explain  |  !fix  fix error[/dim]")
        console.print("  [dim]>><task>  agent mode  |  cmd |?  pipe to AI  |  teach <rule>  learn preference[/dim]")
        console.print("  [dim]alias set <name> <cmd>  |  /status  |  /help[/dim]")
        if self.project:
            console.print(f"  [info]{self.project['type']} project: {self.project['name']}[/info]")
        try:
            httpx.head("https://api.groq.com", timeout=3)
            remaining = _usage.remaining()
            tier_label = "pro" if _usage.is_pro() else f"free: {remaining} queries left today"
            console.print(f"  [ok]AI connected[/ok] [dim]({tier_label})[/dim]")
        except Exception:
            console.print("  [warn]AI offline[/warn]")
        console.print()

    def handle_question(self, q: str):
        needs_web = bool(REALTIME_KW & set(q.lower().split()))
        ctx = f"CWD: {self.cwd}"
        if self.project:
            ctx += f" | {self.project['type']} project"

        sys.stdout.write("  \033[90mprocessing...\033[0m")
        sys.stdout.flush()
        response = ai_ask(q, ctx, use_web=needs_web)
        sys.stdout.write("\r" + " " * 30 + "\r")

        console.print()
        console.print(Panel(
            Markdown(response), title="[ai.h]Vaelkrith[/ai.h]",
            border_style="blue", padding=(0, 1),
            width=min(78, shutil.get_terminal_size().columns - 4),
        ))
        console.print()

    def handle_generate(self, task: str):
        sys.stdout.write("  \033[90mgenerating...\033[0m")
        sys.stdout.flush()
        cmd = ai_translate(task, self.cwd, self.project)
        sys.stdout.write("\r" + " " * 30 + "\r")

        cmd = cmd.strip().strip('`').strip()
        cmd = re.sub(r'^(powershell\s+|[\$\>]\s*)', '', cmd)

        console.print(f"  [ai.h]>[/ai.h] [cmd]{cmd}[/cmd]")
        try:
            c = input("  \033[90m[Y/n/e]: \033[0m").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return
        if c in ("", "y"):
            self._exec(cmd)
        elif c == "e":
            try:
                edited = input("  \033[90m$ \033[0m").strip()
                if edited:
                    self._exec(edited)
            except (EOFError, KeyboardInterrupt):
                pass

    def handle_explain(self):
        if not self.last_cmd:
            console.print("  [dim]Nothing to explain.[/dim]")
            return
        sys.stdout.write("  \033[90manalyzing...\033[0m")
        sys.stdout.flush()
        resp = ai_explain(self.last_cmd, self.last_output[:400])
        sys.stdout.write("\r" + " " * 30 + "\r")
        console.print()
        console.print(Panel(
            Markdown(resp), title=f"[ai.h]{self.last_cmd[:35]}[/ai.h]",
            border_style="blue", padding=(0, 1),
            width=min(78, shutil.get_terminal_size().columns - 4),
        ))
        console.print()

    def handle_fix(self):
        if not self.last_cmd or self.last_exit == 0:
            console.print("  [dim]Nothing to fix.[/dim]")
            return
        sys.stdout.write("  \033[90mfixing...\033[0m")
        sys.stdout.flush()
        msgs = [{"role": "system", "content": SYS_CMD},
                {"role": "user", "content": f"Fix: $ {self.last_cmd}\nError: {self.last_output[:400]}"}]
        fix = ai_call(msgs, 150).strip().strip('`').strip()
        fix = re.sub(r'^(powershell\s+|[\$\>]\s*)', '', fix)
        sys.stdout.write("\r" + " " * 30 + "\r")

        console.print(f"  [ai.h]>[/ai.h] [cmd]{fix}[/cmd]")
        try:
            c = input("  \033[90m[Y/n]: \033[0m").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return
        if c in ("", "y"):
            self._exec(fix)

    def handle_agent(self, task: str):
        """Agent mode (>>): plan and execute multi-step tasks."""
        sys.stdout.write("  \033[90mplanning...\033[0m")
        sys.stdout.flush()
        steps = ai_plan_steps(task, self.cwd, self.project)
        sys.stdout.write("\r" + " " * 30 + "\r")

        if not steps:
            console.print("  [dim]Could not plan steps for this task.[/dim]")
            return

        console.print()
        console.print(f"  [ai.h]Plan ({len(steps)} steps):[/ai.h]")
        for i, step in enumerate(steps, 1):
            console.print(f"  [dim]{i}.[/dim] [cmd]{step}[/cmd]")
        console.print()

        try:
            c = input("  \033[90mExecute all? [Y/n]: \033[0m").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return

        if c not in ("", "y"):
            console.print("  [dim]cancelled[/dim]")
            return

        # Execute steps sequentially
        for i, step in enumerate(steps, 1):
            console.print(f"\n  [ai.h]Step {i}/{len(steps)}:[/ai.h] [cmd]{step}[/cmd]")
            output, code, dur = run_command(step, self.cwd)
            self.last_cmd, self.last_exit, self.last_output = step, code, output
            self.memory.add(step, code, self.cwd, output)

            if code != 0:
                console.print(f"  [err]Step {i} failed (exit {code})[/err]")
                try:
                    c = input("  \033[90mContinue remaining steps? [y/N]: \033[0m").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    break
                if c != "y":
                    break
        console.print("\n  [dim]Agent complete.[/dim]")

    def handle_pipe_ai(self, full_input: str):
        """Pipe to AI: run cmd, pipe output to AI with instruction."""
        parts = full_input.split("|?", 1)
        if len(parts) != 2:
            parts = full_input.split("| ?", 1)
        if len(parts) != 2:
            self._exec(full_input)
            return

        cmd = parts[0].strip()
        instruction = parts[1].strip()

        # Execute the command
        output, code, dur = run_command(cmd, self.cwd)
        self.last_cmd, self.last_exit, self.last_output = cmd, code, output
        self.memory.add(cmd, code, self.cwd, output)

        if not output.strip():
            console.print("  [dim]No output to analyze.[/dim]")
            return

        # Pipe output to AI
        sys.stdout.write("  \033[90manalyzing...\033[0m")
        sys.stdout.flush()
        response = ai_pipe(output, instruction or "Summarize this output.")
        sys.stdout.write("\r" + " " * 30 + "\r")

        console.print()
        console.print(Panel(
            Markdown(response), title="[ai.h]Vaelkrith[/ai.h]",
            border_style="blue", padding=(0, 1),
            width=min(78, shutil.get_terminal_size().columns - 4),
        ))
        console.print()

    def _exec(self, cmd: str):
        first = cmd.split()[0].lower() if cmd.split() else ""
        if first in INTERACTIVE:
            code = run_interactive(cmd, self.cwd)
            self.last_cmd, self.last_exit, self.last_output = cmd, code, ""
            self.memory.add(cmd, code, self.cwd)
            return

        output, code, dur = run_command(cmd, self.cwd)
        self.last_cmd, self.last_exit, self.last_output = cmd, code, output
        self.memory.add(cmd, code, self.cwd, output)

        if dur > 3.0:
            console.print(f"  [dim]{dur:.1f}s[/dim]")

        # Auto-diagnose errors
        if code != 0 and output.strip():
            sys.stdout.write("  \033[90mdiagnosing...\033[0m")
            sys.stdout.flush()
            diag = ai_diagnose(cmd, output, self.cwd)
            sys.stdout.write("\r" + " " * 30 + "\r")
            console.print(f"  [ai]{diag}[/ai]")
            console.print()

    def run(self):
        self.banner()
        while True:
            try:
                inp = input(self.prompt()).strip()
                if not inp:
                    continue

                # AI commands
                if inp.startswith("?") and len(inp) > 1:
                    self.handle_question(inp[1:].strip())
                elif inp.startswith(">>") and len(inp) > 2:
                    self.handle_agent(inp[2:].strip())
                elif inp.startswith(">") and len(inp) > 1:
                    self.handle_generate(inp[1:].strip())
                elif inp == "!!":
                    self.handle_explain()
                elif inp == "!fix":
                    self.handle_fix()

                # Teachable memory
                elif inp.startswith("teach "):
                    rule = inp[6:].strip()
                    if rule:
                        _prefs.add(rule)
                        console.print(f"  [ok]Learned: {rule}[/ok]")
                elif inp == "teach list":
                    if _prefs.rules:
                        for i, r in enumerate(_prefs.rules):
                            console.print(f"  [dim]{i}.[/dim] {r}")
                    else:
                        console.print("  [dim]No preferences set.[/dim]")
                elif inp.startswith("teach rm "):
                    try:
                        idx = int(inp[9:].strip())
                        _prefs.remove(idx)
                        console.print("  [dim]Removed.[/dim]")
                    except ValueError:
                        console.print("  [dim]Usage: teach rm <number>[/dim]")

                # Pipe to AI (cmd |? instruction)
                elif "|?" in inp or "| ?" in inp:
                    self.handle_pipe_ai(inp)

                # Built-in commands
                elif inp.lower() in ("exit", "quit"):
                    break
                elif inp.lower() in ("clear", "cls"):
                    os.system("cls")
                elif inp.lower().startswith("cd"):
                    self._cd(inp[2:].strip() if len(inp) > 2 else "")

                # Alias management
                elif inp.startswith("alias set "):
                    parts = inp[10:].split(maxsplit=1)
                    if len(parts) == 2:
                        self.aliases.set(parts[0], parts[1])
                        console.print(f"  [ok]alias '{parts[0]}' set[/ok]")
                    else:
                        console.print("  [dim]Usage: alias set <name> <command>[/dim]")
                elif inp == "alias list":
                    aliases = self.aliases.list_all()
                    if aliases:
                        for name, cmd in aliases.items():
                            console.print(f"  [ai.h]{name}[/ai.h] = [dim]{cmd}[/dim]")
                    else:
                        console.print("  [dim]No aliases set.[/dim]")
                elif inp.startswith("alias rm "):
                    name = inp[9:].strip()
                    self.aliases.remove(name)
                    console.print(f"  [dim]alias '{name}' removed[/dim]")

                # Status/help
                elif inp == "/status":
                    self._show_status()
                elif inp == "/help":
                    self._show_help()
                elif inp.startswith("/activate "):
                    key = inp[10:].strip()
                    if _usage.activate_pro(key):
                        console.print("  [ok]Pro activated. Unlimited queries.[/ok]")
                    else:
                        console.print("  [err]Invalid key.[/err]")

                # Check aliases
                elif self.aliases.get(inp.split()[0]):
                    alias_cmd = self.aliases.get(inp.split()[0])
                    # Substitute args if any
                    args = inp.split()[1:] if len(inp.split()) > 1 else []
                    if args:
                        alias_cmd = alias_cmd + " " + " ".join(args)
                    self._exec(alias_cmd)

                # Regular command
                else:
                    self._exec(inp)

            except KeyboardInterrupt:
                print()
            except EOFError:
                break

    def _show_status(self):
        console.print()
        console.print(f"  [ai.h]Vaelkrith[/ai.h] {VERSION}")
        console.print(f"  Tier: {'Pro' if _usage.is_pro() else 'Free'}")
        console.print(f"  Queries today: {_usage.data['count']}")
        console.print(f"  Remaining: {_usage.remaining()}")
        console.print(f"  Cache entries: {len(_cache.entries)}")
        console.print(f"  History entries: {len(self.memory.commands)}")
        console.print(f"  Aliases: {len(self.aliases.data)}")
        console.print()

    def _show_help(self):
        console.print()
        console.print("  [ai.h]Commands[/ai.h]")
        console.print("  ?<query>             Ask AI a question")
        console.print("  ><task>              AI generates and runs a command")
        console.print("  >><task>             Agent mode: plan + execute multi-step")
        console.print("  cmd |? instruction   Pipe output to AI for analysis")
        console.print("  !!                   Explain last command")
        console.print("  !fix                 Fix last failed command")
        console.print()
        console.print("  [ai.h]Memory[/ai.h]")
        console.print("  teach <rule>         Teach a permanent preference")
        console.print("  teach list           Show all preferences")
        console.print("  teach rm <n>         Remove a preference")
        console.print()
        console.print("  [ai.h]Aliases[/ai.h]")
        console.print("  alias set <n> <cmd>  Create alias")
        console.print("  alias list           List aliases")
        console.print("  alias rm <n>         Remove alias")
        console.print()
        console.print("  [ai.h]System[/ai.h]")
        console.print("  /status              Show usage stats")
        console.print("  /activate <key>      Activate Pro")
        console.print("  /help                This help")
        console.print()

    def _cd(self, target: str):
        if not target or target == "~":
            target = str(Path.home())
        elif target == "-":
            target = os.environ.get("OLDPWD", self.cwd)
        if not os.path.isabs(target):
            target = os.path.normpath(os.path.join(self.cwd, target))
        if os.path.isdir(target):
            os.environ["OLDPWD"] = self.cwd
            self.cwd = target
            os.chdir(self.cwd)
            self.project = detect_project(self.cwd)
        else:
            console.print(f"  [err]cd: '{target}' not found[/err]")


# ─── Entry ───────────────────────────────────────────────────────────────────

def main():
    """Entry point for `vaelkrith` command."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)

    # Handle CLI args
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg in ("--version", "-v"):
            print(f"Vaelkrith {VERSION}")
            return
        if arg == "--activate":
            key = sys.argv[2] if len(sys.argv) > 2 else ""
            u = UsageTracker()
            if u.activate_pro(key):
                print("Pro activated.")
            else:
                print("Invalid key.")
            return
        if arg == "--status":
            u = UsageTracker()
            print(f"Tier: {'Pro' if u.is_pro() else 'Free'}")
            print(f"Queries today: {u.data['count']}")
            print(f"Remaining: {u.remaining()}")
            return
        if arg in ("--help", "-h"):
            print(f"Vaelkrith {VERSION} - AI Terminal")
            print("Usage: vaelkrith [options]")
            print("  --version     Show version")
            print("  --status      Show usage stats")
            print("  --activate <key>  Activate Pro license")
            return

    Vaelkrith().run()


if __name__ == "__main__":
    main()
