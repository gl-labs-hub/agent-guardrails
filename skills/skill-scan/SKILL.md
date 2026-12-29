---
name: skill-scan
description: Use before installing or enabling an agent skill, plugin or instruction folder from an outside source, to flag common malicious patterns.
---

# Skill scan

1. Download or unpack the skill into a separate folder. Do not install it yet.
2. Run `python3 -m agent_guardrails skills <folder>`.
3. Exit code 1 means a high-risk pattern was found. Read every listed line and do not install the skill unless the finding is clearly harmless.
4. Exit code 0 means no high-risk pattern was found. Still read the code briefly, and look at any MEDIUM findings.

Limit: pattern matching misses new or obfuscated tricks and can flag harmless text. It does not replace reading the code.
