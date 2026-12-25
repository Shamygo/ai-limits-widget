#!/usr/bin/env python3
"""AI limits: sends the percentages left in your AI plans to an iPhone widget.

  python ai_limits.py                 show what it reads. Sends nothing
  python ai_limits.py install         send now, then every 10 minutes, after each sign-in, and when you tap refresh
  python ai_limits.py uninstall       stop, and remove everything it installed
  python ai_limits.py widget          write your own copy of the widget files again
  python ai_limits.py list            show the services it reads
  python ai_limits.py add NAME ...    add another account or another AI tool (see README.md)
  python ai_limits.py remove NAME     stop reading a service

It asks the tools that you are already signed in to:
  Claude   Claude Code's own report (claude -p "/usage"). It asks no model, so it uses none of your limit
  ChatGPT  Codex's own app server (account/rateLimits/read)
  Gemini   Google's own command `agy usage --json` (Antigravity CLI 1.5.22 or later)
  Grok     xAI's own command `grok usage --json` (Grok Build CLI 2 or later)
  Others   any command that you add, which prints a little JSON

It never opens, copies or sends a login. It sends only the names of your services, percentages,
the length of each limit, its reset time, the number of banked usage resets, and "signed out" or
the like if a tool cannot be read. They go to an address on ntfy.sh that is made at random for you.
There is no password on that address: whoever knows it can read or replace the percentages, so do
not post it anywhere. It is kept in config.json in the folder .ai-limits of your home folder.
"""
import argparse
import contextlib
import json
import os
import plistlib
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path

RELAY = "https://ntfy.sh/"
EVERY_MINUTES = 10
HOME = Path.home()
HERE = Path(__file__).resolve().parent
# The installed copy stands beside its config.json, and keeps using that folder.
FOLDER = Path(os.environ.get("AI_LIMITS_FOLDER") or (HERE if (HERE / "config.json").exists() else HOME / ".ai-limits"))
LABEL = "local.ai-limits"
AGENTS = HOME / "Library" / "LaunchAgents"
CRON_MARK = "# ai-limits"
TASK, BUTTON_TASK = "AI Limits Widget", "AI Limits Widget Refresh Button"
MOST_SERVICES, LONGEST_NAME = 12, 12
WINDOWS = sys.platform == "win32"
if WINDOWS:
    LOCAL, ROAMING = (Path(os.environ.get(name, HOME / "AppData" / folder)) for name, folder in (("LOCALAPPDATA", "Local"), ("APPDATA", "Roaming")))
    EXTRA_PATHS = [str(p) for p in (HOME / ".local/bin", LOCAL / "agy/bin", HOME / ".grok/bin", ROAMING / "npm", LOCAL / "Microsoft/WinGet/Links",
                                    LOCAL / "Programs/OpenAI/Codex/bin")]
else:
    EXTRA_PATHS = ["/opt/homebrew/bin", "/usr/local/bin", str(HOME / ".local/bin"), str(HOME / ".npm-global/bin"),
                   str(HOME / ".bun/bin"), str(HOME / ".grok/bin"), "/Applications/Codex.app/Contents/Resources"]
# For each tool that this script starts: UTF-8, and no black window that pops up on Windows.
QUIET = {"text": True, "encoding": "utf-8", "errors": "replace", "creationflags": 0x08000000 if WINDOWS else 0}


class SignedOut(Exception):
    pass


class Missing(Exception):
    pass


# ---------------------------------------------------------------- settings

def load_config():
    try:
        config = json.loads((FOLDER / "config.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        config = {}
    return {"address": config.get("address", ""), "services": config.get("services", []), "hide": config.get("hide", [])}


def save_config(config):
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = FOLDER / "config.json"
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    path.chmod(0o600)


def own_address():
    """Your address on the relay. It is made once, and is long enough that nobody can guess it."""
    config = load_config()
    if not config["address"]:
        config["address"] = "ailimits-" + secrets.token_hex(16)
        save_config(config)
    return config["address"]


# ---------------------------------------------------------------- the tools

def find(name):
    path = os.pathsep.join([os.environ.get("PATH", "")] + EXTRA_PATHS)
    found = shutil.which(name, path=path)
    if not found:
        raise Missing(name + " is not installed, or not on the PATH")
    return found


def environment(extra=None):
    return {**os.environ, "PATH": os.pathsep.join([os.environ.get("PATH", "")] + EXTRA_PATHS), **(extra or {})}


def looks_signed_out(text):
    text = text.lower()
    return any(word in text for word in ("authentication required", "not logged in", "not signed in", "sign in", "log in", "login"))


def stop(process):
    """Ends the tool and what it started. An npm install on Windows runs it as a child of a .cmd file."""
    try:
        process.stdin.close()
    except OSError:
        pass
    try:
        process.wait(5)
    except subprocess.TimeoutExpired:
        if WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, **QUIET)
        else:
            process.kill()
        process.wait(5)


def read_claude(extra=None, timeout=90):
    """The documented `usage_report` that Claude Code adds to its answer to /usage."""
    env = {key: value for key, value in environment(extra).items() if key not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    claude = find("claude")
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)   # an empty place of its own, so that no project's settings load
    done = subprocess.run([claude, "-p", "/usage", "--output-format", "stream-json", "--verbose", "--no-session-persistence", "--strict-mcp-config"],
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, env=env, cwd=str(FOLDER), **QUIET)
    for line in done.stdout.splitlines():
        try:
            report = json.loads(line).get("usage_report")
        except (ValueError, AttributeError):
            continue
        if report and (report.get("rate_limits") or {}).get("limits") is not None:
            return {"windows": claude_windows(report["rate_limits"]["limits"])}
    status = subprocess.run([claude, "auth", "status"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, env=env, cwd=str(FOLDER), **QUIET)
    if '"loggedIn": false' in status.stdout or status.returncode:
        raise SignedOut("Claude Code is signed out. Run: claude auth login")
    raise RuntimeError("Claude Code gave no plan limits. Update it with `claude update`, and sign in with your claude.ai plan, not an API key")


def claude_windows(rows):
    """The 5-hour limit and the weekly one for all models. A weekly limit for 1 model alone is left out."""
    windows = []
    for row in rows:
        minutes = {"session": 300, "weekly_all": 10080}.get(row.get("kind"))
        if minutes and is_number(row.get("percent")):
            windows.append({"minutes": minutes, "left": clamp(100 - row["percent"]), "reset": moment(row.get("resets_at"))})
    return windows


def read_codex(extra=None, timeout=40):
    """One question to `codex app-server`, over its documented JSON-RPC on stdin and stdout."""
    process = subprocess.Popen([find("codex"), "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=environment(extra), cwd=str(HOME), **QUIET)
    lines = queue.Queue()

    def pump():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.time() + timeout

    def send_line(message):
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    def answer(wanted):
        while True:
            try:
                line = lines.get(timeout=max(0.1, deadline - time.time()))
            except queue.Empty:
                raise RuntimeError("Codex did not answer in time")
            if line is None:
                raise RuntimeError("Codex closed before it answered")
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == wanted and "method" not in message:
                if "error" in message:
                    text = str(message["error"].get("message", "unknown error"))
                    raise SignedOut(text) if looks_signed_out(text) else RuntimeError(text)
                return message["result"]

    try:
        send_line({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "ai_limits", "title": "AI limits", "version": "1.0"}}})
        answer(1)
        send_line({"method": "initialized"})
        send_line({"id": 2, "method": "account/rateLimits/read"})
        result = answer(2)
        return {"windows": codex_windows(result), **codex_banked(result)}
    finally:
        stop(process)


def codex_windows(result):
    limits = (result.get("rateLimitsByLimitId") or {}).get("codex") or result.get("rateLimits") or {}
    windows = []
    for key, usual in (("primary", 300), ("secondary", 10080)):
        window = limits.get(key)
        if window and window.get("usedPercent") is not None:
            reset = window.get("resetsAt")
            windows.append({"minutes": window.get("windowDurationMins") or usual, "left": clamp(100 - window["usedPercent"]),
                            "reset": int(reset * 1000) if reset else None})
    return windows


def codex_banked(result):
    """How many usage resets are saved up. Nothing if Codex does not say: that is not the same as 0."""
    count = (result.get("rateLimitResetCredits") or {}).get("availableCount")
    return {"banked": count} if type(count) is int and count >= 0 else {}


def read_gemini(extra=None, timeout=90):
    done = subprocess.run([find("agy"), "usage", "--json"], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                          env=environment({"AGY_CLI_DISABLE_AUTO_UPDATE": "true", **(extra or {})}), cwd=str(HOME), **QUIET)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        if looks_signed_out(done.stdout + done.stderr):
            raise SignedOut("Antigravity is signed out. Run: agy login")
        raise RuntimeError("`agy usage --json` gave no JSON. It needs Antigravity CLI 1.5.22 or later")
    return {"windows": gemini_windows(report)}


def read_grok(extra=None, timeout=60):
    done = subprocess.run([find("grok"), "usage", "--json"], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                          env=environment(extra), cwd=str(HOME), **QUIET)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        if looks_signed_out(done.stdout + done.stderr):
            raise SignedOut("Grok is signed out. Run: grok login")
        raise RuntimeError("`grok usage --json` gave no JSON. It needs Grok Build CLI 2 or later")
    return {"windows": grok_windows(report)}


def grok_windows(report):
    """1 limit for the whole plan: Grok, Grok Build and, on The X Subscription, Grok Bot share it."""
    if not isinstance(report, dict) or report.get("status") != "ok" or report.get("partialFailure") or not is_number(report.get("usedPercent")):
        if looks_signed_out(json.dumps(report)):
            raise SignedOut("Grok is signed out. Run: grok login")
        raise RuntimeError("Grok gave no usage for this plan")
    minutes = {"weekly": 10080, "monthly": 43200}.get(str(report.get("period")).lower())
    if not minutes:
        raise RuntimeError("Grok gave a limit of a length that this script does not know")
    return [{"minutes": minutes, "left": clamp(100 - report["usedPercent"]), "reset": moment(report.get("resetsAt"))}]


def pick(source, *names):
    for name in names:
        if source.get(name) is not None:
            return source[name]
    return None


def gemini_windows(report):
    """The Gemini group only: Antigravity also lists a group for Claude and GPT models."""
    data = (report.get("command") or {}).get("data") or report
    windows = []
    for group in data.get("groups") or []:
        buckets = group.get("buckets") or []
        names = [str(pick(group, "name", "display_name", "displayName", "id") or "")]
        names += [str(pick(b, "id", "bucket_id", "bucketId") or "") for b in buckets]
        if not any("gemini" in name.lower() for name in names):
            continue
        for bucket in buckets:
            left = pick(bucket, "remaining_fraction", "remainingFraction")
            if bucket.get("disabled") or not is_number(left):
                continue
            kind = " ".join(str(pick(bucket, name) or "") for name in ("window", "id", "name")).lower()
            minutes = 10080 if "week" in kind else 300 if "5h" in kind or "hour" in kind else None
            if minutes and not any(w["minutes"] == minutes for w in windows):
                windows.append({"minutes": minutes, "left": clamp(left * 100), "reset": moment(pick(bucket, "reset_time", "resetTime"))})
    return windows


def read_command(command, extra=None, timeout=60):
    """Any other AI tool: your own command, which prints 1 JSON object. README.md says what goes in it."""
    done = subprocess.run([find(command[0])] + command[1:], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                          env=environment(extra), cwd=str(HOME), **QUIET)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        raise RuntimeError("the command printed no JSON" + (" (exit code %d)" % done.returncode if done.returncode else ""))
    return command_report(report)


def command_report(report):
    if not isinstance(report, dict):
        raise RuntimeError("the command must print 1 JSON object")
    if report.get("error") == "signin":
        raise SignedOut("signed out")
    windows = []
    for row in report.get("windows") or []:
        left = row.get("left") if "left" in row else 100 - row["used"] if is_number(row.get("used")) else None
        if not is_number(left) or not is_number(row.get("minutes")) or row["minutes"] <= 0:
            raise RuntimeError('each window needs "minutes", and "left" or "used" as a percentage')
        windows.append({"minutes": int(row["minutes"]), "left": clamp(left), "reset": moment(row.get("reset"))})
    banked = report.get("banked")
    return {"windows": windows[:4], **({"banked": banked} if type(banked) is int and banked >= 0 else {})}


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def moment(value):
    """A time as milliseconds, from an ISO text or from seconds or milliseconds since 1970."""
    if is_number(value):
        return int(value if value > 1e11 else value * 1000) if value > 0 else None
    if not value:
        return None
    try:
        whole = str(value).replace("Z", "+00:00")
        if "." in whole:   # Python before 3.11 takes only 3 or 6 digits of a second
            head, rest = whole.split(".", 1)
            whole = head + rest.lstrip("0123456789")
        result = int(datetime.fromisoformat(whole).timestamp() * 1000)
    except ValueError:
        return None
    return result if result > 0 else None   # Antigravity gives 1970 when no reset is planned


def clamp(value):
    return max(0, min(100, round(value)))


# ---------------------------------------------------------------- the services

# id: the name on the widget, the small word beside it, the command it needs, how to read it
BUILT_IN = {"claude": ("Claude", "", "claude", read_claude), "codex": ("ChatGPT", "Codex", "codex", read_codex),
            "gemini": ("Gemini", "Antigravity", "agy", read_gemini), "grok": ("Grok", "Build", "grok", read_grok)}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def all_services():
    """The built-in ones that are on this computer, then the ones that you added."""
    config, services = load_config(), []
    for key, (name, tool, needs, reader) in BUILT_IN.items():
        if key in config["hide"]:
            continue
        try:
            find(needs)
        except Missing:
            continue
        services.append({"id": key, "name": name, "tool": tool, "read": reader})
    for added in config["services"]:
        extra = added.get("env") or {}
        if added.get("type") in BUILT_IN:
            _, tool, _, reader = BUILT_IN[added["type"]]
            read = (lambda reader=reader, extra=extra: reader(extra))
        else:
            tool, read = "", (lambda command=added.get("command") or [""], extra=extra: read_command(command, extra))
        services.append({"id": slug(added["name"]), "name": added["name"], "tool": tool, "read": read})
    return services[:MOST_SERVICES]


def reading(service):
    """What 1 service says, and 1 line about it for the screen. A service that fails never stops the others."""
    try:
        found = service["read"]()
        if not found["windows"]:
            return {**found, "error": "failed"}, "it answered, but listed no limits"
        note = ", ".join("%s: %d%% left" % (length(w["minutes"]), w["left"]) for w in found["windows"])
        return found, note + (", banked resets: %d" % found["banked"] if "banked" in found else "")
    except SignedOut as problem:
        return {"windows": [], "error": "signin"}, str(problem)
    except Missing as problem:
        return {"windows": [], "error": "missing"}, str(problem)
    except Exception as problem:
        return {"windows": [], "error": "failed"}, "could not read it (%s)" % problem


def collect(early=None):
    """All services at once. After a tap on refresh someone waits: `early` then gets what is there after 4 seconds, if a slow tool is not done."""
    asked = all_services()
    with ThreadPoolExecutor(MOST_SERVICES) as pool:
        jobs = [pool.submit(reading, service) for service in asked]
        if early:
            done, slow = wait(jobs, 4)
            if done and slow:
                early(report_of(asked, [job.result()[0] if job in done else {"windows": [], "waiting": True} for job in jobs]))
        results = [job.result() for job in jobs]
    for service, (_, note) in zip(asked, results):
        print("%-15s %s" % (service["name"], note))
    if not asked:
        print("No AI tool found. Install and sign in to Claude Code, Codex, Antigravity or Grok Build, or add your own (see README.md).")
    return report_of(asked, [found for found, _ in results])


def report_of(asked, found):
    return {"v": 1, "at": int(time.time() * 1000), "services": {service["id"]: {"name": service["name"], "tool": service["tool"], **one}
                                                                for service, one in zip(asked, found)}}


def length(minutes):
    return "%d hours" % round(minutes / 60) if minutes <= 1440 else "%d days" % round(minutes / 1440)


def send(report):
    """True if the relay took it. A failure is not fatal: the next run is minutes away."""
    if not report["services"]:
        print("Nothing to send.")
        return False
    done = subprocess.run(["curl", "-fsS", "-m", "20", "-o", os.devnull, "-H", "Priority: min", "-H", "Firebase: no",
                           "--data-binary", "@-", RELAY + own_address()], input=json.dumps(report, separators=(",", ":")), capture_output=True, **QUIET)
    if done.returncode == 0:
        print("Sent to the widget.")
        return True
    busy = " (ntfy.sh is limiting this network for now)" if "429" in done.stderr else ""
    print("Could not send%s: %s" % (busy, done.stderr.strip()))
    return False


def send_and_log(early=None):
    """1 run with no screen: what it says goes to last.log."""
    with open(FOLDER / "last.log", "w", encoding="utf-8") as log, contextlib.redirect_stdout(log):
        print(datetime.now().strftime("%Y-%m-%d %H:%M"))
        return send(collect(early))


def listen():
    """Waits for the widget's refresh button, which posts "refresh" to your address with -ask at its end. Then it sends a new reading."""
    if not only_listener():
        return
    asks, last = RELAY + own_address() + "-ask/json", 0
    while (FOLDER / "config.json").exists():   # gone after an uninstall
        began = time.time()
        # The relay says something every 45 seconds. When it is silent for longer (after sleep, or no network), connect again.
        waiting = subprocess.Popen(["curl", "-fsSN", "-m", "3600", "--speed-limit", "1", "--speed-time", "100", asks],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **QUIET)
        for line in waiting.stdout:
            if is_refresh(line) and (FOLDER / "config.json").exists():
                time.sleep(max(0, 5 - (time.time() - last)))   # at most 1 reading in 5 seconds
                try:
                    send_and_log(early=send)
                except Exception:   # the next tap, or the timer, tries again
                    pass
                last = time.time()
        waiting.wait()
        time.sleep(5 if time.time() - began > 60 else 30)


def is_refresh(line):
    try:
        said = json.loads(line)
    except ValueError:
        return False
    return isinstance(said, dict) and said.get("event") == "message" and str(said.get("message")).strip() == "refresh"


def only_listener():
    """On Windows and macOS the system starts only 1. With cron, a lock does that."""
    if WINDOWS or sys.platform == "darwin":
        return True
    import fcntl
    global LOCK
    LOCK = open(FOLDER / "listen.lock", "w")
    try:
        fcntl.flock(LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


# ---------------------------------------------------------------- commands

def add(name, kind, command, env):
    name = " ".join(name.split())
    if not slug(name) or len(name) > LONGEST_NAME:
        sys.exit("The name needs 1 to %d characters, with a letter or a digit in it." % LONGEST_NAME)
    config = load_config()
    if slug(name) in BUILT_IN and not kind and not command:   # bring back a built-in one
        config["hide"] = [key for key in config["hide"] if key != slug(name)]
        save_config(config)
        return print("%s is read again." % name)
    if slug(name) in BUILT_IN or any(slug(s["name"]) == slug(name) for s in config["services"]):
        sys.exit("There is a service with that name already. Take another name, or remove that one first.")
    if bool(kind) == bool(command):
        sys.exit("Say what to read: --type claude, codex, gemini or grok for another account, or --command for another tool.")
    pairs = dict(pair.split("=", 1) for pair in env if "=" in pair)
    if kind and not pairs:
        sys.exit("Another account needs its own sign-in folder, such as --env CLAUDE_CONFIG_DIR=... or --env CODEX_HOME=...")
    service = {"name": name, **({"type": kind} if kind else {"command": command}), **({"env": pairs} if pairs else {})}
    config["services"].append(service)
    save_config(config)
    print("Added. It says now:")
    print("%-15s %s" % (name, reading(next(s for s in all_services() if s["id"] == slug(name)))[1]))


def remove(name):
    config, key = load_config(), slug(name)
    key = {"chatgpt": "codex"}.get(key, key)
    if key in BUILT_IN:
        config["hide"] = sorted(set(config["hide"]) | {key})
    elif any(slug(s["name"]) == key for s in config["services"]):
        config["services"] = [s for s in config["services"] if slug(s["name"]) != key]
    else:
        sys.exit("There is no service with that name. See: python ai_limits.py list")
    save_config(config)
    print("%s is not read any more." % name)


def write_widget():
    """Your own copy of the widget files, with your address in it. Do not share that copy."""
    source, target = HERE / "widget", FOLDER / "my-widget"
    if not (source / "widget.js").exists():
        return print("To write the widget files, run this from the folder that you downloaded, where the folder widget is.")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    code = (source / "widget.js").read_text(encoding="utf-8")
    (target / "widget.js").write_text(code.replace("YOUR-ADDRESS", own_address()), encoding="utf-8")
    shutil.copyfile(source / "widget.json", target / "widget.json")
    print("Your widget files are in: %s" % target)


def crontab_without_us():
    listed = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return [line for line in listed.stdout.splitlines() if CRON_MARK not in line]


# 2 tasks. The first sends every 10 minutes and 1 minute after a sign-in, and a run that hangs is stopped.
# The second waits for the refresh button. It has no time limit, and is started again if it ended.
WINDOWS_TASK = r"""
$ErrorActionPreference = 'Stop'
$timer = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes $env:AIL_MINUTES)
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$logon.Delay = 'PT1M'
foreach ($one in @(@($env:AIL_TASK, 'send', 10), @($env:AIL_BUTTON_TASK, 'listen', 0))) {
    $action = New-ScheduledTaskAction -Execute $env:AIL_PROGRAM -Argument ('"{0}" {1}' -f $env:AIL_SCRIPT, $one[1])
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes $one[2]) -MultipleInstances IgnoreNew
    Stop-ScheduledTask -TaskName $one[0] -ErrorAction SilentlyContinue
    try { Register-ScheduledTask -TaskName $one[0] -Action $action -Trigger @($timer, $logon) -Settings $settings -Force | Out-Null }
    catch { Register-ScheduledTask -TaskName $one[0] -Action $action -Trigger $timer -Settings $settings -Force | Out-Null }
}
Start-ScheduledTask -TaskName $env:AIL_BUTTON_TASK
"""


def mac_agents():
    """The same 2 for macOS: a timer, and one that is kept running."""
    return [(LABEL, "send", {"StartInterval": EVERY_MINUTES * 60}), (LABEL + ".button", "listen", {"KeepAlive": True})]


def install():
    sent = send(collect())
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    script = FOLDER / "ai_limits.py"
    if Path(__file__).resolve() != script.resolve():
        shutil.copyfile(__file__, script)
    script.chmod(0o700)
    if WINDOWS:
        quiet_python = Path(sys.executable).with_name("pythonw.exe")   # Python with no window
        task = {"AIL_PROGRAM": str(quiet_python if quiet_python.exists() else sys.executable), "AIL_SCRIPT": str(script),
                "AIL_MINUTES": str(EVERY_MINUTES), "AIL_TASK": TASK, "AIL_BUTTON_TASK": BUTTON_TASK}
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_TASK], check=True, env={**os.environ, **task}, **QUIET)
    elif sys.platform == "darwin":
        AGENTS.mkdir(parents=True, exist_ok=True)
        domain = "gui/%d" % os.getuid()
        for label, does, when in mac_agents():
            plist = AGENTS / (label + ".plist")
            with open(plist, "wb") as file:
                plistlib.dump({"Label": label, "ProgramArguments": [sys.executable, str(script), does], "RunAtLoad": True,
                               "EnvironmentVariables": {"PATH": environment()["PATH"]}, **when}, file)
            subprocess.run(["launchctl", "bootout", domain + "/" + label], capture_output=True)
            time.sleep(1)
            subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
    else:
        path = environment()["PATH"].replace("%", "\\%").replace("'", "'\\''")
        jobs = ["*/%d * * * * PATH='%s' '%s' '%s' %s > /dev/null 2>&1 %s" % (EVERY_MINUTES, path, sys.executable, script, does, CRON_MARK)
                for does in ("send", "listen")]
        subprocess.run(["crontab", "-"], input="\n".join(crontab_without_us() + jobs) + "\n", text=True, check=True)
    print("Installed. It sends every %d minutes, and when you tap refresh, while this computer is awake and you are signed in to it." % EVERY_MINUTES)
    if not sent:
        print("The first reading was not sent. It tries again by itself.")
    write_widget()


def uninstall():
    if WINDOWS:
        for task in (TASK, BUTTON_TASK):
            subprocess.run(["schtasks", "/End", "/TN", task], capture_output=True, **QUIET)
            subprocess.run(["schtasks", "/Delete", "/F", "/TN", task], capture_output=True, **QUIET)
    elif sys.platform == "darwin":
        for label, _, _ in mac_agents():
            subprocess.run(["launchctl", "bootout", "gui/%d/%s" % (os.getuid(), label)], capture_output=True)
            if (AGENTS / (label + ".plist")).exists():
                (AGENTS / (label + ".plist")).unlink()
    else:
        subprocess.run(["crontab", "-"], input="".join(line + "\n" for line in crontab_without_us()), text=True, check=True)
    for name in ("my-widget/widget.js", "my-widget/widget.json", "ai_limits.py", "last.log", "listen.lock", "config.json"):
        if (FOLDER / name).exists():
            (FOLDER / name).unlink()
    for folder in (FOLDER / "my-widget", FOLDER):
        if folder.exists() and not any(folder.iterdir()):
            folder.rmdir()
    print("Removed. A new install gets a new address, so it needs a new widget too.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="do", metavar="")
    for name in ("show", "install", "uninstall", "widget", "list", "send", "listen"):
        commands.add_parser(name)
    adding = commands.add_parser("add")
    adding.add_argument("name")
    adding.add_argument("--type", choices=sorted(BUILT_IN), help="another account of a service that is built in")
    adding.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="an environment variable for the tool")
    adding.add_argument("--command", nargs=argparse.REMAINDER, help="another AI tool: a command that prints JSON. Put it last")
    commands.add_parser("remove").add_argument("name")
    asked = parser.parse_args()
    if asked.do in (None, "show"):
        collect()
        print("Nothing was sent. To start: python ai_limits.py install")
    elif asked.do == "send":
        sys.exit(0 if send_and_log() else 1)
    elif asked.do == "listen":
        listen()
    elif asked.do == "list":
        for service in all_services():
            print("%-15s %s" % (service["name"], service["tool"] or ("built in" if service["id"] in BUILT_IN else "added by you")))
    elif asked.do == "add":
        add(asked.name, asked.type, asked.command, asked.env)
    elif asked.do == "remove":
        remove(asked.name)
    else:
        {"install": install, "uninstall": uninstall, "widget": write_widget}[asked.do]()


if __name__ == "__main__":
    main()
