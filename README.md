# Telemetry Analysis Engine (TAE) — Phase 0 + 1 + 2

An AI-assisted motorsport telemetry platform for performance engineering,
driver coaching and setup optimisation. See `TAE_Project_Plan.md` (in your
outputs) for the full roadmap.

- **Phase 0**: canonical schema, adapters, corner segmentation, minimal API.
- **Phase 1**: Driver Performance Engine + Vehicle Balance Detection.
- **Phase 2**: Tyre Intelligence, Brake Performance, Powertrain, plus a config system and a physics sanity-check layer everything else can lean on.

## What's here (Phase 2 additions)

- **`backend/config/rules.yaml` + `rules.py`** — every threshold and
  physical constant (car mass, understeer/oversteer thresholds, redline,
  etc.) lives here, typed via Pydantic. Swap in a different YAML file to
  retune the whole engine for a different car class without touching code.
- **`backend/pipeline/physics_validation.py`** — flags telemetry frames
  outside physically plausible bounds (impossible speed/lat_g/steering)
  *before* downstream modules trust them. Tested by literally injecting
  a 900 km/h speed reading and a 15g corner into synthetic data and
  confirming both get caught, while a clean lap produces zero flags.
- **`backend/modules/tyre.py`** — estimates a per-lap "grip index" (peak
  lat_g achieved per corner, averaged) and fits a linear trend across a
  stint. No source gives us real tyre wear data, so this is explicitly
  an estimate — see the module docstring for exactly what it can and
  can't tell you.
- **`backend/modules/brake.py`** — brake energy per zone (real physics:
  ΔKE = ½m(v₁²−v₂²)), a lumped thermal proxy, and fade detection by
  comparing each corner's peak deceleration against its own first-lap
  baseline across a stint.
- **`backend/modules/powertrain.py`** — shift detection, early-upshift
  flagging vs a target RPM, coast/lift-and-coast segment detection, gear
  usage by distance. Reports low confidence and skips shift metrics
  outright when gear/rpm aren't available (common outside FastF1).
- **`backend/tests/`** — 33 tests total. New in Phase 2: tyre degradation
  tested against *injected* known grip decay; brake fade tested against
  *injected* known fade starting at a specific lap; powertrain shift/coast
  detection tested against both the synthetic stint and a hand-built
  early-upshift case; physics validation tested against deliberately
  implausible injected values.

## Two real bugs caught and fixed in this phase (worth knowing about)

1. **Brake thermal proxy was reading ~1960°C after a single braking
   zone** — the lumped thermal-mass constant in `rules.yaml` was
   miscalibrated (too low), overstating temperature rise per unit
   energy by ~10x. Fixed by recalibrating `energy_per_degree_j_per_c`
   so a heavy braking zone from ~300 km/h reads a plausible ~150-200°C
   rise, matching known carbon-brake behavior.
2. **Gear-band RPM interpolation had an off-by-one** in the synthetic
   generator — it was looking up each band's *own* max speed as its
   lower bound instead of the *previous* band's max speed, which
   collapsed the RPM calculation to a near-constant value regardless of
   where the car actually sat within a gear. Every shift RPM in test
   output was landing suspiciously exactly on `rpm_lo` — that pattern is
   what caught it. Fixed the index; shifts now correctly cluster near
   redline under full acceleration, as they should.

## Try the Phase 2 endpoints

```bash
curl -X POST "http://127.0.0.1:8123/sessions/synthetic?n_corners=3&n_laps=8&grip_decay_per_lap=0.03&brake_fade_from_lap=5"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/tyre-stint-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/brake-stint-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/powertrain-report"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/laps/1/physics-check"
```

## Try the Phase 1 endpoints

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

## Next steps (Phase 3)

See `TAE_Project_Plan.md` — Lap-Time Sensitivity decomposition and the
Engineering Recommendation Engine build directly on top of everything in
Phase 1 + 2 (corner metrics, balance classification, tyre/brake/powertrain
reports all become inputs to "why is this lap 0.18s slower, and what
should change").
