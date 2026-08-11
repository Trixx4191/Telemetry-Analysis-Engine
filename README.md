# Telemetry Analysis Engine (TAE) — Phase 0 + 1 + 2 + 3 + 4

An AI-assisted motorsport telemetry platform for performance engineering,
driver coaching and setup optimisation. See `TAE_Project_Plan.md` (in your
outputs) for the full roadmap.

- **Phase 0**: canonical schema, adapters, corner segmentation, minimal API.
- **Phase 1**: Driver Performance Engine + Vehicle Balance Detection.
- **Phase 2**: Tyre Intelligence, Brake Performance, Powertrain, config system, physics sanity-check layer.
- **Phase 3**: Lap-Time Sensitivity decomposition + the Engineering Recommendation Engine.
- **Phase 4**: the AI Engineer — a tool-calling loop grounded in every module above, plus response caching.

## What's here (Phase 4 additions)

- **`backend/ai_engineer/tools.py`** — the model's ONLY way to see session
  data. Every tool wraps an already-tested module (driver performance,
  balance, tyre, brake, powertrain, lap-time sensitivity,
  recommendations) — the model never sees raw telemetry and can't
  fabricate a number that didn't come from a real computation.
- **`backend/ai_engineer/loop.py`** — the multi-turn tool-calling
  orchestration. Written against a minimal `LLMClient` protocol matching
  the real Anthropic SDK's response shape, so the exact same loop code
  runs against either the real SDK (`AnthropicSDKClient`) or a scripted
  mock — which is what makes the orchestration logic (multi-tool-call
  turns, the turn cap, tool-error handling) actually testable without a
  live API key.
- **`backend/ai_engineer/cache.py`** — response cache keyed on
  `(session snapshot hash, question)`. In-memory for now; the interface
  is intentionally Redis-shaped so swapping in a real Redis client later
  (see project plan Phase 6) is a one-file change.
- **New `/sessions/{id}/ask` endpoint** — POST a question, get back an
  answer plus the full tool-call trace (for transparency/debugging).
- **`backend/tests/`** — 60 tests total. 17 new in Phase 4: all 9 tools
  exercised against real synthetic sessions (including confirming errors
  come back as data, not exceptions); the loop tested against a scripted
  mock client covering single-turn answers, multi-tool-call turns, tool
  errors passed back to the model, the turn-limit cutoff behaving
  gracefully, and — importantly — that a cache hit genuinely skips
  calling the model at all (verified by handing the second call an
  empty mock that would raise if it were ever invoked).

## Important: what's tested here vs. what needs your own API key

**No `ANTHROPIC_API_KEY` is available in this sandbox**, so I could not
make a single live call to the model. What I could and did fully verify:

- Every tool (`get_tyre_report`, `compare_laps`, etc.) end-to-end against
  real synthetic data — this needs zero network access, since it's just
  wrapping the modules from Phases 1-3.
- The entire loop's control flow — multi-turn tool use, error handling,
  turn limits, caching — against a scripted `MockLLMClient` that mimics
  the real SDK's response shape closely enough that the loop code is
  identical either way.

What I could NOT verify: an actual model call, i.e. whether the real
Claude API, given these exact tool schemas and system prompt, asks for
the right tools and writes a good final answer. **Set
`ANTHROPIC_API_KEY` and hit `POST /sessions/{id}/ask?question=...` to
test that** — if the model's tool choices seem off, the fix is almost
always in the tool `description` fields in `tools.py`, not the loop
logic itself.

## Try Phase 4

```bash
export ANTHROPIC_API_KEY=sk-...
curl -X POST "http://127.0.0.1:8123/sessions/synthetic-latest/ask?question=What%20should%20I%20focus%20on%20for%20this%20stint?"
```

Without a key set, this endpoint returns a clean 503 explaining why,
rather than crashing or pretending to work — verified live in this
sandbox (that part doesn't need a key to test).

## Try the Phase 3 endpoints

- **`backend/modules/lap_time_sensitivity.py`** — attributes the time
  delta between two laps to specific corners/straights, using DISTANCE
  (not time) as the alignment axis, since corner positions are fixed by
  track geometry regardless of pace. Segment deltas are verified to
  reconcile back to the actual total lap-time difference (tested to
  within ~0.01-0.05s on synthetic data). Also reports which driver
  metrics (braking point, apex speed, throttle pickup) differed most in
  each segment — explicitly labeled as correlation, not causation.
- **`backend/recommendations/engine.py`** — synthesizes balance, tyre,
  brake, and powertrain findings across a stint into structured
  recommendations, each with cited evidence and a confidence score.
  Requires a *pattern* (e.g. the same understeer direction repeating
  across ≥2 corners) before calling it a setup characteristic — a single
  corner showing bias is reported as corner-specific, not surfaced as a
  car-wide recommendation. Everything sorted by confidence.
- **`backend/tests/`** — 43 tests total. New in Phase 3: lap-time
  decomposition tested against a direct, localized speed penalty
  (proving time loss correctly concentrates in the affected corner and
  is correctly attributed to apex speed); recommendation engine tested
  against injected tyre decay, brake fade, and multi-corner vs
  single-corner balance bias (confirming the "needs a pattern, not one
  outlier" rule actually holds).

## Three real bugs found and fixed in this phase — the most consequential yet

1. **Corner arc length was tied to a fixed number of TIME-steps, not a
   fixed physical DISTANCE.** When cornering speed changed (e.g. due to
   grip decay), the corner covered a different amount of ground in the
   same 30 steps — meaning the corner's position literally drifted along
   the track between laps. This broke the entire premise of
   distance-based lap comparison. Same root issue existed in the
   straight-line phase (step count was estimated from entry speed, which
   differs between laps, silently drifting total lap distance by ~25m).
   Fixed by switching corner, braking, and straight phases to
   distance-domain integration (fixed distance step, time derived from
   local speed) — physically correct, since real track geometry doesn't
   change with how fast you drive it. Verified by checking total lap
   distance matches exactly between differing-pace laps of the same
   synthetic track (it now does, to the 10th decimal).
2. **The `lap_time_sensitivity` module was computing driver-performance
   metrics for lap B using lap A's corner segment indices** — silently
   wrong whenever frame counts differ between laps (which is normal).
   Caught because "associated factors" (braking point / apex speed
   diffs) were coming back empty even when a real difference existed.
   Fixed by segmenting each lap independently and matching by
   `corner_index`, not by shared frame position.
3. Along the way, confirmed a real *design* issue rather than a bug: the
   original test for "understeer costs lap time" assumed `balance_bias`
   (which only perturbs the reported `lat_g` signal used by the balance
   *classifier*) would also show up as slower lap times — it doesn't,
   by design, because the classifier needs speed held independent of the
   injected bias for its residual-based detection to be testable at all.
   Conflating the two would have broken the balance classifier's tests
   to fix the lap-time tests, or vice versa. Resolved by adding a
   separate `speed_penalty` parameter to the synthetic generator,
   keeping the two test concerns cleanly independent.

## Try the Phase 3 endpoints

```bash
curl "http://127.0.0.1:8123/sessions/synthetic-latest/compare-laps?lap_a=1&lap_b=4"
curl "http://127.0.0.1:8123/sessions/synthetic-latest/recommendations"
```

## Try the Phase 2 endpoints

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

## Next steps (Phase 5)

See `TAE_Project_Plan.md` — sim racing (iRacing/ACC CSV export) and
generic-CSV adapters, plus the column-mapping wizard UI, bring real
multi-source support. Everything built so far is source-agnostic by
design (the adapter pattern from Phase 0), so this is additive, not a
rewrite. After that, Phase 6 is the React frontend + Docker/CI polish.
