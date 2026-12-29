"""Command line: python3 -m agent_guardrails {demo|evidence|runs|skills} ..."""
import argparse

from . import __version__, demo, evidence, runs, skills


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agent-guardrails", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="run one example through each check")

    e = sub.add_parser("evidence", help="check an evidence list (JSON file or - for stdin)")
    e.add_argument("file")

    r = sub.add_parser("runs", help="watch for scheduled runs that failed silently")
    rs = r.add_subparsers(dest="runs_command", required=True)
    state_opt = argparse.ArgumentParser(add_help=False)
    state_opt.add_argument("--state-dir", help="folder for the state file (default: current folder)")
    c = rs.add_parser("check", help="check expected results and report new failures", parents=[state_opt])
    c.add_argument("--config", required=True, help="JSON file with the expected results")
    c.add_argument("--dry-run", action="store_true", help="report without remembering")
    c.add_argument("--now", help="ISO time used instead of the clock (for tests)")
    m = rs.add_parser("report", help="record a failure by hand", parents=[state_opt])
    m.add_argument("--agent", required=True)
    m.add_argument("--what", required=True)
    m.add_argument("--since", required=True)
    d = rs.add_parser("resolve", help="close a failure recorded by hand", parents=[state_opt])
    d.add_argument("id")
    rs.add_parser("open", help="list everything still open", parents=[state_opt])

    s = sub.add_parser("skills", help="scan skill folders before installing them")
    s.add_argument("folders", nargs="*")

    args = ap.parse_args(argv)
    if args.command == "demo":
        return demo.run()
    if args.command == "evidence":
        return evidence.main([args.file])
    if args.command == "skills":
        return skills.main(args.folders)
    return runs.dispatch(args)
