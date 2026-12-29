"""agent-guardrails: three small checks for agent workflows.

- evidence: check the evidence list behind a consequential answer before it is sent.
- runs: notice scheduled agent runs that failed or never happened without anyone noticing.
- skills: scan an agent skill folder for common malicious patterns before installing it.

Standard library only. Nothing here contacts the network.
"""

__version__ = "0.1.0"
