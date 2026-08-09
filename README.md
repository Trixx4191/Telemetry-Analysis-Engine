# Telemetry Analysis Engine (TAE) — Phase 0 + 1

An AI-assisted motorsport telemetry platform for performance engineering,
driver coaching and setup optimisation. See `TAE_Project_Plan.md` (in your
outputs) for the full roadmap.

- **Phase 0**: canonical schema, adapters, corner segmentation, minimal API — one proven vertical slice.
- **Phase 1**: Driver Performance Engine + Vehicle Balance Detection, both built on top of Phase 0's corner segmentation.

## What's here

- **`backend/schema/models.py`** — the canonical telemetry schema every
  data source gets normalized into.
- **`backend/adapters/`** — `base.py` (interface), `fastf1_adapter.py`
  (real F1 data), `synthetic.py` (generates known-ground-truth telemetry,
  now with multi-lap variance + injectable understeer/oversteer bias, for
  testing without network access).
- **`backend/pipeline/segmentation.py`** — track-independent corner
  detection (braking zone → turn-in → apex → exit → full throttle),
  derived from speed/steering/lat-G, not hardcoded positions.
- **`backend/modules/driver_performance.py`** — per-corner braking,
  steering, throttle, and racing-line metrics, plus a cross-lap
  consistency report (std dev of braking point, apex speed, etc.).
  Every result carries a `confidence` score based on which channels
  were actually available.
- **`backend/modules/vehicle_balance.py`** — classifies entry/mid/exit
  of every corner as neutral/understeer/oversteer. Self-calibrates a
  steering-gain model per lap (fits `lat_g ≈ k · steering_angle · (speed/100)²`
  by least squares) rather than assuming a fixed car constant — see the
  module docstring for the full physics reasoning and stated limitations.
- **`backend/api/main.py`** — FastAPI endpoints: create a session, fetch
  corners/trace/driver-report/balance-report/consistency-report.
- **`backend/tests/`** — 16 tests. Segmentation is validated against
  known apex locations; driver metrics against known braking/deceleration
  behavior and injected lap-to-lap noise; vehicle balance against
  *injected* understeer/oversteer signatures with known magnitude and
  location — including confirming the classifier does NOT false-positive
  on unbiased corners or phases.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the tests

```bash
pytest backend/tests/ -v
```

All 6 tests should pass — they validate corner count, apex position
(within 3-frame tolerance), braking-precedes-apex ordering, exit-speed
recovery, graceful handling of zero-corner laps, and data quality scoring.

## Run the API

```bash
uvicorn backend.api.main:app --reload --port 8123
```

Then:

```bash
# create a synthetic 3-corner session
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3"

# get detected corners
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/corners"

# get the raw trace for plotting
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/trace"
```

## ⚠️ About the FastF1 adapter

`FastF1Adapter` is written and ready, but the `fastf1` package fetches
data live from F1's timing/Ergast mirrors at runtime — it needs open
outbound internet access. If you're developing inside a sandboxed
environment with a restricted network allowlist, `fastf1.get_session(...)`
will fail to reach those hosts.

**Run and test the FastF1 adapter from your own machine** (normal
internet access), for example:

```python
from backend.adapters.fastf1_adapter import FastF1Adapter

session = FastF1Adapter().load(year=2023, gp="Silverstone", session_type="Q", driver="VER")
print(len(session.laps), "laps loaded")
```

Everything downstream (segmentation, API, and every future analysis
module) is source-agnostic — once `FastF1Adapter.load()` returns a
`Session`, it's indistinguishable from synthetic or CSV data to the rest
of the pipeline. That's the whole point of the adapter pattern.

## Try the Phase 1 endpoints

```bash
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3&n_laps=5&noise_std=0.04"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/driver-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/balance-report?lap_number=1"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/consistency-report"
```

## A note on how the vehicle balance classifier was validated

Rather than just checking the code runs, the tests inject a *known*
understeer/oversteer signature (e.g. "reduce lat_g by 50% during corner-2
entry only") via `SyntheticAdapter(balance_bias=...)` and assert the
classifier both catches it AND doesn't flag the unbiased corners/phases.
While tuning the detection threshold, a bias of ~40% sat right at the
sensitivity boundary — the classifier's response is graded/monotonic
rather than a hard cliff, which is what you'd want from something making
real engineering calls. Worth knowing about before treating any single
borderline classification as gospel — that's exactly what the confidence
score is for.

## Next steps (Phase 2)

See `TAE_Project_Plan.md` — Tyre Intelligence, Brake Performance, and
Powertrain modules, plus the physics sanity-check layer, build directly
on top of Phase 1's driver performance and balance modules.
