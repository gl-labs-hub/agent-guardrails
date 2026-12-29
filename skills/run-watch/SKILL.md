---
name: run-watch
description: Use when a scheduled agent run or automation may have failed, been skipped or never run, and after setting up a new routine, so the failure is fixed or reported instead of staying unnoticed.
---

# Run watch

1. Describe the expected results in a config file: one `daily_log` check per log that gets a `## YYYY-MM-DD` section each day, and one `empty_dir` check per folder that collects rejected items. See `examples/runs/expected.json`.
2. Run `python3 -m agent_guardrails runs check --config <file> --state-dir <folder>` regularly, for example once a day.
3. Exit code 1 means new findings. Fix each one if you can and verify the result; otherwise pass it on to whoever is responsible. Never leave a failure only in a file.
4. If you notice a failure yourself and cannot pass it on, record it with `runs report --agent NAME --what TEXT --since TIME`. Close it with `runs resolve ID` once it is fixed. `runs open` lists what is still open.

"Set up" only means "running" after a real run produced the expected result.

Limit: the watch only sees what the config describes and reads local files only.
