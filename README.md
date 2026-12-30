# Sample training plans

Generates sample 8-week running plans for three athlete profiles, checks them against coaching rules in plain Python, lets an LLM repair what fails, and publishes only the plans that pass.

**Live:** https://dhia-bk.github.io/training-plan-samples/

## Pipeline (LangGraph)

```
plan ──> check ──pass──> publish
  ^ │       │
  └─┘     fail (≤3 rounds)
 (bad      v
 output)  repair ──> check
```

| Step | Kind | Input → output |
|---|---|---|
| `plan` | LLM agent | profile → `Plan` (Pydantic, 8 weeks × 7 days). Re-runs once if the output is truncated or fails the schema. |
| `check` | Plain Python (`checks.py`) | plan → list of `Violation(rule, week, day, actual, allowed)` |
| `repair` | LLM agent | plan + exact violations → full corrected plan. Max 3 rounds. The log records each day-level change. |
| `publish` | Plain Python | passing plan → `docs/plans/<id>.html` with a "Passed N rules after X repairs" badge. Every profile → `docs/status/<id>.json`. `docs/index.html` lists the passing plans and the rejected ones with the reason. |

Rules: days/week = profile and ≥1 rest day · weekly km +10% max (measured against the last normal week, so a planned `lighter_week` is allowed) · long run ≤35% of weekly km · no back-to-back hard days · ≥75% of weekly minutes easy · week 8 ≤60% of peak km · race on week 8 day 7 at the goal distance · no easy run faster than 4:00/km.

Every event goes to `logs/run_log.jsonl`: time, profile, step, attempt, violations, repair changes and outcome. Engineering fixes are logged with `python -m src.plan_pipeline.run_log --error ... --fix ... --commit <hash>`.

## Run

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # set ANTHROPIC_API_KEY, OPENAI_API_KEY or OPENROUTER_API_KEY (MODEL optional)
.venv/bin/python run.py                 # all profiles
.venv/bin/python run.py beginner-half   # one profile
.venv/bin/python -m pytest -q           # checker + graph tests (fake LLM, no key needed)
```

Model settings: temperature 0.2, 120 s timeout, 1 retry, 8192 max output tokens.

## Results (first real run, `~openai/gpt-luna-latest` via OpenRouter)

All 3 profiles passed the 8 rules on the first try, with 0 repairs. To test the repair agent against the real model, `python -m scripts.repair_drill sub45-10k` creates a real plan, injects 3 labelled faults and runs check → repair → check. Every log line is marked `drill: true` and nothing is published. The drill's fresh plan also had a real planner error: week 8 had 6 training days instead of 5. One repair round fixed all 5 violations.

## Limitations

- **The race day is left out of the volume, intensity, growth and taper rules.** It is judged only by the race rule. Without this, a half-marathon plan starting at 15–20 km/week can't pass: peak ≈ 27 km, so 60% ≈ 16 km, which is less than the 21.1 km race.
- `masters-half-comeback` starts at 20 km/week. The brief gave no number, so I chose it (about 30 km/week before the 3-week break).
- The rules are general guidelines, not personal coaching. There's no check on pace for tempo or interval sessions, terrain, or injury history.
- Plans are created on each run. There's no cache, because a cache would hide real model failures from the log.
- There's no Langfuse tracing. The JSONL log is the only trace.
