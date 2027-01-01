# Abdul evolution

Self-improvement is implemented in `abdul/evolution/`.

```bash
abdul evolve --dry-run
abdul evolve --apply
```

Every cycle writes `evolution/logs/cycle_*.json` and appends `evolution/logs/history.jsonl`.

Safeguards: allow-listed paths, test suite, startup smoke check, automatic restore on failure, and optional auto-merge (`ABDUL_AUTO_MERGE`, default true).
