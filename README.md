# agent-guardrails

Three small, dependency-free checks that stop an AI agent from sending an unbacked answer, losing a failed run, or installing a risky skill.

The tools grew out of operating a team of Grok Bots. They were generalized and rewritten in English for this repository. They use only the Python standard library (Python 3.9 or newer) and never contact the network.

## Get started

Two steps:

1. Clone this repository and run the demo:

   ```bash
   git clone https://github.com/gl-labs-hub/agent-guardrails
   cd agent-guardrails
   python3 -m agent_guardrails demo
   ```

2. Point one check at your own files:

   ```bash
   python3 -m agent_guardrails evidence my-check.json
   python3 -m agent_guardrails runs check --config expected.json --state-dir .guardrails
   python3 -m agent_guardrails skills path/to/skill-folder
   ```

No setup beyond Python is needed. The commands above run straight from the checkout.

## Overview

| Command | Use it when | Exit codes |
|---|---|---|
| `evidence` | An agent is about to send an answer about money, health, law, contracts, accounts, deployments or publications. It checks the written evidence list behind the answer. | 0 pass, 1 fail, 2 unreadable input |
| `runs` | Scheduled agent runs should leave a result. It reports missing, empty or failed daily log entries, rejected items, and failures recorded by hand, each only once. | 0 nothing new, 1 new finding, 2 config error |
| `skills` | A skill folder from outside is about to be installed. It flags common malicious patterns. | 0 no high finding, 1 high finding, 2 no folder |
| `demo` | You want to see all three checks on bundled examples. | 0 demo behaved as expected |

Each check also has a short skill file for agents: [evidence-check](skills/evidence-check/SKILL.md), [run-watch](skills/run-watch/SKILL.md), [skill-scan](skills/skill-scan/SKILL.md).

## Evidence check

The agent writes down the claims its answer depends on and the sources it read. The check fails the list when a claim has no current, direct evidence, when nobody looked for counter-evidence, when sources contradict each other, when a restriction rests on a single source, or when costs of a money decision are not stated. A claim the answer openly marks as not established (`"open": true`) is allowed.

Weak list:

```bash
python3 -m agent_guardrails evidence examples/evidence/weak.json
```

```text
FAIL: fix 3 point(s) before sending.
- COSTS: Costs and fees of the whole path are missing. ...
- C1 "Switching the backup plan saves money" COUNTER: No targeted search for counter-evidence. ...
- C1 "Switching the backup plan saves money" STALE: Only outdated web sources. ...
```

The corrected list in `examples/evidence/ready.json` passes. Input can also come from standard input with `-`. The full input format is described at the top of [evidence.py](agent_guardrails/evidence.py).

## Run watch

You describe what a successful run leaves behind: a daily log with a dated section (`## YYYY-MM-DD`), or a folder for rejected items that should stay empty. See [examples/runs/expected.json](examples/runs/expected.json).

```bash
python3 -m agent_guardrails runs check --config examples/runs/expected.json --state-dir /tmp/guardrails-demo --now 2026-12-29T07:30
```

```text
2 new:
- report-agent: the entry for 2026-12-28 reports a failure: "Run skipped: input folder could not be read."
- worker-agent: rejected item job-1042.json.
```

A second check reports `Nothing new.`, while `runs open` still lists both findings. A finding that disappears and comes back is reported again. An agent that cannot pass a failure on can record it with `runs report --agent NAME --what TEXT --since TIME`, and `runs resolve ID` closes it. `--dry-run` shows findings without remembering them.

## Skill scan

```bash
python3 -m agent_guardrails skills examples/skills/risky-skill
```

```text
== examples/skills/risky-skill: HIGH 1 | MEDIUM 0 | INFO 1
  [HIGH] Download piped directly into a shell -> examples/skills/risky-skill/SKILL.md:5  (matched text shown here)
RESULT: HIGH finding, do not install without reading the code
```

| Level | Pattern |
|---|---|
| HIGH | Download piped directly into a shell |
| HIGH | Encoded payload that is decoded before use |
| HIGH | Access to browser passwords or cookies |
| HIGH | Access to SSH or cloud credentials |
| HIGH | Prompt-injection phrases |
| HIGH | Hidden Unicode control characters |
| MEDIUM | Dynamic execution |
| MEDIUM | Instructions to run a script after installation |
| MEDIUM | Fetching extra packages |
| MEDIUM | Reading environment variables or secrets |
| INFO | External URLs (counted, not listed) |

Only HIGH findings change the exit code. MEDIUM findings are hints to look closer.

## Limits

- The evidence check judges the evidence list, not the truth of a source. An agent that writes down evidence it never read will pass.
- The run watch only sees what the config describes, and it reads local files only. For a remote machine, copy or mount the files first. Daily logs must use `## YYYY-MM-DD` headings.
- The skill scan is pattern matching. It misses new or obfuscated tricks and can flag harmless text. Always read the code as well.
- The skill scan flags its own rule file and its tests, because they contain the patterns it looks for. Scan the folder you want to inspect, not this repository. This README and the skill files are tested to stay free of findings.
- Passing a check is a gate, not a guarantee.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT, see [LICENSE](LICENSE).
