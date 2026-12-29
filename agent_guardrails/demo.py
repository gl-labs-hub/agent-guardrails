"""Demo: runs one example through each check and verifies the expected outcome.

Works on a temporary copy of the examples, so nothing in the repository changes.
Exit code 0 when every step behaved as expected.
"""
import contextlib
import io
import pathlib
import shutil
import tempfile

from . import evidence, runs, skills

_HERE = pathlib.Path(__file__).resolve().parent
EXAMPLES = _HERE.parent / "examples" if (_HERE.parent / "examples").is_dir() else _HERE / "examples"


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _capture(fn, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*a)
    return code, out.getvalue().rstrip()


def _indent(text):
    return "\n".join("    " + line for line in text.splitlines())


def run(examples=EXAMPLES):
    if not examples.is_dir():
        print(f"Examples folder not found: {examples}")
        return 2
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp) / "examples"
        shutil.copytree(examples, work)

        print("1. Evidence check: is the answer ready to send?")
        for name, want in (("weak.json", 1), ("ready.json", 0)):
            code, out = _capture(evidence.main, [str(work / "evidence" / name)])
            print(f"  {name}: exit {code}")
            print(_indent(out))
            ok &= code == want

        print("\n2. Run watch: did a scheduled run fail without anyone noticing?")
        state = str(pathlib.Path(tmp) / "state")
        cfg = str(work / "runs" / "expected.json")
        steps = [("first check", "2026-12-29T07:30", 1), ("second check, same findings", "2026-12-29T08:30", 0)]
        for label, now, want in steps:
            args = _Args(config=cfg, dry_run=False, now=now)
            code, out = _capture(runs.dispatch, _Args(runs_command="check", state_dir=state, **vars(args)))
            print(f"  {label} at {now}: exit {code}")
            print(_indent(out))
            ok &= code == want
        code, out = _capture(runs.dispatch, _Args(runs_command="open", state_dir=state))
        print("  still open:")
        print(_indent(out))

        print("\n3. Skill scan: is a skill folder safe to install?")
        for name, want in (("clean-skill", 0), ("risky-skill", 1)):
            code, out = _capture(skills.main, [str(work / "skills" / name)])
            print(f"  {name}: exit {code}")
            print(_indent(out.replace(str(work) + "/", "examples/")))
            ok &= code == want

    print("\nDemo", "passed: every step behaved as expected." if ok else "FAILED: a step gave an unexpected result.")
    return 0 if ok else 1
