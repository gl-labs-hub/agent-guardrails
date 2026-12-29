"""Evidence check: validates the evidence list behind a consequential agent answer.

The agent writes down the claims its answer depends on and the evidence it read for
each claim. This check decides whether that list is good enough to send the answer.
It checks the structure and quality of the evidence list, not whether a source is true.

Input format (strict):
{
  "level": "strict",
  "today": "2026-12-29",
  "money": true,
  "costs_stated": true,
  "prior_records_checked": true,
  "claims": [
    {"text": "...", "restriction": true, "counter_evidence_searched": true,
     "evidence": [{"kind": "vendor", "source": "https://example.org/pricing",
                   "date": "2026-11-01", "supports": true}]}
  ]
}
Everyday answers: {"level": "quick"} is enough.

Optional "domain": money | transfer | irreversible | health | legal | contract | account |
    deployment | publication | routine_post | learning | game | conversation | encouragement |
    everyday | status
    "quick" in a strict domain fails with LEVEL.
kind, direct:   user | email | account | onchain | file | vendor | authority | original
kind, hint:     help | web | blog | forum | social | ai
Every piece of evidence needs "source" (short name or URL of the source that was read).
prior_records_checked: true | "not_applicable" | "no_access"
    "no_access" only blocks when "depends_on_prior_record": true and not every claim is open.
Optional per claim:    "open": true  = the answer openly says this is not established
                                       and does not recommend acting on it.
Optional per evidence: "still_valid": true = checked that an older source still applies
                                       (law, guideline) or is a historical original.
"""
import json
import sys
from datetime import date

DIRECT = {"user", "email", "account", "onchain", "file", "vendor", "authority", "original"}
HINT = {"help", "web", "blog", "forum", "social", "ai"}
USER_SIDE = {"user", "email", "account", "onchain", "file"}
CURRENT_DAYS = 365
STRICT_DOMAINS = {"money", "transfer", "irreversible", "health", "legal", "contract", "account", "deployment"}
EXEMPT_DOMAINS = {"routine_post", "learning", "game", "conversation", "encouragement", "everyday", "status"}


def _date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value + "-01" if len(value) == 7 else value)
    except ValueError:
        return None


def _source_key(item):
    return item.get("source") or item.get("kind")


def _has_source(item):
    return isinstance(item.get("source"), str) and item["source"].strip() != ""


def _strict_required(d):
    if d.get("money") is True:
        return True
    domain = d.get("domain")
    if domain in STRICT_DOMAINS:
        return True
    if domain in {"publication", "routine_post"}:
        return d.get("factual_claims") is True
    return False


def check(d):
    """Return a list of findings. An empty list means PASS."""
    f = []
    if not isinstance(d, dict):
        return ["FORMAT: The input must be a JSON object."]
    level = d.get("level", "strict")
    if level == "quick":
        if _strict_required(d):
            f.append("LEVEL: This domain requires the strict check. Set level to 'strict' and list the evidence.")
        return f
    if level != "strict":
        return ['FORMAT: level must be "strict" or "quick".']

    today = _date(d.get("today")) or date.today()

    prior = d.get("prior_records_checked")
    claims0 = d.get("claims") if isinstance(d.get("claims"), list) else []
    all_open = bool(claims0) and all(isinstance(c, dict) and c.get("open") is True for c in claims0)
    if prior == "no_access":
        if d.get("depends_on_prior_record") is True and not all_open:
            f.append("PRIOR: The proposal depends on an earlier record of the user that could not be read. "
                     "Say so openly and mark every claim that depends on it with 'open': true.")
    elif prior is not True and prior != "not_applicable":
        f.append("PRIOR: Nobody checked whether earlier records or cases exist for this. "
                 "Check them and set true; if no earlier case is possible, set 'not_applicable'.")
    if d.get("money") is True and d.get("costs_stated") is not True:
        f.append("COSTS: Costs and fees of the whole path are missing. Add up every step and state the total up front.")

    claims = d.get("claims")
    if not isinstance(claims, list) or not claims:
        f.append("CLAIMS: No load-bearing claim named. Write down the few claims the proposal depends on.")
        return f

    for i, c in enumerate(claims, 1):
        if not isinstance(c, dict):
            f.append(f"C{i} FORMAT: A claim must be an object.")
            continue
        name = f"C{i} \"{str(c.get('text', '?'))[:70]}\""
        is_open = c.get("open") is True
        items = c.get("evidence") if isinstance(c.get("evidence"), list) else []
        items = [b for b in items if isinstance(b, dict)]

        if c.get("counter_evidence_searched") is not True:
            f.append(f"{name} COUNTER: No targeted search for counter-evidence. "
                     "Search with the opposite wording and record the result.")

        for b in items:
            if b.get("kind") not in DIRECT | HINT:
                f.append(f"{name} KIND: Unknown evidence kind {b.get('kind')!r}.")
            if not _has_source(b):
                f.append(f"{name} SOURCE: Evidence without \"source\". Add the short name or URL of the source read.")

        pro = [b for b in items if b.get("supports") is True]
        con = [b for b in items if b.get("supports") is False]

        def current(b):
            dt = _date(b.get("date"))
            if dt is None:
                return False
            return b.get("still_valid") is True or (today - dt).days <= CURRENT_DAYS

        user_con = [b for b in con if b.get("kind") in USER_SIDE]
        user_pro = [b for b in pro if b.get("kind") in USER_SIDE and current(b)]
        if user_con:
            f.append(f"{name} USER_RECORD: An earlier record of the user contradicts this claim. "
                     "The user's proven path takes precedence; adjust the proposal.")
        elif con and pro and not is_open:
            if user_pro and all(b.get("kind") in HINT for b in con):
                pass  # a current user record supports it, only hint sources disagree: the user record wins
            else:
                f.append(f"{name} CONFLICT: Evidence contradicts itself. Settle which one applies, "
                         "or say the uncertainty openly and set \"open\": true.")

        if is_open:
            continue

        if not pro:
            f.append(f"{name} EVIDENCE: No evidence for this claim. Find current, direct evidence "
                     "or say openly that it is not established ('open': true).")
            continue

        if any(_date(b.get("date")) is None for b in pro):
            f.append(f"{name} DATE: Evidence without a valid date (YYYY-MM-DD). Use the date of the source; "
                     "if the page has no date and was checked live, use the retrieval date.")

        if not [b for b in pro if b.get("kind") in DIRECT and current(b)]:
            if any(b.get("kind") in DIRECT for b in pro):
                f.append(f"{name} STALE: Only outdated direct evidence (older than 12 months). "
                         "Confirm with a current source, or check whether it still applies or is a historical "
                         "original (then 'still_valid': true).")
            elif all(not current(b) and _date(b.get("date")) is not None for b in pro):
                f.append(f"{name} STALE: Only outdated web sources. Find current, direct evidence "
                         "(vendor, authority, original, account or user records).")
            else:
                f.append(f"{name} DIRECT: Only hints from web, help pages, blogs or AI. "
                         "Find current, direct evidence.")

        if c.get("restriction") is True:
            sources = {_source_key(b) for b in pro}
            if len(sources) < 2 and not any(b.get("kind") in USER_SIDE for b in pro):
                f.append(f"{name} SINGLE_SOURCE: A 'does not work' or 'only this way' rests on a single source. "
                         "Check a second, independent source or an earlier record of the user.")
    return f


def main(argv):
    if len(argv) != 1:
        print("Usage: agent_guardrails evidence <check.json|->", file=sys.stderr)
        return 2
    try:
        raw = sys.stdin.read() if argv[0] == "-" else open(argv[0], encoding="utf-8").read()
        d = json.loads(raw)
    except (OSError, ValueError) as e:
        print(f"ERROR: file unreadable or not JSON: {e}", file=sys.stderr)
        return 2
    findings = check(d)
    if findings:
        print(f"FAIL: fix {len(findings)} point(s) before sending.")
        for x in findings:
            print("- " + x)
        return 1
    print("PASS: The evidence list meets the evidence check.")
    return 0
