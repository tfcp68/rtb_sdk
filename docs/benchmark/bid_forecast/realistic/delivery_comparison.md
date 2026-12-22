<a id="top"></a>

# Close CPMs and buyer capacity

## Experimental setup

The new campaign can bid 200–1000 CPM in 5 CPM increments. Regular competitors bid 260–950 CPM and some high bidders bid 1250–1600 CPM. Competitor bids can exceed our cap. No competitor bids exactly 1000 CPM in these scenarios.

The setup uses synthetic prices and quotas. A high bidder needs enough capacity to fill the audience. The new campaign has a budget of 2400, 5000 or 6000. Competitor spending is capped at quota × CPM / 1000. The forecast computes current_report without the new campaign and uses it to measure losses and preserve commitments in LP mode 2.

Each row combines a scenario, a search algorithm and a delivery policy. The scenario defines the traffic and audience forecast, seasonality, competitor prices and quotas and the new campaign’s budget and goal. The search chooses CPM using the forecast LP. SDK filters and balancer.auction then replay the same seeded requests for each policy. Budget-only and plan-capped replays reuse counters when allocations and effective quotas match and recalculate payments at each CPM. Seasonal pacing additionally requires matching CPMs. The forecast uses the inputs available before replay.

Date: 2026-12-10T11:15:21.369692+00:00. Number of runs per combination: **100**. Seeds: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99.

The minimum is met when a replay delivers at least min_impressions. The results show successful runs, total runs and 95% Wilson intervals. With 100 successes in 100 runs, the interval is approximately 96.3%–100% under the generator. Because the LP plan can exceed the minimum, mean delivery and its observed range are also reported.

**Contents**

- [Findings](#findings)
- [Conclusions](#conclusions)
- [Algorithms, delivery constraints and scenarios](#guide)
- [Scenario details](#scenarios)
- [Delivery and total revenue](#delivery)
- [Search cost and completeness](#search)
- [Charts and full results](#materials)

<a id="findings"></a>

## Top results

The summary uses exhaustive grid search and plan_capped replay. The complete results include every algorithm and policy. A high-priced buyer with enough quota can make the new campaign infeasible.

| Scenario | Grid Status | CPM | Forecast/delivery | Minimum: Share (successes/runs); 95% CI | Total revenue |
| --- | --- | ---: | --- | ---: | ---: |
| [peers_cluster](#scenario-peers_cluster) | feasible | 465.00 | 1798 / 1792.2 | 100% (100/100); 96.3%–100.0% | 3135.17 |
| [no_large_player](#scenario-no_large_player) | feasible | 200.00 | 1800 / 1794.0 | 100% (100/100); 96.3%–100.0% | 1948.86 |
| [external_whale_limited](#scenario-external_whale_limited) | feasible | 455.00 | 1800 / 1792.4 | 100% (100/100); 96.3%–100.0% | 5150.26 |
| [external_whale_blocking](#scenario-external_whale_blocking) | infeasible | — | — | — | — |
| [several_external_large](#scenario-several_external_large) | infeasible | — | — | — | — |
| [we_are_large](#scenario-we_are_large) | feasible | 1000.00 | 6000 / 5978.2 | 100% (100/100); 96.3%–100.0% | 5978.23 |
| [several_large_including_us](#scenario-several_large_including_us) | feasible | 1000.00 | 5000 / 4984.9 | 100% (100/100); 96.3%–100.0% | 5928.56 |
| [single_buyer](#scenario-single_buyer) | feasible | 200.00 | 6000 / 5978.2 | 100% (100/100); 96.3%–100.0% | 1195.65 |
| [mixed_targeting](#scenario-mixed_targeting) | feasible | 200.00 | 3000 / 1765.2 | 100% (100/100); 96.3%–100.0% | 3552.54 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | feasible | 465.00 | 1798 / 1437.3 | 100% (100/100); 96.3%–100.0% | 2518.54 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | feasible | 465.00 | 1798 / 1792.2 | 100% (100/100); 96.3%–100.0% | 3135.17 |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | infeasible | — | — | — | — |

### Comparison with the saved original study

Both studies use grid search and plan_capped replay. They differ in prices, budgets, competitor counts and quotas. The comparison reports actual delivery relative to the forecast and the fraction of runs meeting the minimum.
The initial study contains 5 seeds and this study uses 100, so the estimates have different sampling uncertainty.

| Study/Scenario | CPM/Range | Fact/Prognosis | Completed minimum |
| --- | --- | ---: | ---: |
| Reference: control_free | 1 / 1–100 | 98.7% | 80% |
| Reference: many_competitors | 30.5 / 1–100 | 99.3% | 100% |
| Close prices: peers_cluster | 465 / 200–1000 | 99.7% | 100% |
| Close prices: no_large_player | 200 / 200–1000 | 99.7% | 100% |
| Close prices: we_are_large | 1000 / 200–1000 | 99.6% | 100% |

[The original ](../delivery_comparison.md) report is retained unchanged.



Raising CPM improves priority and reduces the number of impressions the budget can buy. This trade-off can still make feasibility nonmonotone at close prices. A high bidder with a small quota can leave traffic available. Multiple high bidders can fill all available traffic across the entire 200–1000 CPM range. Whether the new campaign bids high also depends on the objective to minimize or maximize CPM.

Min–max is the observed range. The simulation has no personal frequency cap and models neither external auctions nor competitor responses. Total revenue sums all campaign payments, with no deduction for publisher costs.

[↑ Back to contents](#top)

<a id="conclusions"></a>

## Conclusions: which algorithm to choose

In the completed scenarios, the adaptive matched the grid at the selected price in **9 of 9** cases where the grid has found a solution.
This is the result of this set, not a guarantee of matching at other inputs.
As a search criterion, the admissibility, extremeness of CPM and the number of LP measurements are compared;
Delivery is compared separately under the same restrictions.

| Conditions | Observation in the run | Practical choice |
| --- | --- | --- |
| Solution at the boundary of the range: [no_large_player](#scenario-no_large_player), [we_are_large](#scenario-we_are_large), [several_large_including_us](#scenario-several_large_including_us), [single_buyer](#scenario-single_buyer), [mixed_targeting](#scenario-mixed_targeting) | Grid and adaptive check one price and certify the same optimum. | Use grid for the same evaluation cost. |
| Price threshold among comparable buyers | Measurements grid/adaptive: [peers_cluster](#scenario-peers_cluster): 54 / 32; [external_whale_limited](#scenario-external_whale_limited): 52 / 32; [peers_traffic_shortage](#scenario-peers_traffic_shortage): 54 / 32; [peers_seasonal_peak](#scenario-peers_seasonal_peak): 54 / 32. Adaptive left optimality unresolved in 4 of these cases. | adaptive, if saving LP calls is important and an incomplete warranty is permissible; grid, if you need a proven grid extreme. |
| Traffic is occupied by more expensive buyers or fixed obligations | [external_whale_blocking](#scenario-external_whale_blocking): grid 161, adaptive 32; [several_external_large](#scenario-several_external_large): grid 161, adaptive 32; [peers_fixed_volumes](#scenario-peers_fixed_volumes): grid 161, adaptive 32. grid proves no allowable price; adaptive reports search_exhausted. legacy returns price without meeting target 3 cases. | grid for final failure; adaptive is suitable as a limited stage followed by a full search. legacy is not suitable here as a source of confirmed recommendation. |

** Binary Legacy is not the preferred common algorithm.**
It can choose a price slightly below the grid because it works with 0.01 CPM accuracy.
A grid/adaptive with a 5 CPM allowed, for example, can be priced immediately higher.
This difference in itself does not mean the best.
Search: valid price domains vary. If out-of-the-box prices are allowed by the product,
You need a separate run of the grid with a smaller pitch.
It doesn't have a reliable waiver contract.

### Delivery Limitations: Separate Results

Below is used only grid.Cages: average impressions / fraction of seeds with a performed minimum.
More impressions are not always more profitable: budget_only can spend more money and exceed
Pacing can redistribute traffic to the detriment of competitors.

| Scenario | budget_only | plan_capped | seasonal_pacing | Rival Losses: plan/pacing | Income for all: plan/pacing |
| --- | --- | --- | --- | --- | --- |
| [peers_cluster](#scenario-peers_cluster) | 1825.6 / 100% | 1792.2 / 100% | 1797.6 / 100% | 1813.0 / 1818.3 | 3135.17 / 3134.69 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | 1437.3 / 100% | 1437.3 / 100% | 1796.5 / 100% | 2634.0 / 2993.1 | 2518.54 / 2488.17 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | 1825.6 / 100% | 1792.2 / 100% | 1797.6 / 100% | 1813.0 / 1818.3 | 3135.17 / 3134.69 |
| [mixed_targeting](#scenario-mixed_targeting) | 1765.2 / 100% | 1765.2 / 100% | 2545.8 / 100% | 34.4 / 489.0 | 3552.54 / 3490.45 |

In **9 of 9** valid grid scenarios all three constraints provided a minimum on each seed.
Therefore, on this set, the advantage of pacing to meet the minimum goal is not found.
Its effect is to get closer to a larger LP plan, which can be worth the revenue and impressions of competitors.

- [peers_traffic_shortage](#scenario-peers_traffic_shortage): pacing has changed the average delivery with 1437.3 before 1796.5, the loss of competitors, with 2634.0 before 2993.1, total income 2518.54 before 2488.17.
- [mixed_targeting](#scenario-mixed_targeting): pacing has changed the average delivery with 1765.2 before 2545.8, the loss of competitors, with 34.4 before 489.0, total income 3552.54 before 3490.45.

On verified threads, plan_capped performs the minimum in these scenarios.
If you want delivery closer to the full LP-plan, seasonal_pacing gives more impressions of our
campaign, but in the above cases is inferior in total income.
Undoubtedly, the best for the purpose of income site results do not allow.


The change in delivery in this table relates to the restrictions and the pacing controller.
If the grid and the adaptive choose the same price, the plan
and delivery policy, they reuse identical counters.

** Selection for further verification: ** grid - standard of correctness and finality
Confirmation of unattainability on the grid; adaptive – acceleration in internal scenarios
Preserving the status of unsolved, limiting acceleration solutions
None of the three algorithms here directly maximise the total.
Revenue: Minimize/maximize refers to the price of a new campaign.
Conclusions are limited to the listed synthetic inputs and 100 seeds.
The forecast time is performed once per scenario, so for comparison of labor intensity
The number of LP measurements is used here.

[↑ Back to contents](#top)

<a id="guide"></a>

## Algorithms, delivery constraints and scenarios

### How the algorithms choose a price

Seasonal linear programming (LP) divides traffic into hourly slots and targeting segments. The allocation maximizes revenue for the given prices, traffic and quotas. At each candidate CPM the new campaign has an impression cap of `floor(effective budget × 1000 / CPM)`. The effective budget includes allowed overspend. The LP estimates impressions, spend and competitor losses relative to `current_report`.

| Algorithm | Procedure and guarantees |
| --- | --- |
| `legacy` | Bisects from `min_bid` to an upper bound limited by `max_bid` and the CPM affordable at the minimum impression goal. Stops at 0.01 CPM. It assumes feasibility changes monotonically, checks impressions and spending, and checks competitor losses in mode 4. It does not evaluate endpoints separately and can return a starting endpoint with an empty report. It checks spending with the budget tolerance but calculates the impression cap without it. |
| `grid` | Checks prices from `min_bid` at 5 CPM intervals, including `max_bid`. It checks the minimum, effective budget, fixed volumes, `min_vol` and allowable losses. Evaluating in objective order makes the first feasible price optimal on the grid. A proof of infeasibility requires covering the grid, subject to the 10,000-evaluation cap. |
| `adaptive` | Uses the same 5 CPM grid and constraints. Samples bounds, seven interior points and ticks near competitors’ prices, then bisects remaining intervals, prioritizing feasibility transitions. It skips intervals that cannot improve the best price. The 32-evaluation cap can leave better prices untested (`optimality=unresolved`) or return `search_exhausted` when no feasible price was found. |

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

- [`peers_cluster`](#scenario-peers_cluster)
- [`no_large_player`](#scenario-no_large_player)
- [`external_whale_limited`](#scenario-external_whale_limited)
- [`external_whale_blocking`](#scenario-external_whale_blocking)
- [`several_external_large`](#scenario-several_external_large)
- [`we_are_large`](#scenario-we_are_large)
- [`several_large_including_us`](#scenario-several_large_including_us)
- [`single_buyer`](#scenario-single_buyer)
- [`mixed_targeting`](#scenario-mixed_targeting)
- [`peers_traffic_shortage`](#scenario-peers_traffic_shortage)
- [`peers_seasonal_peak`](#scenario-peers_seasonal_peak)
- [`peers_fixed_volumes`](#scenario-peers_fixed_volumes)

<a id="scenario-peers_cluster"></a>

#### `peers_cluster`

**Close prices: five competitors with CPM 420–590, quotas for 1400. Total demand for 7000 exceeds expected 6000 requests for Moscow; price threshold is checked among comparable buyers.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: peer_1: geo ∈ {msk}, CPM 420, quota 1400, current_report=398; peer_2: geo ∈ {msk}, CPM 460, quota 1400, current_report=1400; peer_3: geo ∈ {msk}, CPM 510, quota 1400, current_report=1400; peer_4: geo ∈ {msk}, CPM 550, quota 1400, current_report=1400; peer_5: geo ∈ {msk}, CPM 590, quota 1400, current_report=1400. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-no_large_player"></a>

#### `no_large_player`

**No big buyer: three competitors with 300, 380 and 460 CPM and 1400. quotas, their combined 4200 quota leaves the new campaign's available traffic even at a lower price.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: peer_1: geo ∈ {msk}, CPM 300, quota 1400, current_report=1400; peer_2: geo ∈ {msk}, CPM 380, quota 1400, current_report=1400; peer_3: geo ∈ {msk}, CPM 460, quota 1400, current_report=1400. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-external_whale_limited"></a>

#### `external_whale_limited`

**One expensive competitor above our ceiling: CPM 1400, quota 2400. It can not be beaten by the price, but after its quota there is traffic; other competitors have CPM 450 and 550, quotas on 1800.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: large: geo ∈ {msk}, CPM 1400, quota 2400, current_report=2400; peer_1: geo ∈ {msk}, CPM 450, quota 1800, current_report=1800; peer_2: geo ∈ {msk}, CPM 550, quota 1800, current_report=1800. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-external_whale_blocking"></a>

#### `external_whale_blocking`

**One expensive competitor absorbs the entire target audience: CPM 1400, quota 6500 expectedly 6000 The honest refusal of the recommendation in the range is checked. 200–1000.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: large: geo ∈ {msk}, CPM 1400, quota 6500, current_report=6000; peer_1: geo ∈ {msk}, CPM 450, quota 1400, current_report=0. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-several_external_large"></a>

#### `several_external_large`

**Two expensive competitors above our ceiling: CPM 1250 and 1600, quotas for 3000. Jointly close the expected 6000 requests of Moscow; neither of them has a CPM equal to our maximum.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: large_1: geo ∈ {msk}, CPM 1250, quota 3000, current_report=3000; large_2: geo ∈ {msk}, CPM 1600, quota 3000, current_report=3000; peer: geo ∈ {msk}, CPM 500, quota 1400, current_report=0. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-we_are_large"></a>

#### `we_are_large`

**The big buyer is our campaign: 6000, budget minimum 3000, maximizing CPM to 1000; competitors with 260, 320, 380 CPM and 1800. quotas have enough money for 6000 impressions at the top price.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 6000, tolerance 0%, minimum 3000 impressions, range 200–1000 CPM and objective to maximize CPM in LP mode 1. Competitors: peer_1: geo ∈ {msk}, CPM 260, quota 1800, current_report=1800; peer_2: geo ∈ {msk}, CPM 320, quota 1800, current_report=1800; peer_3: geo ∈ {msk}, CPM 380, quota 1800, current_report=1800. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-several_large_including_us"></a>

#### `several_large_including_us`

**Several large buyers, including us: our 5000, budget minimum 2000, maximizing CPM; competitors with CPM 850 and 950 and quotas on 1800, another with CPM 350 and 1800. quota** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 5000, tolerance 0%, minimum 2000 impressions, range 200–1000 CPM and objective to maximize CPM in LP mode 1. Competitors: large_1: geo ∈ {msk}, CPM 850, quota 1800, current_report=1800; large_2: geo ∈ {msk}, CPM 950, quota 1800, current_report=1800; peer: geo ∈ {msk}, CPM 350, quota 1800, current_report=1800. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-single_buyer"></a>

#### `single_buyer`

**Sole Buyer: No Competitors Check 200 Lower Price with 2400 Budget and 1000. Minimum** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-mixed_targeting"></a>

#### `mixed_targeting`

**Intersection of different audiences at close prices: our campaign for Moscow and young; competitors for Moscow, St. Petersburg, young in all cities and for the whole stream. Geography and age are independent.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Young and older users each account for 50% of forecast and replay traffic, independently of geography. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk} and age ∈ {young}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: msk: geo ∈ {msk}, CPM 380, quota 1800, current_report=1800; spb: geo ∈ {spb}, CPM 420, quota 1400, current_report=1400; young: age ∈ {young}, CPM 480, quota 1800, current_report=1800; broad: any tags, CPM 540, quota 2000, current_report=2000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-peers_traffic_shortage"></a>

#### `peers_traffic_shortage`

**Reduction of actual traffic on 20% at close prices: 10 000 queries forecast, 8000 stream; five competitors with 420–590 CPM and 1400. quotas Check delivery sensitivity to moderate forecast error.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 8000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: peer_1: geo ∈ {msk}, CPM 420, quota 1400, current_report=398; peer_2: geo ∈ {msk}, CPM 460, quota 1400, current_report=1400; peer_3: geo ∈ {msk}, CPM 510, quota 1400, current_report=1400; peer_4: geo ∈ {msk}, CPM 550, quota 1400, current_report=1400; peer_5: geo ∈ {msk}, CPM 590, quota 1400, current_report=1400. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-peers_seasonal_peak"></a>

#### `peers_seasonal_peak`

**Seasonal peak at close prices: forecast and flow are distributed by 10%/90% over two hours; five competitors with CPM 420–590, quotas over 1400. Check pacing under uneven demand.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: peer_1: geo ∈ {msk}, CPM 420, quota 1400, current_report=398; peer_2: geo ∈ {msk}, CPM 460, quota 1400, current_report=1400; peer_3: geo ∈ {msk}, CPM 510, quota 1400, current_report=1400; peer_4: geo ∈ {msk}, CPM 550, quota 1400, current_report=1400; peer_5: geo ∈ {msk}, CPM 590, quota 1400, current_report=1400. Hourly forecast and replay split: 10%/90%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-peers_fixed_volumes"></a>

#### `peers_fixed_volumes`

**Keeping the agreed volumes of competitors at close prices: the LP 2 mode captures the competitors’ plan, calculated without our campaign. With Moscow fully filled, there is no free space for a new campaign.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 2400, tolerance 0%, minimum 1000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 2. Competitors: peer_1: geo ∈ {msk}, CPM 420, quota 1400, current_report=398; peer_2: geo ∈ {msk}, CPM 460, quota 1400, current_report=1400; peer_3: geo ∈ {msk}, CPM 510, quota 1400, current_report=1400; peer_4: geo ∈ {msk}, CPM 550, quota 1400, current_report=1400; peer_5: geo ∈ {msk}, CPM 590, quota 1400, current_report=1400. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

### Metrics and notation

**Forecast** is the algorithm’s expected impression count. **Simulation** is the delivered count after filters. **Min–max** is the observed range across seeds. **Minimum met** is the fraction of seeds that deliver at least `min_impressions`. **Losses** sum positive shortfalls by competitor relative to `current_report`. A dash indicates a missing recommendation or measurable LP plan.

Compare algorithms under a fixed delivery policy, and compare policies under a fixed algorithm. The optimization objective is CPM. Payment is impressions × campaign CPM / 1000.

[↑ Back to contents](#top)

<a id="delivery"></a>

## Delivery and Total Income

| Scenario | Algorithm | Delivery policy | CPM | Forecast | Actual mean | Min–max | Minimum completed: share (successes/runs); 95% CI | New campaign spend | Total revenue | Competitor losses |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| [peers_cluster](#scenario-peers_cluster) | legacy | budget_only | 460.00 | 1798 | 1825.6 | 1747–1923 | 100% (100/100); 96.3%–100.0% | 839.79 | 3135.26 | 1824.5 |
| [peers_cluster](#scenario-peers_cluster) | legacy | plan_capped | 460.00 | 1798 | 1792.2 | 1747–1798 | 100% (100/100); 96.3%–100.0% | 824.44 | 3126.22 | 1813.0 |
| [peers_cluster](#scenario-peers_cluster) | legacy | seasonal_pacing | 460.00 | 1798 | 1797.5 | 1790–1798 | 100% (100/100); 96.3%–100.0% | 826.88 | 3125.71 | 1818.3 |
| [peers_cluster](#scenario-peers_cluster) | grid | budget_only | 465.00 | 1798 | 1825.6 | 1747–1923 | 100% (100/100); 96.3%–100.0% | 848.91 | 3144.38 | 1824.5 |
| [peers_cluster](#scenario-peers_cluster) | grid | plan_capped | 465.00 | 1798 | 1792.2 | 1747–1798 | 100% (100/100); 96.3%–100.0% | 833.39 | 3135.17 | 1813.0 |
| [peers_cluster](#scenario-peers_cluster) | grid | seasonal_pacing | 465.00 | 1798 | 1797.6 | 1790–1798 | 100% (100/100); 96.3%–100.0% | 835.87 | 3134.69 | 1818.3 |
| [peers_cluster](#scenario-peers_cluster) | adaptive | budget_only | 465.00 | 1798 | 1825.6 | 1747–1923 | 100% (100/100); 96.3%–100.0% | 848.91 | 3144.38 | 1824.5 |
| [peers_cluster](#scenario-peers_cluster) | adaptive | plan_capped | 465.00 | 1798 | 1792.2 | 1747–1798 | 100% (100/100); 96.3%–100.0% | 833.39 | 3135.17 | 1813.0 |
| [peers_cluster](#scenario-peers_cluster) | adaptive | seasonal_pacing | 465.00 | 1798 | 1797.6 | 1790–1798 | 100% (100/100); 96.3%–100.0% | 835.87 | 3134.69 | 1818.3 |
| [no_large_player](#scenario-no_large_player) | legacy | budget_only | 200.01 | 1800 | 1826.4 | 1748–1921 | 100% (100/100); 96.3%–100.0% | 365.29 | 1951.00 | 27.3 |
| [no_large_player](#scenario-no_large_player) | legacy | plan_capped | 200.01 | 1800 | 1794.0 | 1748–1800 | 100% (100/100); 96.3%–100.0% | 358.81 | 1948.87 | 15.8 |
| [no_large_player](#scenario-no_large_player) | legacy | seasonal_pacing | 200.01 | 1800 | 1799.6 | 1791–1800 | 100% (100/100); 96.3%–100.0% | 359.92 | 1947.77 | 21.3 |
| [no_large_player](#scenario-no_large_player) | grid | budget_only | 200.00 | 1800 | 1826.4 | 1748–1921 | 100% (100/100); 96.3%–100.0% | 365.28 | 1950.99 | 27.3 |
| [no_large_player](#scenario-no_large_player) | grid | plan_capped | 200.00 | 1800 | 1794.0 | 1748–1800 | 100% (100/100); 96.3%–100.0% | 358.80 | 1948.86 | 15.8 |
| [no_large_player](#scenario-no_large_player) | grid | seasonal_pacing | 200.00 | 1800 | 1799.6 | 1791–1800 | 100% (100/100); 96.3%–100.0% | 359.91 | 1947.76 | 21.3 |
| [no_large_player](#scenario-no_large_player) | adaptive | budget_only | 200.00 | 1800 | 1826.4 | 1748–1921 | 100% (100/100); 96.3%–100.0% | 365.28 | 1950.99 | 27.3 |
| [no_large_player](#scenario-no_large_player) | adaptive | plan_capped | 200.00 | 1800 | 1794.0 | 1748–1800 | 100% (100/100); 96.3%–100.0% | 358.80 | 1948.86 | 15.8 |
| [no_large_player](#scenario-no_large_player) | adaptive | seasonal_pacing | 200.00 | 1800 | 1799.6 | 1791–1800 | 100% (100/100); 96.3%–100.0% | 359.91 | 1947.76 | 21.3 |
| [external_whale_limited](#scenario-external_whale_limited) | legacy | budget_only | 450.01 | 1800 | 1822.3 | 1733–1921 | 100% (100/100); 96.3%–100.0% | 820.06 | 5145.53 | 1823.2 |
| [external_whale_limited](#scenario-external_whale_limited) | legacy | plan_capped | 450.01 | 1800 | 1792.4 | 1733–1800 | 100% (100/100); 96.3%–100.0% | 806.61 | 5141.31 | 1814.2 |
| [external_whale_limited](#scenario-external_whale_limited) | legacy | seasonal_pacing | 450.01 | 1800 | 1799.3 | 1792–1800 | 100% (100/100); 96.3%–100.0% | 809.71 | 5138.95 | 1821.1 |
| [external_whale_limited](#scenario-external_whale_limited) | grid | budget_only | 455.00 | 1800 | 1822.3 | 1733–1921 | 100% (100/100); 96.3%–100.0% | 829.16 | 5154.63 | 1823.2 |
| [external_whale_limited](#scenario-external_whale_limited) | grid | plan_capped | 455.00 | 1800 | 1792.4 | 1733–1800 | 100% (100/100); 96.3%–100.0% | 815.56 | 5150.26 | 1814.2 |
| [external_whale_limited](#scenario-external_whale_limited) | grid | seasonal_pacing | 455.00 | 1800 | 1799.3 | 1792–1800 | 100% (100/100); 96.3%–100.0% | 818.70 | 5147.96 | 1821.1 |
| [external_whale_limited](#scenario-external_whale_limited) | adaptive | budget_only | 455.00 | 1800 | 1822.3 | 1733–1921 | 100% (100/100); 96.3%–100.0% | 829.16 | 5154.63 | 1823.2 |
| [external_whale_limited](#scenario-external_whale_limited) | adaptive | plan_capped | 455.00 | 1800 | 1792.4 | 1733–1800 | 100% (100/100); 96.3%–100.0% | 815.56 | 5150.26 | 1814.2 |
| [external_whale_limited](#scenario-external_whale_limited) | adaptive | seasonal_pacing | 455.00 | 1800 | 1799.3 | 1792–1800 | 100% (100/100); 96.3%–100.0% | 818.70 | 5147.96 | 1821.1 |
| [external_whale_blocking](#scenario-external_whale_blocking) | legacy | budget_only | 1000.00 | 0 | 0.0 | 0–0 | 0% (0/100); 0.0%–3.7% | 0.00 | 8398.78 | 21.8 |
| [external_whale_blocking](#scenario-external_whale_blocking) | legacy | plan_capped | 1000.00 | 0 | 0.0 | 0–0 | 0% (0/100); 0.0%–3.7% | 0.00 | 8369.52 | 21.8 |
| [external_whale_blocking](#scenario-external_whale_blocking) | legacy | seasonal_pacing | 1000.00 | 0 | 0.0 | 0–0 | 0% (0/100); 0.0%–3.7% | 0.00 | 8369.52 | 21.8 |
| [external_whale_blocking](#scenario-external_whale_blocking) | grid | — | — | — | — | — | infeasible | — | — | — |
| [external_whale_blocking](#scenario-external_whale_blocking) | adaptive | — | — | — | — | — | search_exhausted | — | — | — |
| [several_external_large](#scenario-several_external_large) | legacy | budget_only | 1000.00 | 0 | 0.0 | 0–0 | 0% (0/100); 0.0%–3.7% | 0.00 | 8519.33 | 21.8 |
| [several_external_large](#scenario-several_external_large) | legacy | plan_capped | 1000.00 | 0 | 0.0 | 0–0 | 0% (0/100); 0.0%–3.7% | 0.00 | 8519.33 | 21.8 |
| [several_external_large](#scenario-several_external_large) | legacy | seasonal_pacing | 1000.00 | 0 | 0.0 | 0–0 | 0% (0/100); 0.0%–3.7% | 0.00 | 8519.33 | 21.8 |
| [several_external_large](#scenario-several_external_large) | grid | — | — | — | — | — | infeasible | — | — | — |
| [several_external_large](#scenario-several_external_large) | adaptive | — | — | — | — | — | search_exhausted | — | — | — |
| [we_are_large](#scenario-we_are_large) | legacy | budget_only | 999.99 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 5978.19 | 5978.19 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | legacy | plan_capped | 999.99 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 5978.19 | 5978.19 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | legacy | seasonal_pacing | 999.99 | 6000 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 5959.48 | 5959.48 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | grid | budget_only | 1000.00 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 5978.23 | 5978.23 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | grid | plan_capped | 1000.00 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 5978.23 | 5978.23 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | grid | seasonal_pacing | 1000.00 | 6000 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 5959.52 | 5959.52 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | adaptive | budget_only | 1000.00 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 5978.23 | 5978.23 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | adaptive | plan_capped | 1000.00 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 5978.23 | 5978.23 | 5400.0 |
| [we_are_large](#scenario-we_are_large) | adaptive | seasonal_pacing | 1000.00 | 6000 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 5959.52 | 5959.52 | 5400.0 |
| [several_large_including_us](#scenario-several_large_including_us) | legacy | budget_only | 999.99 | 5000 | 4979.1 | 4897–5000 | 100% (100/100); 96.3%–100.0% | 4979.03 | 5948.10 | 4379.9 |
| [several_large_including_us](#scenario-several_large_including_us) | legacy | plan_capped | 999.99 | 5000 | 4984.9 | 4897–5000 | 100% (100/100); 96.3%–100.0% | 4984.83 | 5928.53 | 4406.6 |
| [several_large_including_us](#scenario-several_large_including_us) | legacy | seasonal_pacing | 999.99 | 5000 | 4996.5 | 4980–5000 | 100% (100/100); 96.3%–100.0% | 4996.46 | 5928.81 | 4418.6 |
| [several_large_including_us](#scenario-several_large_including_us) | grid | budget_only | 1000.00 | 5000 | 4979.1 | 4897–5000 | 100% (100/100); 96.3%–100.0% | 4979.06 | 5948.13 | 4379.9 |
| [several_large_including_us](#scenario-several_large_including_us) | grid | plan_capped | 1000.00 | 5000 | 4984.9 | 4897–5000 | 100% (100/100); 96.3%–100.0% | 4984.86 | 5928.56 | 4406.6 |
| [several_large_including_us](#scenario-several_large_including_us) | grid | seasonal_pacing | 1000.00 | 5000 | 4996.5 | 4980–5000 | 100% (100/100); 96.3%–100.0% | 4996.49 | 5928.84 | 4418.6 |
| [several_large_including_us](#scenario-several_large_including_us) | adaptive | budget_only | 1000.00 | 5000 | 4979.1 | 4897–5000 | 100% (100/100); 96.3%–100.0% | 4979.06 | 5948.13 | 4379.9 |
| [several_large_including_us](#scenario-several_large_including_us) | adaptive | plan_capped | 1000.00 | 5000 | 4984.9 | 4897–5000 | 100% (100/100); 96.3%–100.0% | 4984.86 | 5928.56 | 4406.6 |
| [several_large_including_us](#scenario-several_large_including_us) | adaptive | seasonal_pacing | 1000.00 | 5000 | 4996.5 | 4980–5000 | 100% (100/100); 96.3%–100.0% | 4996.49 | 5928.84 | 4418.6 |
| [single_buyer](#scenario-single_buyer) | legacy | budget_only | 200.01 | 6000 | 5999.1 | 5893–6116 | 100% (100/100); 96.3%–100.0% | 1199.86 | 1199.86 | 0.0 |
| [single_buyer](#scenario-single_buyer) | legacy | plan_capped | 200.01 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 1195.68 | 1195.68 | 0.0 |
| [single_buyer](#scenario-single_buyer) | legacy | seasonal_pacing | 200.01 | 6000 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 1191.94 | 1191.94 | 0.0 |
| [single_buyer](#scenario-single_buyer) | grid | budget_only | 200.00 | 6000 | 5999.1 | 5893–6116 | 100% (100/100); 96.3%–100.0% | 1199.83 | 1199.83 | 0.0 |
| [single_buyer](#scenario-single_buyer) | grid | plan_capped | 200.00 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 1195.65 | 1195.65 | 0.0 |
| [single_buyer](#scenario-single_buyer) | grid | seasonal_pacing | 200.00 | 6000 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 1191.90 | 1191.90 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive | budget_only | 200.00 | 6000 | 5999.1 | 5893–6116 | 100% (100/100); 96.3%–100.0% | 1199.83 | 1199.83 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive | plan_capped | 200.00 | 6000 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 1195.65 | 1195.65 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive | seasonal_pacing | 200.00 | 6000 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 1191.90 | 1191.90 | 0.0 |
| [mixed_targeting](#scenario-mixed_targeting) | legacy | budget_only | 200.01 | 3000 | 1765.2 | 1697–1866 | 100% (100/100); 96.3%–100.0% | 353.05 | 3552.55 | 34.4 |
| [mixed_targeting](#scenario-mixed_targeting) | legacy | plan_capped | 200.01 | 3000 | 1765.2 | 1697–1866 | 100% (100/100); 96.3%–100.0% | 353.05 | 3552.55 | 34.4 |
| [mixed_targeting](#scenario-mixed_targeting) | legacy | seasonal_pacing | 200.01 | 3000 | 2545.8 | 2438–2686 | 100% (100/100); 96.3%–100.0% | 509.18 | 3490.46 | 489.0 |
| [mixed_targeting](#scenario-mixed_targeting) | grid | budget_only | 200.00 | 3000 | 1765.2 | 1697–1866 | 100% (100/100); 96.3%–100.0% | 353.04 | 3552.54 | 34.4 |
| [mixed_targeting](#scenario-mixed_targeting) | grid | plan_capped | 200.00 | 3000 | 1765.2 | 1697–1866 | 100% (100/100); 96.3%–100.0% | 353.04 | 3552.54 | 34.4 |
| [mixed_targeting](#scenario-mixed_targeting) | grid | seasonal_pacing | 200.00 | 3000 | 2545.8 | 2438–2686 | 100% (100/100); 96.3%–100.0% | 509.16 | 3490.45 | 489.0 |
| [mixed_targeting](#scenario-mixed_targeting) | adaptive | budget_only | 200.00 | 3000 | 1765.2 | 1697–1866 | 100% (100/100); 96.3%–100.0% | 353.04 | 3552.54 | 34.4 |
| [mixed_targeting](#scenario-mixed_targeting) | adaptive | plan_capped | 200.00 | 3000 | 1765.2 | 1697–1866 | 100% (100/100); 96.3%–100.0% | 353.04 | 3552.54 | 34.4 |
| [mixed_targeting](#scenario-mixed_targeting) | adaptive | seasonal_pacing | 200.00 | 3000 | 2545.8 | 2438–2686 | 100% (100/100); 96.3%–100.0% | 509.16 | 3490.45 | 489.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | legacy | budget_only | 460.00 | 1798 | 1437.3 | 1344–1556 | 100% (100/100); 96.3%–100.0% | 661.18 | 2511.36 | 2634.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | legacy | plan_capped | 460.00 | 1798 | 1437.3 | 1344–1556 | 100% (100/100); 96.3%–100.0% | 661.18 | 2511.36 | 2634.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | legacy | seasonal_pacing | 460.00 | 1798 | 1796.4 | 1788–1798 | 100% (100/100); 96.3%–100.0% | 826.37 | 2479.20 | 2993.1 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | grid | budget_only | 465.00 | 1798 | 1437.3 | 1344–1556 | 100% (100/100); 96.3%–100.0% | 668.36 | 2518.54 | 2634.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | grid | plan_capped | 465.00 | 1798 | 1437.3 | 1344–1556 | 100% (100/100); 96.3%–100.0% | 668.36 | 2518.54 | 2634.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | grid | seasonal_pacing | 465.00 | 1798 | 1796.5 | 1788–1798 | 100% (100/100); 96.3%–100.0% | 835.35 | 2488.17 | 2993.1 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | adaptive | budget_only | 465.00 | 1798 | 1437.3 | 1344–1556 | 100% (100/100); 96.3%–100.0% | 668.36 | 2518.54 | 2634.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | adaptive | plan_capped | 465.00 | 1798 | 1437.3 | 1344–1556 | 100% (100/100); 96.3%–100.0% | 668.36 | 2518.54 | 2634.0 |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | adaptive | seasonal_pacing | 465.00 | 1798 | 1796.5 | 1788–1798 | 100% (100/100); 96.3%–100.0% | 835.35 | 2488.17 | 2993.1 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | legacy | budget_only | 460.00 | 1798 | 1825.6 | 1747–1923 | 100% (100/100); 96.3%–100.0% | 839.79 | 3135.26 | 1824.5 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | legacy | plan_capped | 460.00 | 1798 | 1792.2 | 1747–1798 | 100% (100/100); 96.3%–100.0% | 824.44 | 3126.22 | 1813.0 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | legacy | seasonal_pacing | 460.00 | 1798 | 1797.5 | 1790–1798 | 100% (100/100); 96.3%–100.0% | 826.88 | 3125.71 | 1818.3 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | grid | budget_only | 465.00 | 1798 | 1825.6 | 1747–1923 | 100% (100/100); 96.3%–100.0% | 848.91 | 3144.38 | 1824.5 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | grid | plan_capped | 465.00 | 1798 | 1792.2 | 1747–1798 | 100% (100/100); 96.3%–100.0% | 833.39 | 3135.17 | 1813.0 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | grid | seasonal_pacing | 465.00 | 1798 | 1797.6 | 1790–1798 | 100% (100/100); 96.3%–100.0% | 835.87 | 3134.69 | 1818.3 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | adaptive | budget_only | 465.00 | 1798 | 1825.6 | 1747–1923 | 100% (100/100); 96.3%–100.0% | 848.91 | 3144.38 | 1824.5 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | adaptive | plan_capped | 465.00 | 1798 | 1792.2 | 1747–1798 | 100% (100/100); 96.3%–100.0% | 833.39 | 3135.17 | 1813.0 |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | adaptive | seasonal_pacing | 465.00 | 1798 | 1797.6 | 1790–1798 | 100% (100/100); 96.3%–100.0% | 835.87 | 3134.69 | 1818.3 |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | legacy | budget_only | 1000.00 | 0 | 2.0 | 0–6 | 0% (0/100); 0.0%–3.7% | 2.02 | 3120.19 | 27.3 |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | legacy | plan_capped | 1000.00 | 0 | 1.6 | 0–2 | 0% (0/100); 0.0%–3.7% | 1.65 | 3111.83 | 21.4 |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | legacy | seasonal_pacing | 1000.00 | 0 | 2.0 | 1–2 | 0% (0/100); 0.0%–3.7% | 1.98 | 3112.01 | 21.8 |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | grid | — | — | — | — | — | infeasible | — | — | — |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | adaptive | — | — | — | — | — | search_exhausted | — | — | — |

[↑ Back to contents](#top)

<a id="search"></a>

## Adaptive and exhaustive search

The comparison uses the same grid in each scenario. Evaluation counts are calls to the candidate price evaluator. The reported time is one measurement of the complete forecast, including its hourly LPs.

| Scenario | Status adaptive | Optimum | Measurements grid/adaptive | Time, ms grid/adaptive | Deviation CPM | Missed grid |
| --- | --- | --- | ---: | ---: | ---: | --- |
| [peers_cluster](#scenario-peers_cluster) | feasible | unresolved | 54 / 32 | 51.80 / 28.34 | 0.0 | none |
| [no_large_player](#scenario-no_large_player) | feasible | grid | 1 / 1 | 0.93 / 0.99 | 0.0 | none |
| [external_whale_limited](#scenario-external_whale_limited) | feasible | unresolved | 52 / 32 | 62.79 / 50.95 | 0.0 | none |
| [external_whale_blocking](#scenario-external_whale_blocking) | search_exhausted | unresolved | 161 / 32 | 329.45 / 83.20 | — | none |
| [several_external_large](#scenario-several_external_large) | search_exhausted | unresolved | 161 / 32 | 229.45 / 46.48 | — | none |
| [we_are_large](#scenario-we_are_large) | feasible | grid | 1 / 1 | 2.71 / 1.55 | 0.0 | none |
| [several_large_including_us](#scenario-several_large_including_us) | feasible | grid | 1 / 1 | 2.59 / 2.06 | 0.0 | none |
| [single_buyer](#scenario-single_buyer) | feasible | grid | 1 / 1 | 2.15 / 0.82 | 0.0 | none |
| [mixed_targeting](#scenario-mixed_targeting) | feasible | grid | 1 / 1 | 1.38 / 1.09 | 0.0 | none |
| [peers_traffic_shortage](#scenario-peers_traffic_shortage) | feasible | unresolved | 54 / 32 | 87.99 / 60.96 | 0.0 | none |
| [peers_seasonal_peak](#scenario-peers_seasonal_peak) | feasible | unresolved | 54 / 32 | 119.26 / 67.53 | 0.0 | none |
| [peers_fixed_volumes](#scenario-peers_fixed_volumes) | search_exhausted | unresolved | 161 / 32 | 288.53 / 62.79 | — | none |

[↑ Back to contents](#top)

<a id="materials"></a>

## Additional materials

[Full inputs and replay results](delivery_comparison.json).

![Forecast and simulated delivery](delivery_comparison.png)

### Impressions and revenue by CPM

The price sweep varies ad_new CPM from 200 to 1000 in increments of 50. It also checks in-range competitor prices and adjacent ±5 CPM ticks. The LP is recomputed at each price.
The benchmark replays plan_capped delivery for 100 seeds with fixed budgets and quotas.
Each seed that misses min_impressions contributes zero to all three chart metrics, and the LP line is zero where the price is infeasible or the forecast falls short. The budget limits delivery inside the simulator. The JSON preserves raw impressions and payments as well as chart_metrics. Solid lines show replay means, dashed lines show forecasts, and shaded regions show observed ranges.

- Blue: [peers_cluster](#scenario-peers_cluster), five comparable competitors, our 2400. budget]
- Orange: [external_whale_limited](#scenario-external_whale_limited), CPM competitor 1400 with 2400 quota and two conventional; our budget 2400.
- Green: [we_are_large](#scenario-we_are_large), we are a big buyer with a budget 6000, three competitors CPM 260/320/380.]

Our campaign revenue = its impressions × its CPM / 1000. Total site revenue =
**Σ (shows of each campaign × its CPM / 1000)**, including competitors.

![Impressions by CPM](price_impressions.png)

![New campaign revenue by CPM](price_campaign_revenue.png)

![Total revenue by CPM](price_total_revenue.png)

[Price curves and raw results](price_curves.json).

[↑ Back to contents](#top)
