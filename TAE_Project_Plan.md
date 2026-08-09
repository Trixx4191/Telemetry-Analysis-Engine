# Telemetry Analysis Engine (TAE) — Project Plan

*"An AI-assisted motorsport telemetry platform for performance engineering, driver coaching and setup optimisation."*

This plan takes the original vision and turns it into something buildable — phased, with a real architecture, a unified data model across all three source types, and a set of upgrades that push it from "strong student project" to "looks like an internal tool at a race team."

---

## 1. What We're Adding On Top Of The Original Spec

The original doc nails the *what*. Here's what makes it sturdier and more impressive engineering-wise:

1. **Canonical telemetry schema + adapter pattern** — instead of writing separate analysis code per source, every source (FastF1, sim racing, generic CSV) gets normalized into one internal schema. This is the single most important architectural decision in the whole project — it's what lets you say "supports 3 data sources" honestly instead of having 3 parallel codebases.
2. **Confidence-scored everything** — every metric and recommendation carries a confidence value based on data quality (sample rate, missing channels, noise level). This was mentioned as a "wow feature" in the original — we're making it a first-class part of the data model, not a bolt-on.
3. **Physics sanity-checking layer** — before trusting derived metrics (e.g. estimated grip, slip angle), run them through basic physical plausibility checks (can't exceed known tyre grip limits, G-forces bounded by car class, etc). Catches pipeline bugs and builds trust in output.
4. **AI Engineer grounded in a tool-calling loop, not free text** — the LLM doesn't get raw telemetry. It gets function-calling access to your *already-computed* metrics (query_corner_metrics, compare_laps, get_tyre_degradation, etc). This is the difference between "an LLM wrapper" and "an AI Engineer that reasons over verified engineering data" — recruiters and interviewers will absolutely probe this distinction.
5. **Plugin/rule config system** — thresholds (e.g. "what counts as understeer") live in YAML/JSON config, not hardcoded, so the engine is tunable without redeploys. Also mentioned in original, formalized here as its own module.
6. **Proper test + validation harness from day 1** — synthetic telemetry generator (known ground-truth corner, known understeer signature) so you can unit-test detection logic against cases where you *know* the right answer. This is rare in student projects and a strong signal of engineering maturity.
7. **Caching layer for AI calls** — race weekends generate lots of repeated queries against the same session; cache LLM responses keyed on the underlying metric snapshot, both for cost and for demo speed.
8. **Multi-source panel UI, not per-source pages** — one unified session view where the source (FastF1 / sim / generic) is just a badge/filter, not a different app.

---

## 2. Canonical Data Model (the backbone)

Every adapter's job is to produce this shape, regardless of source:

```
Session
 ├── metadata: {source, track, driver, session_type, date, car_class}
 ├── laps: [Lap]
 │     └── Lap: {lap_number, lap_time, is_valid, channels: TelemetryFrame[]}
 │            └── TelemetryFrame: {t, distance, speed, rpm, gear, throttle,
 │                  brake, steering_angle, lat_g, long_g, gps_x, gps_y,
 │                  tyre_temp[4]?, tyre_press[4]?, damper[4]?, drs?, fuel_flow?}
 └── data_quality: {channel_availability, sample_rate_hz, confidence_flags}
```

- `TelemetryFrame` fields are `Optional` — a generic CSV upload might only have speed/throttle/brake/steering, while FastF1 gives you almost everything. Downstream modules must declare which fields they *require* and degrade gracefully (lower confidence score) when missing.
- Adapters: `FastF1Adapter`, `SimRacingAdapter` (iRacing/ACC CSV export), `GenericCSVAdapter` (column-mapping wizard — user maps their CSV headers to canonical fields once, template saved for reuse).

---

## 3. Architecture

```text
                         ┌─────────────┐
                         │   Sources   │
                         │ FastF1 API  │
                         │ Sim CSV     │
                         │ Generic CSV │
                         └──────┬──────┘
                                ▼
                     ┌────────────────────┐
                     │  Adapter Layer      │  → normalizes to canonical schema
                     └──────────┬─────────┘
                                ▼
                     ┌────────────────────┐
                     │  Cleaning + QC      │  → filtering, gap-fill, confidence scoring
                     └──────────┬─────────┘
                                ▼
                     ┌────────────────────┐
                     │  Corner Segmentation│  → GPS/curvature-derived, track-independent
                     └──────────┬─────────┘
                                ▼
        ┌───────────┬──────────┼──────────┬────────────┐
        ▼           ▼          ▼          ▼            ▼
   Driver Mod   Vehicle Bal  Tyre Mod   Brake Mod   Powertrain Mod
        └───────────┴──────────┼──────────┴────────────┘
                                ▼
                     ┌────────────────────┐
                     │ Lap-Time Sensitivity│
                     │  + Recommendation   │
                     │       Engine        │
                     └──────────┬─────────┘
                                ▼
                     ┌────────────────────┐
                     │   AI Engineer       │  → tool-calling over computed metrics
                     └──────────┬─────────┘
                                ▼
                          FastAPI backend
                                ▼
                     React + TS frontend (Plotly)
```

---

## 4. Tech Stack (high-grade choices, with reasoning)

| Layer | Choice | Why |
|---|---|---|
| Core language | Python 3.12 | ecosystem fit |
| Data processing | **Polars** (not pandas) | much faster on large telemetry frames, lazy eval, better for CI perf tests |
| Numerics/DSP | NumPy, SciPy (Savitzky–Golay, Butterworth filters) | as spec'd |
| ML | scikit-learn | clustering for corner classification, anomaly detection |
| Data validation | **Pandera** | schema-enforce the canonical model at ingestion, fail loudly on bad adapters |
| Backend | FastAPI + Pydantic v2 | typed contracts end-to-end, auto OpenAPI docs |
| AI layer | Anthropic API, tool-calling (function-calling loop) | grounded reasoning, not freeform |
| Storage | DuckDB (dev) → Postgres (prod) | DuckDB is perfect for local analytical queries on telemetry; Postgres for multi-user persistence |
| Caching | Redis | AI response cache, session cache |
| Frontend | React + TypeScript + Plotly.js | interactive telemetry traces |
| Testing | pytest + Hypothesis (property-based tests) + synthetic telemetry fixtures | catches edge cases, not just happy path |
| CI/CD | GitHub Actions | lint, test, build on every PR |
| Deployment | Docker Compose (local) → Fly.io or Railway (demo-hosted) | so you have a live link for recruiters, not just a repo |
| Config | YAML-based rule/threshold config, loaded via Pydantic Settings | tunable heuristics |

---

## 5. Phased Roadmap

Since there's no hard deadline, we build in **vertical slices** — each phase produces something demoable end-to-end, rather than finishing all backend before any frontend exists.

### Phase 0 — Foundation (get one full slice working)
- Canonical schema (Pydantic models) + Pandera validation
- FastF1 adapter only (fastest path to real, good-quality data)
- Corner segmentation (GPS + curvature-based)
- Minimal FastAPI endpoint: upload/select session → return segmented corners as JSON
- Minimal React page: load a session, plot speed trace with corner markers
- **Goal: prove the pipeline end-to-end on real F1 data before anything else**

### Phase 1 — Core Analysis Modules
- Driver Performance Engine (braking, steering, throttle, racing line, consistency)
- Vehicle Balance Detection (understeer/oversteer inference)
- Confidence scoring wired through every metric
- Synthetic telemetry test fixtures + unit tests for each detector

### Phase 2 — Tyre, Brake, Powertrain Modules
- Tyre Intelligence, Brake Performance, Powertrain modules
- Physics sanity-check layer for all derived quantities

### Phase 3 — The Differentiators
- Lap-Time Sensitivity decomposition (the "why 0.18s" breakdown)
- Engineering Recommendation Engine with evidence + confidence
- Driver Comparison (overlay two laps)

### Phase 4 — AI Engineer
- Tool-calling loop: define functions the model can call (get_corner_metrics, compare_laps, get_recommendations, etc.)
- Response caching (Redis) keyed on metric snapshot hash
- Chat interface in frontend

### Phase 5 — Multi-Source Expansion
- Sim racing adapter (iRacing/ACC CSV export)
- Generic CSV adapter + column-mapping wizard UI
- Unified session panel: source shown as a badge/filter, same UI for all three

### Phase 6 — Polish for Portfolio
- Full test suite + coverage report
- Documentation: physics/assumptions behind every metric (README per module)
- CI/CD pipeline, Dockerized deploy, live hosted demo
- Performance benchmark: full stint processed in seconds (publish the number)

---

## 6. Suggested Repo Structure

```
tae/
├── backend/
│   ├── adapters/          # fastf1_adapter.py, sim_adapter.py, generic_csv_adapter.py
│   ├── schema/             # canonical Pydantic models + Pandera schemas
│   ├── pipeline/           # cleaning, corner segmentation, QC
│   ├── modules/            # driver.py, vehicle_balance.py, tyre.py, brake.py, powertrain.py
│   ├── recommendations/    # lap_time_sensitivity.py, recommendation_engine.py
│   ├── ai_engineer/        # tool-calling loop, prompt templates, cache
│   ├── config/             # rules.yaml, thresholds.yaml
│   ├── api/                # FastAPI routers
│   └── tests/
│       ├── fixtures/       # synthetic telemetry with known ground truth
│       └── unit/ + integration/
├── frontend/
│   └── src/ (React + TS, Plotly components, session panel, AI chat)
├── docker-compose.yml
├── .github/workflows/ci.yml
└── docs/                   # per-module physics/assumptions writeups
```

---

## 7. Immediate Next Steps (Sprint 1)

1. Set up repo skeleton + Docker Compose (Postgres/DuckDB + Redis + backend + frontend containers)
2. Define canonical Pydantic schema + Pandera validators
3. Build FastF1 adapter, pull one real session (pick a specific GP/session to anchor early testing)
4. Build corner segmentation from GPS + curvature
5. Wire up FastAPI endpoint + one React page rendering a speed trace with detected corners
6. Set up GitHub Actions CI running pytest on push

Once that vertical slice works end-to-end on real data, everything after is additive — each module plugs into the same pipeline.

---

## 8. Open Decisions Worth Locking In Early

- **Track/session to anchor testing on**: pick one real GP session (e.g. a wet/dry mixed session shows more interesting behavior than a clean quali lap) — will save time not re-choosing later.
- **LLM cost management**: tool-calling loops can rack up tokens fast; worth deciding early whether to cap turns per query or summarize tool results before feeding back to the model.
- **Auth/multi-user**: not in the original spec — decide now whether this is single-user (simpler, faster) or needs accounts (more "product-like" for a portfolio demo).
