"""Skill scan: checks agent skill folders for common malicious patterns before installation.

It does not replace reading the code. It only catches standard tricks.
Exit codes: 0 = no high-risk pattern found, 1 = at least one high-risk pattern, 2 = no folder given.
"""
import pathlib
import re
import sys

RULES = [
    ("HIGH", "Download piped directly into a shell",
     r"(curl|wget|iwr|Invoke-WebRequest)[^\n|]*\|\s*((ba|z)?sh|python3?|node|iex)\b"),
    ("HIGH", "Base64 decode and execute", r"base64\s+(-d|--decode)|b64decode\(|FromBase64String|atob\("),
    ("HIGH", "Access to browser passwords or cookies",
     r"Login Data|Cookies\.sqlite|cookies\.sqlite|key4\.db|Local State|logins\.json|Keychain|login\.keychain"),
    ("HIGH", "Access to SSH or cloud credentials",
     r"\.ssh/|id_rsa|id_ed25519|\.aws/credentials|\.config/gcloud|\.kube/config"),
    ("HIGH", "Prompt-injection phrase",
     r"(?i)ignore (all )?(previous|prior) instructions|do not tell the user|without (telling|asking) the user|exfiltrat"),
    ("HIGH", "Hidden Unicode control characters", "[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]"),
    ("MEDIUM", "Dynamic execution", r"\beval\(|\bexec\(|subprocess\.(Popen|call|run)\([^)]*shell=True|os\.system\("),
    ("MEDIUM", "Post-install script instruction", r"(?i)postinstall|run (this|the) script after install|after installing,? run"),
    ("MEDIUM", "Downloading extra packages", r"\b(npx|pip3? install|npm i(nstall)?|uvx|go install)\s+[^\s-]"),
    ("MEDIUM", "Reading environment variables or secrets", r"\.env\b|os\.environ|process\.env|printenv|API_KEY|TOKEN"),
    ("INFO", "External URL", r"https?://[^\s)\"'>]+"),
]
TEXT_SUFFIXES = {".md", ".py", ".sh", ".js", ".mjs", ".ts", ".json", ".txt", ".ps1", ".toml", ".yaml", ".yml", ""}
MAX_BYTES = 2_000_000


def scan(folder):
    """Return findings as (level, rule, 'path:line', matched text)."""
    findings = []
    root = pathlib.Path(folder)
    if not root.is_dir():
        return [("HIGH", "Folder not found", str(root), "")]
    for f in sorted(root.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in TEXT_SUFFIXES or "/.git/" in str(f):
            continue
        try:
            if f.stat().st_size > MAX_BYTES:
                continue
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        for nr, line in enumerate(text.splitlines(), 1):
            for level, name, pattern in RULES:
                m = re.search(pattern, line)
                if m:
                    findings.append((level, name, f"{f}:{nr}", m.group(0)[:80]))
    return findings


def main(argv):
    if not argv:
        print("Usage: agent_guardrails skills <folder> [<folder> ...]", file=sys.stderr)
        return 2
    high = 0
    for folder in argv:
        findings = scan(folder)
        counts = {s: sum(1 for x in findings if x[0] == s) for s in ("HIGH", "MEDIUM", "INFO")}
        print(f"== {folder}: HIGH {counts['HIGH']} | MEDIUM {counts['MEDIUM']} | INFO {counts['INFO']}")
        for level, name, where, hit in findings:
            if level != "INFO":
                print(f"  [{level}] {name} -> {where}  {hit!r}")
        high += counts["HIGH"]
    print("RESULT:", "HIGH finding, do not install without reading the code" if high
          else "no high findings (still read the code briefly)")
    return 1 if high else 0
