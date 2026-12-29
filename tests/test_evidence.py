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

from agent_guardrails import evidence


def strict(**kw):
    d = {"level": "strict", "today": "2026-12-29", "prior_records_checked": True,
         "claims": [{"text": "The stated deadline matches the current rule",
                     "counter_evidence_searched": True,
                     "evidence": [{"kind": "authority", "source": "authority-page",
                                   "date": "2026-11-10", "supports": True}]}]}
    d.update(kw)
    return d


def codes(d):
    return " ".join(evidence.check(d))


class EvidenceCheck(unittest.TestCase):
    def test_direct_current_source_passes(self):
        self.assertEqual(evidence.check(strict()), [])

    def test_missing_cost_counter_and_stale_hint(self):
        d = strict(money=True, claims=[{"text": "The new plan is cheaper", "evidence": [
            {"kind": "blog", "source": "review", "date": "2024-02-10", "supports": True}]}])
        out = codes(d)
        for c in ("COSTS", "COUNTER", "STALE"):
            self.assertIn(c, out)

    def test_no_supporting_evidence(self):
        d = strict(claims=[{"text": "Price is 10", "counter_evidence_searched": True, "evidence": []}])
        self.assertIn("EVIDENCE", codes(d))

    def test_old_direct_source_is_stale(self):
        d = strict(claims=[{"text": "Dose", "counter_evidence_searched": True, "evidence": [
            {"kind": "authority", "source": "guideline", "date": "2023-05-01", "supports": True}]}])
        self.assertIn("STALE", codes(d))

    def test_old_law_marked_still_valid_passes(self):
        d = strict(claims=[{"text": "Rule applies", "counter_evidence_searched": True, "evidence": [
            {"kind": "authority", "source": "law", "date": "2019-01-01", "supports": True, "still_valid": True}]}])
        self.assertEqual(evidence.check(d), [])

    def test_hint_only_is_not_direct(self):
        d = strict(claims=[{"text": "Fee is 1 percent", "counter_evidence_searched": True, "evidence": [
            {"kind": "blog", "source": "blog-post", "date": "2026-12-01", "supports": True}]}])
        self.assertIn("DIRECT", codes(d))

    def test_conflict_fails(self):
        d = strict(claims=[{"text": "Open on Sundays", "counter_evidence_searched": True, "evidence": [
            {"kind": "vendor", "source": "a", "date": "2026-12-01", "supports": True},
            {"kind": "web", "source": "b", "date": "2026-12-02", "supports": False}]}])
        self.assertIn("CONFLICT", codes(d))

    def test_user_record_beats_older_help_page(self):
        d = strict(money=True, costs_stated=True, claims=[{"text": "Payout works", "counter_evidence_searched": True,
            "evidence": [{"kind": "email", "source": "confirmation", "date": "2026-10-14", "supports": True},
                         {"kind": "help", "source": "help-page", "date": "2024-05-01", "supports": False}]}])
        self.assertEqual(evidence.check(d), [])

    def test_user_record_against_claim_fails(self):
        d = strict(claims=[{"text": "Works", "counter_evidence_searched": True, "evidence": [
            {"kind": "help", "source": "help-page", "date": "2026-12-01", "supports": True},
            {"kind": "email", "source": "rejection", "date": "2026-12-03", "supports": False}]}])
        self.assertIn("USER_RECORD", codes(d))

    def test_vendor_against_user_record_is_conflict(self):
        d = strict(claims=[{"text": "Works", "counter_evidence_searched": True, "evidence": [
            {"kind": "email", "source": "confirmation", "date": "2026-12-01", "supports": True},
            {"kind": "vendor", "source": "vendor-page", "date": "2026-12-03", "supports": False}]}])
        self.assertIn("CONFLICT", codes(d))

    def test_restriction_on_single_source(self):
        d = strict(claims=[{"text": "Only by mail", "restriction": True, "counter_evidence_searched": True,
            "evidence": [{"kind": "help", "source": "help-page", "date": "2026-12-01", "supports": True},
                         {"kind": "vendor", "source": "help-page", "date": "2026-12-01", "supports": True}]}])
        self.assertIn("SINGLE_SOURCE", codes(d))

    def test_open_claim_passes(self):
        d = strict(money=True, costs_stated=True, claims=[{"text": "Fee unknown", "counter_evidence_searched": True,
                                                          "open": True, "evidence": []}])
        self.assertEqual(evidence.check(d), [])

    def test_missing_source(self):
        d = strict(claims=[{"text": "Deadline", "counter_evidence_searched": True, "evidence": [
            {"kind": "authority", "date": "2026-11-10", "supports": True}]}])
        self.assertIn("SOURCE", codes(d))

    def test_missing_date(self):
        d = strict(claims=[{"text": "Deadline", "counter_evidence_searched": True, "evidence": [
            {"kind": "authority", "source": "page", "supports": True}]}])
        self.assertIn("DATE", codes(d))

    def test_quick_for_everyday(self):
        self.assertEqual(evidence.check({"level": "quick", "domain": "everyday"}), [])

    def test_quick_with_money_needs_strict(self):
        self.assertIn("LEVEL", codes({"level": "quick", "money": True}))

    def test_quick_in_strict_domains(self):
        for domain in ("health", "deployment", "legal", "account"):
            self.assertIn("LEVEL", codes({"level": "quick", "domain": domain}), domain)

    def test_publication_only_strict_with_facts(self):
        self.assertEqual(evidence.check({"level": "quick", "domain": "publication"}), [])
        self.assertIn("LEVEL", codes({"level": "quick", "domain": "publication", "factual_claims": True}))

    def test_prior_records(self):
        self.assertIn("PRIOR", codes(strict(prior_records_checked=False)))
        self.assertEqual(evidence.check(strict(prior_records_checked="not_applicable")), [])
        self.assertEqual(evidence.check(strict(prior_records_checked="no_access")), [])
        self.assertIn("PRIOR", codes(strict(prior_records_checked="no_access", depends_on_prior_record=True)))
        opened = strict(prior_records_checked="no_access", depends_on_prior_record=True,
                        claims=[{"text": "Earlier record unreadable", "counter_evidence_searched": True,
                                 "open": True, "evidence": []}])
        self.assertEqual(evidence.check(opened), [])

    def test_no_claims(self):
        self.assertIn("CLAIMS", codes(strict(claims=[])))

    def test_bad_level_and_format(self):
        self.assertIn("FORMAT", codes({"level": "loose"}))
        self.assertIn("FORMAT", codes([]))

    def test_cli_exit_codes_file_and_stdin(self):
        data = json.dumps(strict())
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "check.json"
            p.write_text(data)
            r = cli("evidence", p)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = cli("evidence", "-", stdin=data)
        self.assertEqual(r.returncode, 0, r.stdout)
        r = cli("evidence", "-", stdin=json.dumps(strict(claims=[])))
        self.assertEqual(r.returncode, 1)
        r = cli("evidence", ROOT / "does-not-exist.json")
        self.assertEqual(r.returncode, 2)
        r = cli("evidence", "-", stdin="{broken")
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
