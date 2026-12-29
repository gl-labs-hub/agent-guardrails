---
name: evidence-check
description: Use before sending an answer or proposal about money, transfers, irreversible actions, health, law, contracts, accounts, deployments or publications, to check that the evidence behind it is good enough.
---

# Evidence check

1. Write the claims the answer depends on and the sources you actually read into a JSON file, using the format described at the top of `agent_guardrails/evidence.py`. Use a new file for each run, or pass the JSON on standard input with `-`.
2. Run `python3 -m agent_guardrails evidence <file>`.
3. On `FAIL`, fix each listed point: find current, direct evidence, search for counter-evidence, settle contradictions, state total costs, or say openly that a claim is not established and mark it `"open": true`.
4. Send the answer only after `PASS`.

Everyday answers, learning, conversation and status updates can use `{"level": "quick"}`.

Limit: the check judges the evidence list, not whether a source is true.
