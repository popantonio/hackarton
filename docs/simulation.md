# Simulation and evaluation

Run these commands from the repository root with Python 3.11 or later.
The fixture and local choice model use the standard library and work offline.

```sh
python -m simulation demo --details
python -m simulation run --headliner "Night Tram" --concept "Open-air summer show" --price-eur 60
python -m fan_data demo --seed 17 | python -m simulation run --panel - --concept "Livestream concert" --price-eur 20
python -m simulation evaluate
python -m unittest discover -s tests -v
```

`demo` replays [eight fixed answers](../simulation/fixtures/demo.json) through
the validator and scorer. The lineup segment has three favorable votes out of
four and two prices at or above €60 out of three known prices. The value
segment has prices €0, unknown and €65, giving a median of €32.50.
General has no known prices and access has no personas.

`run` and `evaluate` default to the [2,000-person demo panel](fan-data.md)
with seed 42. Pass `--panel path.json` or `--panel -` for a full panel or its
`fan_data` wrapper. A summary lacks the required personas. Use `--batch-size`
and `--retries` to change the defaults of 25 and one extra attempt per batch.
The CLI writes JSON to stdout. Invalid inputs return an error on stderr.
A failed run returns its partial report on stdout and exits with code 1.

## Organizer integration

Use the authenticated workspace's `AudienceStore` to retrieve a permitted
panel. The CLI works with trusted local inputs and provides no authentication.

```python
from simulation import Scenario, SimulationRun
from simulation.providers import ChoiceModel

panel = store.get_panel(panel_id)["panel"]
offer = Scenario(price_eur=60, headliner="Night Tram", concept="Open-air summer show")
run = SimulationRun(panel, offer, ChoiceModel())
pending = run.report()
result = run.execute(retries=1)
if result["status"] == "failed":
    diagnostics = run.report(details=True)
    result = run.execute()  # retry the unresolved personas in this run
```

Provide a nonblank headliner, concept or both. `Scenario` also takes an optional
`announcement_text` of up to 2,000 characters. Build an offer from a draft with
`simulation.announcement.offer(text, price_eur=None, headliner=None, concept=None)`.
It matches artists and aliases from the [festival profiles](fan-data.md#festival-profiles)
ignoring case and diacritics, and also picks up performers outside the lineup
from phrasing such as `Travis Scott is coming`, `X și Y vin la` or `Headliner: X`.
The first performer mentioned becomes the headliner, and the first line becomes
the concept when none is named. Prices are read in EUR or lei, with lei converted
at the profile rate. A price stated outright wins (the lowest one). Otherwise the
first change (`up by 15 euros`, `20% off`, `cu 10 euro mai ieftine`) is applied to
the current price, the profile's full-festival price from `anchor_price`. With
neither, the current price stands. Keyword arguments win over the text; the
organizer passes only the text. `parse(text)` returns `artists`,
`unlisted_artists`, `headliner`, `prices` (each `set`, `increase` or `decrease`),
`current_price_eur`, `price_change_eur`, `price_basis` (`named`, `change` or
`current`), `price_eur` and `type` (`full_drop`, `lineup`, `pricing` or
`concept`) for display. Campaign drafts
receive only the headliner, concept and price. The price is a positive EUR
number with at most two decimal places. Each submission creates a fresh run ID.
Only the static example uses a fixed ID. Keep the run in its private workspace
and call `report()` for progress while a worker executes it. State lives in
memory for the lifetime of the instance. Starting a new process creates a new run.

| Field | Meaning |
| --- | --- |
| `run_id`, `scenario`, `provider` | Run identity, normalized offer including `price_eur`, and model or fixture name |
| `status` | `pending` before and during processing, `completed` once every persona has a valid answer, `failed` when retries leave gaps. Only completed runs are eligible for organizer approval. |
| `accounting` | Accepted and outstanding personas, failures by reason, cumulative batch attempts, provider errors, missing and invalid rows, duplicates and unexpected IDs. Event counts include retries. |
| `simulated` | Always true. Label the displayed results **Simulated**. |
| `overall`, `segments` | Metrics for the pooled responses and for each declared `segment_id`, including empty groups |
| `responses`, `failures` | Private details only with `--details` or `report(details=True)`. Validated answers and unresolved IDs with reasons `missing`, `invalid`, `provider_error` or `provider_unavailable`. |

Each answer must copy the current `run_id`, requested `persona_id` and its
`segment_id`. It must include a boolean `support`, an `objection` category
or null, and numeric `max_wtp_eur` or null. Categories are `price`, `lineup`,
`access`, `experience`, `timing` and `other`. An invalid row contributes
to no metric. Only the first valid answer for a persona in this run counts.
Completion is idempotent and concurrent executions serialize.

- `persona_count` is the intended sample. `hype_pct` is 100 times
  `favorable_count / support_count` among valid answers.
- `objections` lists categories by descending response count, then alphabetically.
- `median_wtp_eur` and `at_or_above_pct` use `price_count` known prices.
  Zero counts. Null does not. `at_or_above_count` includes the asking price.
  A median can fall halfway between two cents.
- Percentages use a 0–100 scale rounded to two decimals. An empty denominator
  yields null. Display it as unavailable. Overall metrics pool valid answers,
  so the panel's segment mix is already reflected.

## Model choices

`choice-v1` is an uncalibrated random utility model. Its assumed median
budget starts at €60 with log standard deviation 0.45. A streaming keyword
halves the budget, the value segment multiplies it by 0.75, a named headliner
multiplies it by 1.2 for lineup personas, and a focus match adds 10%.
Offer-specific log-normal variation represents individual taste. A logistic
choice depends on price relative to budget and expression. Persona-based seeds
keep each person's draws paired across batches, retries and price changes.
The coefficients are assumptions. Use this baseline for exploring the workflow,
and treat demand estimates as uncertain.

`choice-v2` (`simulation.providers.ChoiceModelV2`, `--provider choice-v2`) is
the organizer default. It is also uncalibrated: nothing below was fitted to
ticket sales, so read its numbers as directional. Each factor multiplies a
persona's budget, and each has a test for its direction.

| Factor | Assumption |
| --- | --- |
| Starting budget | Log-normal with standard deviation 0.45, around a median set so 70% of fans can afford the festival's current price before other factors (`BASELINE_WILLING`). The current price is the full-run price at the cheapest published per-day rate (Beach Please €182, so a median of about €230), or €60 without a profile. Fans who comment mostly buy tickets, so the current price sits below most budgets. |
| Price sensitivity | `high` ×0.7, `low` ×1.3, `medium` and `unknown` ×1 |
| Engagement | `repeat` ×1.1, `superfan` ×1.25 |
| Favorite announced | ×1.35 and +0.5 log-odds when the headliner or announcement names an artist the fan mentioned, including artists outside the festival lineup |
| Favorites missing | ×0.9 when the fan mentioned artists but none are announced |
| Lineup interest | ×1.1 when the fan cares about lineups and artists are announced |
| Value segment, stream | ×0.85 and ×0.5, as in `choice-v1` |

Personas from version 1 panels have no traits. For them, a named artist gives
lineup personas ×1.2. A declined offer's objection is the strongest negative
factor: `price` when the budget is below the price, then `lineup`, `access`,
`experience`, and `timing` for general fans. Persona-based seeds keep each
fan's draws paired across prices and offers, so comparisons between drafts
are less noisy than independent runs.

### Verdict

The organizer adds `verdict` (from `simulation.verdict.assess`) to completed
model runs. Fixed-answer runs get none, because they ignore the offer.

| Field | Meaning |
| --- | --- |
| `score` | 0–100: 40% favorable support, 40% share willing to pay the asking price, 20% support among `repeat` and `superfan` personas. Missing parts are left out and the rest reweighted |
| `verdict` | `GO` when the score is at least 65 and its range starts at 50 or more, `NO-GO` below 40, otherwise `REVISE` |
| `range`, `components[*].range` | 95% ranges from 500 resamples of the real authors behind the panel (`author_ref`) |
| `author_count`, `warning` | Real authors behind the panel, and a warning below 30 authors or when the panel has no author references |

The weights and thresholds are assumptions to discuss, not a sales forecast.
Ranges show how much the result depends on which fans happened to comment.
They do not include model error, so they understate the real uncertainty.

### Price sweep and levers

`simulation.levers.explore` re-runs the same panel and model at 60% to 140% of
the asking price in 10-point steps, and with each festival artist at least one
real author mentioned as headliner. Artists nobody mentioned are skipped,
because their differences would only be random taste. The organizer shows the
sweep and up to three levers: the lower prices (80% or 90%) and headliners
that raise the score most, plus the highest price (110% to 140%) that keeps the
score within 2 points. Paired persona draws keep the differences due to the
change tested, but the effects are simulated, not forecasts.

### Reactions by fan type

`simulation.reactions.describe` groups a run's responses by segment,
engagement level and language, keeps up to six groups holding at least 5% of
the panel, and writes one templated sentence per group: its share of the panel,
favorable share, median willingness to pay, the most cited objection among
those who declined, and the artists its fans mention most. No fan comment is
quoted or paraphrased. Version 1 panels group by segment only.

`--provider chat` opts into sending the offer and synthetic personas to a
trusted HTTPS JSON chat service. Configure `HACKARTON_CHAT_URL` with the full
endpoint path, `HACKARTON_MODEL` and `HACKARTON_API_KEY` in the environment.
Keep credentials out of command arguments and source control. The endpoint
must accept bearer authentication, system and user messages and JSON object
response format. The first choice's message content must encode an object
with a `responses` array matching the answer contract. Provider calls can
incur charges. Missing configuration or invalid output never switches models.
HTTP 401, 403, 404 and 429 stop further calls in that execution. Check access,
the URL and rate limits before retrying.
Only synthetic IDs, known segments, focus and expression go to the provider
alongside the run ID and scenario. Keep personal information out of offers.

## Held-out comparison for hackarton-lv7.4

On 2026-12-12, `python -m simulation evaluate` compared `choice-v1` with
[Laura-Sophie Rolf's 2022 survey, §4.3](https://monami.hs-mittweida.de/frontdoor/deliver/index/docId/13495/file/BA_50456_Laura-Sophie-Rolf_geschwaerzt.pdf#page=40).
The survey screened for prior concert or stream attendance. Questions 4 and 7
asked about maximum spending for each format using the same EUR bands.
At the €56 lower boundary, add the €56–70 and over-€70 bands. The published
shares are 31% + 38% for in-person and 0% + 1% for streaming
([figures 7–8 and table 2](https://monami.hs-mittweida.de/frontdoor/deliver/index/docId/13495/file/BA_50456_Laura-Sophie-Rolf_geschwaerzt.pdf#page=42)).
Only aggregate observations are used. No survey responses enter the panel,
model requests or fitting.

| Offer at €56 | Survey share (n=93) | Simulated share (n=2,000) | Simulation minus survey | Rank in both |
| --- | ---: | ---: | ---: | ---: |
| In-person concert | ≈69% | 50.15% | −18.85 points | 1 |
| Livestream concert | ≈1% | 8.90% | +7.90 points | 2 |

Both rank the in-person concert first by share willing to pay at least €56.
The model understates that share for the venue and overstates it for the stream.
The survey reports rounded bands from the same 93 people, so the gaps are
approximate. The bands cannot establish exact medians or favorable support at
the offer price. The survey was a convenience sample during the pandemic.
The demo represents 20 fictional messages sampled with replacement. These
results provide a comparison of formats and cannot validate a specific
organizer's demand, sales volume or conversion rate.

For another held-out comparison, use `evaluate --survey path.json` with the
[aggregate survey format](../simulation/fixtures/holdout.json). Record the
source, limitations and at least two unique offers with their known price
sample sizes and shares. Keep the evaluation responses separate from panel
generation and tuning. The evaluator runs those exact offers on the same panel,
ranks by share at or above price before rounding, preserves ties and reports rank disagreements
and signed percentage-point gaps. It rejects incomplete runs and offers without
any valid price observations.
