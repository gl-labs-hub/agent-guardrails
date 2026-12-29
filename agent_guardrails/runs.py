"""Run watch: finds scheduled agent runs that failed or never happened without anyone noticing.

State lives in one append-only file, state.jsonl, inside the state folder
(--state-dir, default: the current folder). The current state is rebuilt from it.

Commands:
  check --config FILE [--dry-run] [--now ISO]
  report --agent NAME --what TEXT --since TIME
  resolve ID
  open

Exit code of check: 0 = nothing new, 1 = new finding, 2 = usage or config error.

Config format:
{
  "timezone": "UTC",
  "checks": [
    {"id": "nightly-report", "kind": "daily_log", "agent": "reporter", "path": "logs/report.md",
     "due": "22:30", "grace_minutes": 60, "since": "2026-12-01",
     "failure_markers": ["failed", "aborted", "skipped"]},
    {"id": "rejected-jobs", "kind": "empty_dir", "agent": "worker", "path": "rejected", "suffix": ".json"}
  ]
}
Relative paths are resolved against the folder of the config file.
"""
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

STATE_FILE = "state.jsonl"
NONE_DUE = "none_due"


class ConfigError(Exception):
    pass


class State:
    def __init__(self, folder, tz):
        self.path = os.path.join(folder, STATE_FILE)
        self.tz = tz

    def read(self):
        entries = []
        if not os.path.exists(self.path):
            return entries
        with open(self.path, encoding="utf-8") as f:
            for nr, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"Warning: line {nr} of {STATE_FILE} is unreadable", file=sys.stderr)
        return entries

    def append(self, entry):
        entry = dict(entry, time=dt.datetime.now(self.tz).isoformat(timespec="seconds"))
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
            fcntl.flock(f, fcntl.LOCK_UN)


def summarize(entries):
    """Return (open manual reports, keys already reported, last findings per check)."""
    manual, reported, seen = {}, set(), {}
    for e in entries:
        action = e.get("action")
        if action == "report":
            manual[e["id"]] = e
        elif action == "resolve":
            manual.pop(e.get("id"), None)
            reported.discard(e.get("id"))
        elif action == "reported":
            reported.add(e.get("key"))
        elif action == "seen":
            seen[e.get("check")] = set(e.get("keys", []))
    return manual, reported, seen


def short_id(agent, what):
    return "m-" + hashlib.sha1(f"{agent}\n{what}".encode()).hexdigest()[:8]


def cmd_report(state, args):
    manual, _, _ = summarize(state.read())
    for e in manual.values():
        if e["agent"] == args.agent and e["what"] == args.what:
            print(f"Already open: {e['id']}")
            return 0
    key = short_id(args.agent, args.what)
    if key in manual:
        key += "-" + dt.datetime.now(state.tz).strftime("%H%M%S")
    state.append({"action": "report", "id": key, "agent": args.agent, "what": args.what, "since": args.since})
    print(f"Recorded: {key}")
    return 0


def cmd_resolve(state, args):
    manual, _, _ = summarize(state.read())
    if args.id not in manual:
        print(f"Not open: {args.id}")
        return 1
    state.append({"action": "resolve", "id": args.id})
    print(f"Resolved: {args.id}")
    return 0


def cmd_open(state, args):
    manual, _, seen = summarize(state.read())
    lines = [f"{e['id']} | {e['agent']} | since {e['since']} | {e['what']}" for e in manual.values()]
    for check_id, keys in seen.items():
        for k in sorted(keys):
            lines.append(f"{k} | check {check_id} | failing at the last check")
    print("\n".join(lines) if lines else "Nothing open.")
    return 0


# --- checks ----------------------------------------------------------------

def check_daily_log(c, now, base):
    """Daily log: the last due day needs a section without a failure marker."""
    hour, minute = (int(x) for x in c["due"].split(":"))
    deadline = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    deadline += dt.timedelta(minutes=int(c.get("grace_minutes", 0)))
    day = now.date() if now >= deadline else now.date() - dt.timedelta(days=1)
    if c.get("since") and day < dt.date.fromisoformat(c["since"]):
        return NONE_DUE
    path = os.path.join(base, c["path"])
    agent = c.get("agent", c["id"])
    if not os.path.exists(path):
        return [(f"{c['id']}:{day}:missing", f"{agent}: log file is missing (expected an entry for {day}).")]
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    sections, current = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(\d{4}-\d{2}-\d{2})", line)
        if m:
            current = m.group(1)
            sections.setdefault(current, [])
        elif current:
            sections[current].append(line)
    key = day.isoformat()
    if key not in sections:
        return [(f"{c['id']}:{day}:missing", f"{agent}: no entry for {day} in the log.")]
    body = "\n".join(sections[key])
    if not body.strip():
        return [(f"{c['id']}:{day}:empty", f"{agent}: the entry for {day} is empty.")]
    for marker in c.get("failure_markers", []):
        if marker.lower() in body.lower():
            line = next(z.strip(" -") for z in body.splitlines() if marker.lower() in z.lower())
            return [(f"{c['id']}:{day}:failed", f"{agent}: the entry for {day} reports a failure: \"{line}\"")]
    return []




def check_empty_dir(c, now, base):
    """A folder that collects rejected or failed items must stay empty."""
    path = os.path.join(base, c["path"])
    if not os.path.isdir(path):
        return None
    agent = c.get("agent", c["id"])
    suffix = c.get("suffix", "")
    return [(f"{c['id']}:{n}", f"{agent}: rejected item {n}.")
            for n in sorted(x.strip() for x in os.listdir(path)) if n and n.endswith(suffix)]


KINDS = {"daily_log": check_daily_log, "empty_dir": check_empty_dir}


def load_config(path):
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f"config unreadable or not JSON: {e}")
    if not isinstance(cfg, dict) or not isinstance(cfg.get("checks"), list):
        raise ConfigError('config needs a list "checks".')
    ids = set()
    for c in cfg["checks"]:
        if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not isinstance(c.get("path"), str):
            raise ConfigError('every check needs "id" and "path".')
        if c.get("kind") not in KINDS:
            raise ConfigError(f"check {c['id']}: kind must be one of {', '.join(sorted(KINDS))}.")
        if c["id"] in ids:
            raise ConfigError(f"duplicate check id {c['id']}.")
        ids.add(c["id"])
        if c["kind"] == "daily_log":
            if not re.fullmatch(r"\d{1,2}:\d{2}", str(c.get("due", ""))):
                raise ConfigError(f"check {c['id']}: daily_log needs \"due\" as HH:MM.")
            try:
                if c.get("since"):
                    dt.date.fromisoformat(c["since"])
            except ValueError:
                raise ConfigError(f"check {c['id']}: \"since\" must be YYYY-MM-DD.")
    try:
        tz = ZoneInfo(cfg.get("timezone", "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(f"unknown timezone {cfg.get('timezone')!r}.")
    return cfg, tz


def cmd_check(state, args, cfg, tz):
    if args.now:
        try:
            now = dt.datetime.fromisoformat(args.now)
        except ValueError:
            print(f"ERROR: --now is not an ISO time: {args.now}", file=sys.stderr)
            return 2
        now = now.replace(tzinfo=tz) if now.tzinfo is None else now.astimezone(tz)
    else:
        now = dt.datetime.now(tz)
    base = os.path.dirname(os.path.abspath(args.config))
    manual, reported, seen = summarize(state.read())
    new, current, unclear = [], {}, []
    for c in cfg["checks"]:
        found = KINDS[c["kind"]](c, now, base)
        if found == NONE_DUE:
            current[c["id"]] = set()
            continue
        if found is None:
            # Cannot be judged: keep the previous state and report the unreadable location itself.
            current[c["id"]] = seen.get(c["id"], set())
            unclear.append(c)
            continue
        current[c["id"]] = {k for k, _ in found}
        new += [(k, t) for k, t in found if k not in reported]
    for c in unclear:
        key = f"{c['id']}:unreadable"
        current[c["id"]] = set(current[c["id"]]) | {key}
        if key not in reported:
            new.append((key, f"{c.get('agent', c['id'])}: the folder for check {c['id']} cannot be read right now."))
    for e in manual.values():
        if e["id"] not in reported:
            new.append((e["id"], f"{e['agent']}: {e['what']} (since {e['since']})."))

    # A finding that disappeared counts as fixed, so it is reported again if it comes back.
    fixed = []
    if not args.dry_run:
        for cid, keys in current.items():
            fixed += [old for old in seen.get(cid, set()) if old not in keys]

    if not new:
        print("Nothing new.")
    else:
        print(f"{len(new)} new:")
        for _, text in new:
            print(f"- {text}")
    if not args.dry_run:
        for key, _ in new:
            state.append({"action": "reported", "key": key})
        for cid, keys in current.items():
            if keys != seen.get(cid, set()):
                state.append({"action": "seen", "check": cid, "keys": sorted(keys)})
        for old in fixed:
            state.append({"action": "resolve", "id": old})
    return 1 if new else 0


def dispatch(args):
    folder = args.state_dir or os.getcwd()
    tz = dt.timezone.utc
    cfg = None
    if args.runs_command == "check":
        try:
            cfg, tz = load_config(args.config)
        except ConfigError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2
    state = State(folder, tz)
    if args.runs_command == "check":
        return cmd_check(state, args, cfg, tz)
    return {"report": cmd_report, "resolve": cmd_resolve, "open": cmd_open}[args.runs_command](state, args)
