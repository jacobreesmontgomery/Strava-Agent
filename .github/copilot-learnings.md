---
applyTo: "**"
description: "Agent-discovered learnings and patterns. Entries are proposed by Copilot and approved via git review. Supplements copilot-instructions.md with empirical findings."
---

# Agent Learnings

This file captures gotchas and non-obvious findings discovered during development. Only add entries for repeated failures, surprising behavior, or pitfalls not already documented in copilot-instructions.md.

## Format

```
### YYYY-MM-DD: <Short title>
- **Context:** What was happening when this was discovered
- **Learning:** The actionable insight or rule
- **Category:** debugging | architecture | tooling | testing | deployment
```

## Entries

<!-- Agent: append new entries below this line -->

### 2026-06-02: Strava summary vs detailed activity types

- **Context:** Google Sheets sync was typed against detailed activities but `get_activities` returns summaries
- **Learning:** Always use `services/strava_service.py` to normalize Strava responses; never type summary results as detailed activities.
- **Category:** debugging

### 2026-06-02: Scheduler lifecycle ownership

- **Context:** Daily sync scheduler was leaking orphan jobs on restart
- **Learning:** Initialize scheduled tasks in `setup/dependencies.py` and shut them down in app lifespan cleanup.
- **Category:** architecture

### 2026-06-02: Multi-athlete env config with legacy fallback

- **Context:** Expanding Google Sheets sync to multiple athletes
- **Learning:** Model per-athlete targets as one JSON env var; preserve single-athlete env fallback for zero-break rollout.
- **Category:** architecture
