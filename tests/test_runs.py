import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def cli(*args, stdin=None, cwd=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-m", "agent_guardrails", *map(str, args)],
                          input=stdin, capture_output=True, text=True, cwd=cwd or ROOT, env=env)

LOG_FAILED = """# Nightly log

## 2026-12-28
- First run: check could not be completed, input was unreadable.
"""
LOG_OK = """# Nightly log

## 2026-12-28
- 4 inputs checked, nothing unusual.
"""


class RunWatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        self.rejected = self.d / "rejected"
        self.rejected.mkdir()
        self.log = self.d / "log.md"
        self.state = self.d / "state"

    def tearDown(self):
        self.tmp.cleanup()

    def config(self, rejected=None):
        cfg = {"timezone": "UTC", "checks": [
            {"id": "nightly-log", "kind": "daily_log", "agent": "report-agent", "path": str(self.log),
             "due": "22:30", "grace_minutes": 90, "since": "2026-12-28",
             "failure_markers": ["could not be completed", "unreadable", "failed", "aborted", "skipped"]},
            {"id": "rejected-jobs", "kind": "empty_dir", "agent": "worker-agent",
             "path": str(rejected or self.rejected), "suffix": ".json"},
        ]}
        (self.d / "expected.json").write_text(json.dumps(cfg))

    def run_cli(self, *args):
        r = cli("runs", *args)
        return r.returncode, r.stdout

    def check(self, now, *extra):
        return self.run_cli("check", "--config", self.d / "expected.json", "--state-dir", self.state, "--now", now, *extra)

    def test_failure_marker_in_log(self):
        self.config()
        self.log.write_text(LOG_FAILED)
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("could not be completed", out)
        self.assertIn("2026-12-28", out)

    def test_rejected_items_reported_reason_files_ignored(self):
        self.config()
        self.log.write_text(LOG_OK)
        (self.rejected / "job-1.json").write_text("{}")
        (self.rejected / "job-2.json").write_text("{}")
        (self.rejected / "job-1.reason.txt").write_text("why")
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("job-1.json", out)
        self.assertIn("job-2.json", out)
        self.assertNotIn("reason.txt", out)
        self.assertNotIn("report-agent", out)

    def test_all_good(self):
        self.config()
        self.log.write_text(LOG_OK)
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 0)
        self.assertIn("Nothing new", out)

    def test_missing_day_entry(self):
        self.config()
        self.log.write_text(LOG_OK)
        code, out = self.check("2026-12-30T07:30")
        self.assertEqual(code, 1)
        self.assertIn("no entry for 2026-12-29", out)

    def test_missing_log_file(self):
        self.config()
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("log file is missing", out)

    def test_empty_entry(self):
        self.config()
        self.log.write_text("# log\n\n## 2026-12-28\n\n")
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("empty", out)

    def test_before_first_due_run_no_alarm(self):
        self.config()
        self.log.write_text("# empty\n")
        code, _ = self.check("2026-12-28T21:00")
        self.assertEqual(code, 0)

    def test_today_due_only_after_deadline_plus_grace(self):
        self.config()
        self.log.write_text(LOG_OK)
        code, _ = self.check("2026-12-29T23:00")
        self.assertEqual(code, 0)
        code, out = self.check("2026-12-30T00:05")
        self.assertEqual(code, 1)
        self.assertIn("2026-12-29", out)

    def test_not_reported_twice_but_still_open(self):
        self.config()
        self.log.write_text(LOG_FAILED)
        self.assertEqual(self.check("2026-12-29T07:30")[0], 1)
        code, out = self.check("2026-12-29T08:30")
        self.assertEqual(code, 0)
        self.assertIn("Nothing new", out)
        _, out = self.run_cli("open", "--state-dir", self.state)
        self.assertIn("nightly-log:2026-12-28:failed", out)

    def test_dry_run_keeps_finding_new(self):
        self.config()
        self.log.write_text(LOG_FAILED)
        self.check("2026-12-29T07:30", "--dry-run")
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("could not be completed", out)

    def test_report_open_resolve(self):
        self.config()
        self.log.write_text(LOG_OK)
        code, out = self.run_cli("report", "--state-dir", self.state, "--agent", "report-agent",
                                 "--what", "routine could not check", "--since", "2026-12-28 22:30")
        self.assertEqual(code, 0)
        key = out.split()[-1]
        _, out = self.run_cli("report", "--state-dir", self.state, "--agent", "report-agent",
                              "--what", "routine could not check", "--since", "2026-12-28 22:30")
        self.assertIn("Already open", out)
        _, out = self.run_cli("open", "--state-dir", self.state)
        self.assertIn(key, out)
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("routine could not check", out)
        self.assertEqual(self.check("2026-12-29T07:30")[0], 0)
        self.assertEqual(self.run_cli("resolve", "--state-dir", self.state, key)[0], 0)
        _, out = self.run_cli("open", "--state-dir", self.state)
        self.assertIn("Nothing open", out)
        self.assertEqual(self.run_cli("resolve", "--state-dir", self.state, key)[0], 1)

    def test_recurrence_is_reported_again(self):
        self.config()
        self.log.write_text(LOG_OK)
        item = self.rejected / "a.json"
        item.write_text("{}")
        self.assertEqual(self.check("2026-12-29T07:30")[0], 1)
        item.unlink()
        self.assertEqual(self.check("2026-12-29T08:00")[0], 0)
        item.write_text("{}")
        code, out = self.check("2026-12-29T09:00")
        self.assertEqual(code, 1)
        self.assertIn("a.json", out)

    def test_unreadable_folder_is_reported(self):
        self.config(rejected=self.d / "does-not-exist")
        self.log.write_text(LOG_OK)
        code, out = self.check("2026-12-29T07:30")
        self.assertEqual(code, 1)
        self.assertIn("cannot be read", out)

    def test_relative_paths_resolve_against_config(self):
        cfg = {"checks": [{"id": "r", "kind": "empty_dir", "path": "rejected", "suffix": ".json"}]}
        (self.d / "expected.json").write_text(json.dumps(cfg))
        (self.rejected / "x.json").write_text("{}")
        r = cli("runs", "check", "--config", self.d / "expected.json", "--state-dir", self.state)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("x.json", r.stdout)

    def test_bad_config_exit_2(self):
        (self.d / "expected.json").write_text('{"checks": [{"id": "a", "kind": "other", "path": "x"}]}')
        code, _ = self.check("2026-12-29T07:30")
        self.assertEqual(code, 2)
        (self.d / "expected.json").write_text("{broken")
        self.assertEqual(self.check("2026-12-29T07:30")[0], 2)
        self.config()
        self.assertEqual(self.check("yesterday")[0], 2)


if __name__ == "__main__":
    unittest.main()
