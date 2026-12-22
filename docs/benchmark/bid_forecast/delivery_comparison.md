<a id="top"></a>

# Bid forecasts and simulated delivery

## Experimental setup

The benchmark compares CPM selection before launch and impression delivery after launch. Each result combines a scenario, a search algorithm and a delivery policy, replayed across multiple random seeds.

1. **Scenario** sets traffic forecast, seasonal profile, tag probabilities, targeting,
   competitor campaigns, prices, budget, minimum impressions and LP mode.
   The replay can differ from the forecast in traffic or audience composition.
2. **Algorithm** (legacy, grid, adaptive) receives predictive parameters and selects CPM.
   Impressions and costs are evaluated by the seasonal LP-model of traffic distribution.
   Future queries, their random outcomes and simulation results are not available to the algorithm.
3. **Delivery policy** (budget_only, plan_capped, seasonal_pacing)
   delivery at a fixed price: cash quota, ceilings of the LP-plan, the pace of impressions.
   Requests go through the SDK filters, then balancer.auction selects the winner.
4. **Seed** specifies random flow and winner selection.
   Every comparison inside a scenario uses the same requests and starting random state.
   Coinciding price, LP plan and restrictions use one cached result.
   These are not independent observations.

Launch date: 2026-12-03T09:40:27.250853+00:00. Seeds: 0, 1, 2, 3, 4.

The benchmark uses synthetic streams and does not train on historical data. Each delivered impression is charged at the winning campaign’s CPM. Total revenue sums those payments.

**Contents**

- [Algorithms, delivery constraints and scenarios](#guide)
- [Scenario details](#scenarios)
- [Delivery and total revenue](#delivery)
- [Search cost and completeness](#search)
- [Findings](#findings)
- [Limitations](#limits)
- [Charts and full results](#materials)

The benchmark recomputes the delivery plan at every recommended price using the corrected evaluator. The legacy column retains the legacy bid and forecast, so a recorded forecast of zero can coexist with a nonzero replay plan at that price.

<a id="guide"></a>

## Algorithms, delivery constraints and scenarios

### How the algorithms choose a price

Seasonal linear programming (LP) divides traffic into hourly slots and targeting segments. The allocation maximizes revenue for the given prices, traffic and quotas. At each candidate CPM the new campaign has an impression cap of `floor(effective budget × 1000 / CPM)`. The effective budget includes allowed overspend. The LP estimates impressions, spend and competitor losses relative to `current_report`.

| Algorithm | Procedure and guarantees |
| --- | --- |
| `legacy` | Bisects from `min_bid` to an upper bound limited by `max_bid` and the CPM affordable at the minimum impression goal. Stops at 0.01 CPM. It assumes feasibility changes monotonically, checks impressions and spending, and checks competitor losses in mode 4. It does not evaluate endpoints separately and can return a starting endpoint with an empty report. It checks spending with the budget tolerance but calculates the impression cap without it. |
| `grid` | Checks prices from `min_bid` at 0.5 CPM intervals, including `max_bid`. It checks the minimum, effective budget, fixed volumes, `min_vol` and allowable losses. Evaluating in objective order makes the first feasible price optimal on the grid. A proof of infeasibility requires covering the grid, subject to the 10,000-evaluation cap. |
| `adaptive` | Uses the same 0.5 CPM grid and constraints. Samples bounds, seven interior points and ticks near competitors’ prices, then bisects remaining intervals, prioritizing feasibility transitions. It skips intervals that cannot improve the best price. The 32-evaluation cap can leave better prices untested (`optimality=unresolved`) or return `search_exhausted` when no feasible price was found. |

The CPM remains fixed throughout replay. The search uses the supplied forecast and does not train a model.

### Delivery constraints

| Policy | Simulation limits |
| --- | --- |
| `budget_only` | The new campaign has a budget-based impression cap and competitors retain their original quotas. Winner weights come from the LP plan and targeting probabilities. Campaigns may deliver beyond their LP allocations within these caps. |
| `plan_capped` | All campaigns are also capped by their LP allocations. Winner weights remain fixed. Unused impressions cannot increase another campaign beyond its allocation. |
| `seasonal_pacing` | Plan and budget caps still apply. The new campaign also has a cumulative seasonal cap and its weight is updated every 100 requests using deviations from the planned impressions and spend. CPM remains fixed. |

SDK filters enforce campaign status, dates, targeting, frequency caps and minimum spacing. These scenarios set no per-user caps.

LP modes govern the forecast allocation. Mode 1 allows free reallocation, mode 2 preserves the competitors’ `current_report` volumes, mode 3 checks `min_vol` and mode 4 caps total competitor impression losses.

<a id="scenarios"></a>

### Scenario details

- [`control_free`](#scenario-control_free)
- [`control_fixed`](#scenario-control_fixed)
- [`control_min_volume`](#scenario-control_min_volume)
- [`equal_bounds`](#scenario-equal_bounds)
- [`maximize_competitor_60`](#scenario-maximize_competitor_60)
- [`cannibalization_disconnected`](#scenario-cannibalization_disconnected)
- [`impossible_target`](#scenario-impossible_target)
- [`tolerance_needed`](#scenario-tolerance_needed)
- [`traffic_shortage`](#scenario-traffic_shortage)
- [`targeting_shift`](#scenario-targeting_shift)
- [`overlapping_targeting`](#scenario-overlapping_targeting)
- [`adaptive_threshold`](#scenario-adaptive_threshold)
- [`seasonal_peak`](#scenario-seasonal_peak)
- [`single_campaign`](#scenario-single_campaign)
- [`many_competitors`](#scenario-many_competitors)
- [`broad_targeting`](#scenario-broad_targeting)
- [`narrow_targeting`](#scenario-narrow_targeting)

<a id="scenario-control_free"></a>

#### `control_free`

**Free reallocation. The LP can change every campaign volume (mode 1).** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-control_fixed"></a>

#### `control_fixed`

**Fixed competitor commitments. The LP preserves exactly 3,000 competitor impressions (mode 2).** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 2. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-control_min_volume"></a>

#### `control_min_volume`

**Mode 3 smoke test with a contractual minimum volume of zero.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 3. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-equal_bounds"></a>

#### `equal_bounds`

**Single allowed price of 10 CPM with zero competitors. Tests evaluation at coincident bounds.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 10–10 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-maximize_competitor_60"></a>

#### `maximize_competitor_60`

**Maximize CPM against a competitor at 60 CPM with a 10,000-impression quota.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to maximize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 60, quota 10000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-cannibalization_disconnected"></a>

#### `cannibalization_disconnected`

**Mode 4 with a zero-loss limit. Feasible bids can form disconnected regions.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 4. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-impossible_target"></a>

#### `impossible_target`

**An impression minimum of 9,000 against 6,000 expected Moscow requests.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 9000 impressions, range 1–50 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-tolerance_needed"></a>

#### `tolerance_needed`

**A budget of 10 with 10% tolerance gives an effective budget of 11. CPM ranges from 10.5 to 10.9.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 10, tolerance 10%, minimum 1000 impressions, range 10.5–10.9 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-traffic_shortage"></a>

#### `traffic_shortage`

**The replay has 6,000 requests against 10,000 forecast. The CPM is fixed at 10.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 6000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 10–10 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-targeting_shift"></a>

#### `targeting_shift`

**The Moscow share drops from 60% in the forecast to 30% in replay. The CPM is fixed at 10.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 30% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 10–10 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-overlapping_targeting"></a>

#### `overlapping_targeting`

**The new campaign targets Moscow and young users. Its competitor targets young users in any city.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Young and older users each account for 50% of forecast and replay traffic, independently of geography. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk} and age ∈ {young}, budget 100, tolerance 0%, minimum 1000 impressions, range 10–10 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: age ∈ {young}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-adaptive_threshold"></a>

#### `adaptive_threshold`

**Minimize CPM against a competitor at 60 CPM with a 10,000-impression quota.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 60, quota 10000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-seasonal_peak"></a>

#### `seasonal_peak`

**The forecast and replay distribute requests 10% in the first hour and 90% in the second.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 10–10 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 10%/90%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-single_campaign"></a>

#### `single_campaign`

**A single buyer can bid anywhere from 1 to 100 CPM without competition.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-many_competitors"></a>

#### `many_competitors`

**Five Moscow competitors bid at 5, 15, 30, 60 and 90 CPM, each with a 2,000-impression quota.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp_1: geo ∈ {msk}, CPM 5, quota 2000, current_report=1000; ad_comp_2: geo ∈ {msk}, CPM 15, quota 2000, current_report=1000; ad_comp_3: geo ∈ {msk}, CPM 30, quota 2000, current_report=1000; ad_comp_4: geo ∈ {msk}, CPM 60, quota 2000, current_report=1000; ad_comp_5: geo ∈ {msk}, CPM 90, quota 2000, current_report=1000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-broad_targeting"></a>

#### `broad_targeting`

**The new campaign accepts all cities. The competitor accepts only Moscow.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: any tags, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: geo ∈ {msk}, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-narrow_targeting"></a>

#### `narrow_targeting`

**The new campaign targets young users in Saint Petersburg, an expected 20% of traffic. The competitor accepts both cities and age groups.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Young and older users each account for 50% of forecast and replay traffic, independently of geography. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {spb} and age ∈ {young}, budget 100, tolerance 0%, minimum 1000 impressions, range 1–100 CPM and objective to minimize CPM in LP mode 1. Competitors: ad_comp: any tags, CPM 10, quota 5000, current_report=3000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

### Metrics and notation

**Forecast** is the algorithm’s expected impression count. **Simulation** is the delivered count after filters. **Min–max** is the observed range across seeds. **Minimum met** is the fraction of seeds that deliver at least `min_impressions`. **Losses** sum positive shortfalls by competitor relative to `current_report`. A dash indicates a missing recommendation or measurable LP plan.

Compare algorithms under a fixed delivery policy, and compare policies under a fixed algorithm. The optimization objective is CPM. Payment is impressions × campaign CPM / 1000.

[↑ Back to contents](#top)

<a id="delivery"></a>

## Delivery

| Scenario | Algorithm | Delivery policy | CPM | Impression Forecast | Simulation Average | Min–max | Expenditure forecast/fact | Minimum share | Rival losses, fact |
| --- | --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: |
| [control_free](#scenario-control_free) | legacy | budget_only | 1.006 | 1000 | 1026.2 | 933–1115 | 1.006 / 1.032 | 80% | 0.0 |
| [control_free](#scenario-control_free) | legacy | plan_capped | 1.006 | 1000 | 986.6 | 933–1000 | 1.006 / 0.993 | 80% | 0.0 |
| [control_free](#scenario-control_free) | legacy | seasonal_pacing | 1.006 | 1000 | 999.4 | 997–1000 | 1.006 / 1.005 | 80% | 0.0 |
| [control_free](#scenario-control_free) | grid | budget_only | 1.000 | 1000 | 1026.2 | 933–1115 | 1.000 / 1.026 | 80% | 0.0 |
| [control_free](#scenario-control_free) | grid | plan_capped | 1.000 | 1000 | 986.6 | 933–1000 | 1.000 / 0.987 | 80% | 0.0 |
| [control_free](#scenario-control_free) | grid | seasonal_pacing | 1.000 | 1000 | 999.4 | 997–1000 | 1.000 / 0.999 | 80% | 0.0 |
| [control_free](#scenario-control_free) | adaptive | budget_only | 1.000 | 1000 | 1026.2 | 933–1115 | 1.000 / 1.026 | 80% | 0.0 |
| [control_free](#scenario-control_free) | adaptive | plan_capped | 1.000 | 1000 | 986.6 | 933–1000 | 1.000 / 0.987 | 80% | 0.0 |
| [control_free](#scenario-control_free) | adaptive | seasonal_pacing | 1.000 | 1000 | 999.4 | 997–1000 | 1.000 / 0.999 | 80% | 0.0 |
| [control_fixed](#scenario-control_fixed) | legacy | budget_only | 1.006 | 3000 | 2988.4 | 2904–3031 | 3.018 / 3.006 | 100% | 12.2 |
| [control_fixed](#scenario-control_fixed) | legacy | plan_capped | 1.006 | 3000 | 2986.6 | 2933–3000 | 3.018 / 3.005 | 100% | 6.0 |
| [control_fixed](#scenario-control_fixed) | legacy | seasonal_pacing | 1.006 | 3000 | 2998.6 | 2994–3000 | 3.018 / 3.017 | 100% | 18.0 |
| [control_fixed](#scenario-control_fixed) | grid | budget_only | 1.000 | 3000 | 2988.4 | 2904–3031 | 3.000 / 2.988 | 100% | 12.2 |
| [control_fixed](#scenario-control_fixed) | grid | plan_capped | 1.000 | 3000 | 2986.6 | 2933–3000 | 3.000 / 2.987 | 100% | 6.0 |
| [control_fixed](#scenario-control_fixed) | grid | seasonal_pacing | 1.000 | 3000 | 2998.6 | 2994–3000 | 3.000 / 2.999 | 100% | 18.0 |
| [control_fixed](#scenario-control_fixed) | adaptive | budget_only | 1.000 | 3000 | 2988.4 | 2904–3031 | 3.000 / 2.988 | 100% | 12.2 |
| [control_fixed](#scenario-control_fixed) | adaptive | plan_capped | 1.000 | 3000 | 2986.6 | 2933–3000 | 3.000 / 2.987 | 100% | 6.0 |
| [control_fixed](#scenario-control_fixed) | adaptive | seasonal_pacing | 1.000 | 3000 | 2998.6 | 2994–3000 | 3.000 / 2.999 | 100% | 18.0 |
| [control_min_volume](#scenario-control_min_volume) | legacy | budget_only | 1.006 | 1000 | 1026.2 | 933–1115 | 1.006 / 1.032 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | legacy | plan_capped | 1.006 | 1000 | 986.6 | 933–1000 | 1.006 / 0.993 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | legacy | seasonal_pacing | 1.006 | 1000 | 999.4 | 997–1000 | 1.006 / 1.005 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | grid | budget_only | 1.000 | 1000 | 1026.2 | 933–1115 | 1.000 / 1.026 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | grid | plan_capped | 1.000 | 1000 | 986.6 | 933–1000 | 1.000 / 0.987 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | grid | seasonal_pacing | 1.000 | 1000 | 999.4 | 997–1000 | 1.000 / 0.999 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | adaptive | budget_only | 1.000 | 1000 | 1026.2 | 933–1115 | 1.000 / 1.026 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | adaptive | plan_capped | 1.000 | 1000 | 986.6 | 933–1000 | 1.000 / 0.987 | 80% | 0.0 |
| [control_min_volume](#scenario-control_min_volume) | adaptive | seasonal_pacing | 1.000 | 1000 | 999.4 | 997–1000 | 1.000 / 0.999 | 80% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | legacy | budget_only | 10.000 | 0 | 6012.6 | 5933–6115 | 0.000 / 60.126 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | legacy | plan_capped | 10.000 | 0 | 5980.6 | 5933–6000 | 0.000 / 59.806 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | legacy | seasonal_pacing | 10.000 | 0 | 5959.4 | 5925–5995 | 0.000 / 59.594 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | grid | budget_only | 10.000 | 6000 | 6012.6 | 5933–6115 | 60.000 / 60.126 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | grid | plan_capped | 10.000 | 6000 | 5980.6 | 5933–6000 | 60.000 / 59.806 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | grid | seasonal_pacing | 10.000 | 6000 | 5959.4 | 5925–5995 | 60.000 / 59.594 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | adaptive | budget_only | 10.000 | 6000 | 6012.6 | 5933–6115 | 60.000 / 60.126 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | adaptive | plan_capped | 10.000 | 6000 | 5980.6 | 5933–6000 | 60.000 / 59.806 | 100% | 0.0 |
| [equal_bounds](#scenario-equal_bounds) | adaptive | seasonal_pacing | 10.000 | 6000 | 5959.4 | 5925–5995 | 60.000 / 59.594 | 100% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | legacy | budget_only | 1.000 | 0 | 0.0 | 0–0 | 0.000 / 0.000 | 0% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | legacy | plan_capped | 1.000 | 0 | 0.0 | 0–0 | 0.000 / 0.000 | 0% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | legacy | seasonal_pacing | 1.000 | 0 | 0.0 | 0–0 | 0.000 / 0.000 | 0% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | grid | budget_only | 100.000 | 1000 | 980.0 | 922–1000 | 100.000 / 98.000 | 40% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | grid | plan_capped | 100.000 | 1000 | 986.6 | 933–1000 | 100.000 / 98.660 | 80% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | grid | seasonal_pacing | 100.000 | 1000 | 999.4 | 997–1000 | 100.000 / 99.940 | 80% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | adaptive | budget_only | 100.000 | 1000 | 980.0 | 922–1000 | 100.000 / 98.000 | 40% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | adaptive | plan_capped | 100.000 | 1000 | 986.6 | 933–1000 | 100.000 / 98.660 | 80% | 0.0 |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | adaptive | seasonal_pacing | 100.000 | 1000 | 999.4 | 997–1000 | 100.000 / 99.940 | 80% | 0.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | legacy | budget_only | 33.327 | 3000 | 2979.8 | 2904–3000 | 99.982 / 99.309 | 100% | 6.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | legacy | plan_capped | 33.327 | 3000 | 2986.6 | 2933–3000 | 99.982 / 99.535 | 100% | 6.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | legacy | seasonal_pacing | 33.327 | 3000 | 2999.0 | 2996–3000 | 99.982 / 99.948 | 100% | 18.4 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | grid | budget_only | 1.000 | 1000 | 1026.2 | 933–1115 | 1.000 / 1.026 | 80% | 0.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | grid | plan_capped | 1.000 | 1000 | 986.6 | 933–1000 | 1.000 / 0.987 | 80% | 0.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | grid | seasonal_pacing | 1.000 | 1000 | 999.4 | 997–1000 | 1.000 / 0.999 | 80% | 0.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | adaptive | budget_only | 1.000 | 1000 | 1026.2 | 933–1115 | 1.000 / 1.026 | 80% | 0.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | adaptive | plan_capped | 1.000 | 1000 | 986.6 | 933–1000 | 1.000 / 0.987 | 80% | 0.0 |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | adaptive | seasonal_pacing | 1.000 | 1000 | 999.4 | 997–1000 | 1.000 / 0.999 | 80% | 0.0 |
| [impossible_target](#scenario-impossible_target) | legacy | budget_only | 11.111 | 0 | 6012.6 | 5933–6115 | 0.000 / 66.807 | 0% | 3000.0 |
| [impossible_target](#scenario-impossible_target) | legacy | plan_capped | 11.111 | 0 | 5980.6 | 5933–6000 | 0.000 / 66.451 | 0% | 3000.0 |
| [impossible_target](#scenario-impossible_target) | legacy | seasonal_pacing | 11.111 | 0 | 5959.4 | 5925–5995 | 0.000 / 66.216 | 0% | 3000.0 |
| [impossible_target](#scenario-impossible_target) | grid | — | — | — | — | — | — | infeasible | — |
| [impossible_target](#scenario-impossible_target) | adaptive | — | — | — | — | — | — | search_exhausted | — |
| [tolerance_needed](#scenario-tolerance_needed) | legacy | budget_only | 10.900 | 0 | 1009.0 | 1009–1009 | 0.000 / 10.998 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | legacy | plan_capped | 10.900 | 0 | 1009.0 | 1009–1009 | 0.000 / 10.998 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | legacy | seasonal_pacing | 10.900 | 0 | 1009.0 | 1009–1009 | 0.000 / 10.998 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | grid | budget_only | 10.500 | 1047 | 1047.0 | 1047–1047 | 10.993 / 10.993 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | grid | plan_capped | 10.500 | 1047 | 1047.0 | 1047–1047 | 10.993 / 10.993 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | grid | seasonal_pacing | 10.500 | 1047 | 1047.0 | 1047–1047 | 10.993 / 10.993 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | adaptive | budget_only | 10.500 | 1047 | 1047.0 | 1047–1047 | 10.993 / 10.993 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | adaptive | plan_capped | 10.500 | 1047 | 1047.0 | 1047–1047 | 10.993 / 10.993 | 100% | 0.0 |
| [tolerance_needed](#scenario-tolerance_needed) | adaptive | seasonal_pacing | 10.500 | 1047 | 1047.0 | 1047–1047 | 10.993 / 10.993 | 100% | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | legacy | budget_only | 10.000 | 0 | 591.4 | 547–634 | 0.000 / 5.914 | 0% | 12.2 |
| [traffic_shortage](#scenario-traffic_shortage) | legacy | plan_capped | 10.000 | 0 | 591.4 | 547–634 | 0.000 / 5.914 | 0% | 12.2 |
| [traffic_shortage](#scenario-traffic_shortage) | legacy | seasonal_pacing | 10.000 | 0 | 999.4 | 998–1000 | 0.000 / 9.994 | 60% | 391.8 |
| [traffic_shortage](#scenario-traffic_shortage) | grid | budget_only | 10.000 | 1000 | 591.4 | 547–634 | 10.000 / 5.914 | 0% | 12.2 |
| [traffic_shortage](#scenario-traffic_shortage) | grid | plan_capped | 10.000 | 1000 | 591.4 | 547–634 | 10.000 / 5.914 | 0% | 12.2 |
| [traffic_shortage](#scenario-traffic_shortage) | grid | seasonal_pacing | 10.000 | 1000 | 999.4 | 998–1000 | 10.000 / 9.994 | 60% | 391.8 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive | budget_only | 10.000 | 1000 | 591.4 | 547–634 | 10.000 / 5.914 | 0% | 12.2 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive | plan_capped | 10.000 | 1000 | 591.4 | 547–634 | 10.000 / 5.914 | 0% | 12.2 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive | seasonal_pacing | 10.000 | 1000 | 999.4 | 998–1000 | 10.000 / 9.994 | 60% | 391.8 |
| [targeting_shift](#scenario-targeting_shift) | legacy | budget_only | 10.000 | 0 | 492.2 | 460–530 | 0.000 / 4.922 | 0% | 472.4 |
| [targeting_shift](#scenario-targeting_shift) | legacy | plan_capped | 10.000 | 0 | 492.2 | 460–530 | 0.000 / 4.922 | 0% | 472.4 |
| [targeting_shift](#scenario-targeting_shift) | legacy | seasonal_pacing | 10.000 | 0 | 1000.0 | 1000–1000 | 0.000 / 10.000 | 100% | 980.2 |
| [targeting_shift](#scenario-targeting_shift) | grid | budget_only | 10.000 | 1000 | 492.2 | 460–530 | 10.000 / 4.922 | 0% | 472.4 |
| [targeting_shift](#scenario-targeting_shift) | grid | plan_capped | 10.000 | 1000 | 492.2 | 460–530 | 10.000 / 4.922 | 0% | 472.4 |
| [targeting_shift](#scenario-targeting_shift) | grid | seasonal_pacing | 10.000 | 1000 | 1000.0 | 1000–1000 | 10.000 / 10.000 | 100% | 980.2 |
| [targeting_shift](#scenario-targeting_shift) | adaptive | budget_only | 10.000 | 1000 | 492.2 | 460–530 | 10.000 / 4.922 | 0% | 472.4 |
| [targeting_shift](#scenario-targeting_shift) | adaptive | plan_capped | 10.000 | 1000 | 492.2 | 460–530 | 10.000 / 4.922 | 0% | 472.4 |
| [targeting_shift](#scenario-targeting_shift) | adaptive | seasonal_pacing | 10.000 | 1000 | 1000.0 | 1000–1000 | 10.000 / 10.000 | 100% | 980.2 |
| [overlapping_targeting](#scenario-overlapping_targeting) | legacy | budget_only | 10.000 | 0 | 2155.2 | 2053–2263 | 0.000 / 21.552 | 100% | 169.4 |
| [overlapping_targeting](#scenario-overlapping_targeting) | legacy | plan_capped | 10.000 | 0 | 2412.8 | 2308–2529 | 0.000 / 24.128 | 100% | 1000.0 |
| [overlapping_targeting](#scenario-overlapping_targeting) | legacy | seasonal_pacing | 10.000 | 0 | 2710.4 | 2622–2796 | 0.000 / 27.104 | 100% | 1000.0 |
| [overlapping_targeting](#scenario-overlapping_targeting) | grid | budget_only | 10.000 | 3000 | 2155.2 | 2053–2263 | 30.000 / 21.552 | 100% | 169.4 |
| [overlapping_targeting](#scenario-overlapping_targeting) | grid | plan_capped | 10.000 | 3000 | 2412.8 | 2308–2529 | 30.000 / 24.128 | 100% | 1000.0 |
| [overlapping_targeting](#scenario-overlapping_targeting) | grid | seasonal_pacing | 10.000 | 3000 | 2710.4 | 2622–2796 | 30.000 / 27.104 | 100% | 1000.0 |
| [overlapping_targeting](#scenario-overlapping_targeting) | adaptive | budget_only | 10.000 | 3000 | 2155.2 | 2053–2263 | 30.000 / 21.552 | 100% | 169.4 |
| [overlapping_targeting](#scenario-overlapping_targeting) | adaptive | plan_capped | 10.000 | 3000 | 2412.8 | 2308–2529 | 30.000 / 24.128 | 100% | 1000.0 |
| [overlapping_targeting](#scenario-overlapping_targeting) | adaptive | seasonal_pacing | 10.000 | 3000 | 2710.4 | 2622–2796 | 30.000 / 27.104 | 100% | 1000.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | legacy | budget_only | 60.005 | 1666 | 1646.6 | 1585–1666 | 99.968 / 98.804 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | legacy | plan_capped | 60.005 | 1666 | 1652.6 | 1599–1666 | 99.968 / 99.164 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | legacy | seasonal_pacing | 60.005 | 1666 | 1665.6 | 1664–1666 | 99.968 / 99.944 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | grid | budget_only | 60.500 | 1652 | 1635.2 | 1577–1652 | 99.946 / 98.930 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | grid | plan_capped | 60.500 | 1652 | 1638.6 | 1585–1652 | 99.946 / 99.135 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | grid | seasonal_pacing | 60.500 | 1652 | 1651.8 | 1651–1652 | 99.946 / 99.934 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | adaptive | budget_only | 60.500 | 1652 | 1635.2 | 1577–1652 | 99.946 / 98.930 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | adaptive | plan_capped | 60.500 | 1652 | 1638.6 | 1585–1652 | 99.946 / 99.135 | 100% | 0.0 |
| [adaptive_threshold](#scenario-adaptive_threshold) | adaptive | seasonal_pacing | 60.500 | 1652 | 1651.8 | 1651–1652 | 99.946 / 99.934 | 100% | 0.0 |
| [seasonal_peak](#scenario-seasonal_peak) | legacy | budget_only | 10.000 | 0 | 4283.0 | 4181–4344 | 0.000 / 42.830 | 100% | 1270.4 |
| [seasonal_peak](#scenario-seasonal_peak) | legacy | plan_capped | 10.000 | 0 | 4252.6 | 4199–4266 | 0.000 / 42.526 | 100% | 1272.0 |
| [seasonal_peak](#scenario-seasonal_peak) | legacy | seasonal_pacing | 10.000 | 0 | 4265.4 | 4264–4266 | 0.000 / 42.654 | 100% | 1285.2 |
| [seasonal_peak](#scenario-seasonal_peak) | grid | budget_only | 10.000 | 4266 | 4283.0 | 4181–4344 | 42.660 / 42.830 | 100% | 1270.4 |
| [seasonal_peak](#scenario-seasonal_peak) | grid | plan_capped | 10.000 | 4266 | 4252.6 | 4199–4266 | 42.660 / 42.526 | 100% | 1272.0 |
| [seasonal_peak](#scenario-seasonal_peak) | grid | seasonal_pacing | 10.000 | 4266 | 4265.4 | 4264–4266 | 42.660 / 42.654 | 100% | 1285.2 |
| [seasonal_peak](#scenario-seasonal_peak) | adaptive | budget_only | 10.000 | 4266 | 4283.0 | 4181–4344 | 42.660 / 42.830 | 100% | 1270.4 |
| [seasonal_peak](#scenario-seasonal_peak) | adaptive | plan_capped | 10.000 | 4266 | 4252.6 | 4199–4266 | 42.660 / 42.526 | 100% | 1272.0 |
| [seasonal_peak](#scenario-seasonal_peak) | adaptive | seasonal_pacing | 10.000 | 4266 | 4265.4 | 4264–4266 | 42.660 / 42.654 | 100% | 1285.2 |
| [single_campaign](#scenario-single_campaign) | legacy | budget_only | 1.006 | 6000 | 6012.6 | 5933–6115 | 6.036 / 6.049 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | legacy | plan_capped | 1.006 | 6000 | 5980.6 | 5933–6000 | 6.036 / 6.017 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | legacy | seasonal_pacing | 1.006 | 6000 | 5959.4 | 5925–5995 | 6.036 / 5.995 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | grid | budget_only | 1.000 | 6000 | 6012.6 | 5933–6115 | 6.000 / 6.013 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | grid | plan_capped | 1.000 | 6000 | 5980.6 | 5933–6000 | 6.000 / 5.981 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | grid | seasonal_pacing | 1.000 | 6000 | 5959.4 | 5925–5995 | 6.000 / 5.959 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | adaptive | budget_only | 1.000 | 6000 | 6012.6 | 5933–6115 | 6.000 / 6.013 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | adaptive | plan_capped | 1.000 | 6000 | 5980.6 | 5933–6000 | 6.000 / 5.981 | 100% | 0.0 |
| [single_campaign](#scenario-single_campaign) | adaptive | seasonal_pacing | 1.000 | 6000 | 5959.4 | 5925–5995 | 6.000 / 5.959 | 100% | 0.0 |
| [many_competitors](#scenario-many_competitors) | legacy | budget_only | 30.004 | 2000 | 2034.6 | 1933–2115 | 60.008 / 61.046 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | legacy | plan_capped | 30.004 | 2000 | 1986.6 | 1933–2000 | 60.008 / 59.606 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | legacy | seasonal_pacing | 30.004 | 2000 | 2000.0 | 2000–2000 | 60.008 / 60.008 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | grid | budget_only | 30.500 | 2000 | 2034.6 | 1933–2115 | 61.000 / 62.055 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | grid | plan_capped | 30.500 | 2000 | 1986.6 | 1933–2000 | 61.000 / 60.591 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | grid | seasonal_pacing | 30.500 | 2000 | 2000.0 | 2000–2000 | 61.000 / 61.000 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | adaptive | budget_only | 30.500 | 2000 | 2034.6 | 1933–2115 | 61.000 / 62.055 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | adaptive | plan_capped | 30.500 | 2000 | 1986.6 | 1933–2000 | 61.000 / 60.591 | 100% | 3000.0 |
| [many_competitors](#scenario-many_competitors) | adaptive | seasonal_pacing | 30.500 | 2000 | 2000.0 | 2000–2000 | 61.000 / 61.000 | 100% | 3000.0 |
| [broad_targeting](#scenario-broad_targeting) | legacy | budget_only | 1.006 | 5000 | 6226.2 | 6155–6325 | 5.030 / 6.264 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | legacy | plan_capped | 1.006 | 5000 | 5000.0 | 5000–5000 | 5.030 / 5.030 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | legacy | seasonal_pacing | 1.006 | 5000 | 4999.6 | 4999–5000 | 5.030 / 5.030 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | grid | budget_only | 1.000 | 5000 | 6226.2 | 6155–6325 | 5.000 / 6.226 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | grid | plan_capped | 1.000 | 5000 | 5000.0 | 5000–5000 | 5.000 / 5.000 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | grid | seasonal_pacing | 1.000 | 5000 | 4999.6 | 4999–5000 | 5.000 / 5.000 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | adaptive | budget_only | 1.000 | 5000 | 6226.2 | 6155–6325 | 5.000 / 6.226 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | adaptive | plan_capped | 1.000 | 5000 | 5000.0 | 5000–5000 | 5.000 / 5.000 | 100% | 0.0 |
| [broad_targeting](#scenario-broad_targeting) | adaptive | seasonal_pacing | 1.000 | 5000 | 4999.6 | 4999–5000 | 5.000 / 5.000 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | legacy | budget_only | 1.006 | 2000 | 1595.2 | 1548–1647 | 2.012 / 1.605 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | legacy | plan_capped | 1.006 | 2000 | 1595.2 | 1548–1647 | 2.012 / 1.605 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | legacy | seasonal_pacing | 1.006 | 2000 | 1744.8 | 1712–1780 | 2.012 / 1.755 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | grid | budget_only | 1.000 | 2000 | 1595.2 | 1548–1647 | 2.000 / 1.595 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | grid | plan_capped | 1.000 | 2000 | 1595.2 | 1548–1647 | 2.000 / 1.595 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | grid | seasonal_pacing | 1.000 | 2000 | 1744.8 | 1712–1780 | 2.000 / 1.745 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | adaptive | budget_only | 1.000 | 2000 | 1595.2 | 1548–1647 | 2.000 / 1.595 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | adaptive | plan_capped | 1.000 | 2000 | 1595.2 | 1548–1647 | 2.000 / 1.595 | 100% | 0.0 |
| [narrow_targeting](#scenario-narrow_targeting) | adaptive | seasonal_pacing | 1.000 | 2000 | 1744.8 | 1712–1780 | 2.000 / 1.745 | 100% | 0.0 |

[↑ Back to contents](#top)

<a id="search"></a>

## Adaptive and exhaustive search

The comparison uses the same grid in each scenario. Evaluation counts are calls to the candidate price evaluator. The reported time is one measurement of the complete forecast, including its hourly LPs.

| Scenario | Status adaptive | Optimum | Measurements grid/adaptive | Time, ms grid/adaptive | Deviation CPM | Missed grid |
| --- | --- | --- | ---: | ---: | ---: | --- |
| [control_free](#scenario-control_free) | feasible | grid | 1 / 1 | 1.15 / 0.38 | 0.0 | none |
| [control_fixed](#scenario-control_fixed) | feasible | grid | 1 / 1 | 0.44 / 0.67 | 0.0 | none |
| [control_min_volume](#scenario-control_min_volume) | feasible | grid | 1 / 1 | 0.45 / 0.33 | 0.0 | none |
| [equal_bounds](#scenario-equal_bounds) | feasible | grid | 1 / 1 | 0.60 / 0.29 | 0.0 | none |
| [maximize_competitor_60](#scenario-maximize_competitor_60) | feasible | grid | 1 / 1 | 0.36 / 0.50 | 0.0 | none |
| [cannibalization_disconnected](#scenario-cannibalization_disconnected) | feasible | grid | 1 / 1 | 0.55 / 0.42 | 0.0 | none |
| [impossible_target](#scenario-impossible_target) | search_exhausted | unresolved | 99 / 32 | 48.31 / 15.99 | — | none |
| [tolerance_needed](#scenario-tolerance_needed) | feasible | grid | 1 / 1 | 0.63 / 0.51 | 0.0 | none |
| [traffic_shortage](#scenario-traffic_shortage) | feasible | grid | 1 / 1 | 1.23 / 0.51 | 0.0 | none |
| [targeting_shift](#scenario-targeting_shift) | feasible | grid | 1 / 1 | 0.86 / 0.83 | 0.0 | none |
| [overlapping_targeting](#scenario-overlapping_targeting) | feasible | grid | 1 / 1 | 0.93 / 0.49 | 0.0 | none |
| [adaptive_threshold](#scenario-adaptive_threshold) | feasible | unresolved | 120 / 32 | 173.91 / 28.43 | 0.0 | none |
| [seasonal_peak](#scenario-seasonal_peak) | feasible | grid | 1 / 1 | 0.74 / 0.47 | 0.0 | none |
| [single_campaign](#scenario-single_campaign) | feasible | grid | 1 / 1 | 0.26 / 0.33 | 0.0 | none |
| [many_competitors](#scenario-many_competitors) | feasible | unresolved | 60 / 32 | 64.28 / 68.92 | 0.0 | none |
| [broad_targeting](#scenario-broad_targeting) | feasible | grid | 1 / 1 | 0.86 / 1.25 | 0.0 | none |
| [narrow_targeting](#scenario-narrow_targeting) | feasible | grid | 1 / 1 | 0.57 / 0.54 | 0.0 | none |

Full parameters, results of each seed, errors and losses of competitors: [JSON](delivery_comparison.json)

[↑ Back to contents](#top)

<a id="findings"></a>

## What the comparison shows

The corrected search checks feasibility in the forecast model. Actual requests can still fall short when the impression minimum is close to the forecast supply. A delivery margin and delivery controls address this risk.

When targeting overlaps, aggregate auction weights `report / P(ad)` do not reserve particular LP segments. A competitor may win traffic intended for a more narrowly targeted campaign. A global campaign cap still allows a different traffic mix. Preserving the mix requires segment-level allocation or delivery control.

The concentrated_users case is excluded. Its forecast had a one-impression daily cap but lacked the 50-user population and activity history, with user_activity_ratio empty. Replay was capped at 50 impressions while the LP treated requests as available. A fair comparison would estimate the frequency-limited audience from separate history aligned with the SDK’s rolling daily cap.

Seasonal pacing can move delivery closer to the plan and can raise competitor losses under scarce inventory. The report shows both. In equal_bounds with no competitors, the cumulative seasonal cap slightly reduces delivery by limiting early impressions against the later plan.

[↑ Back to contents](#top)

<a id="limits"></a>

## Limitations

The simulation replays an internal LP plan. There are no historical logs, external auctions or strategic competitor reactions. Geography and age are independent. Stress cases vary traffic or the target audience share. The seasonal_peak case supplies 10% of requests in the first hour and 90% in the second. Other cases use an even profile. Winner weights come from the aggregate plan and there are no per-user frequency caps in the replayed cases.

The fraction of the minimum is an observation on the listed seeds, not an estimate with guaranteed accuracy.
No run should exceed the effective budget; this checks the script.

[↑ Back to contents](#top)

<a id="materials"></a>

## Additional materials

Full parameters and results: [JSON delivery ](delivery_comparison.json).

![Forecast and simulated delivery](delivery_comparison.png)

### Impressions and revenue by CPM

The sweep evaluates 1 CPM, 5–100 CPM in 5 CPM increments and additional ticks. The new campaign’s budget is 100 and competitor prices and quotas are fixed. Every price recomputes the LP and replays plan_capped on the same seeds. Solid lines show mean replay, dashed lines show LP forecasts and shaded bands show observed ranges.

The colors of the scripts are the same on all three charts:

Blue: [control_free](#scenario-control_free) — ad_new and competitor to Moscow; competitor to CPM 10, quota 5000.]
Orange: [many_competitors](#scenario-many_competitors) — ad_new and five competitors to Moscow, CPM 5/15/30/60/90, quotas for 2000.]
- Green: [narrow_targeting](#scenario-narrow_targeting) — ad_new to St. Petersburg and young; competitor to CPM 10 for any tags, quota 5000.

Lines connect measured prices. Each seed below min_impressions contributes zero to all three chart metrics. The LP line is zero if price or forecast delivery fails its constraints. The simulator enforces the budget cap. Raw competitor payments and other counters are retained in JSON beside chart_metrics. Each campaign pays impressions × its CPM / 1000. Total revenue sums all campaign payments, with publisher costs excluded.

![Impressions by CPM](price_impressions.png)

![New campaign revenue by CPM](price_campaign_revenue.png)

![Total revenue by CPM](price_total_revenue.png)

Points, LP-plans and counters of each seed: [JSON price curves ](price_curves.json).

[↑ Back to contents](#top)
