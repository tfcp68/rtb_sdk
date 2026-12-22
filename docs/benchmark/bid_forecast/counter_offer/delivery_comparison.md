<a id="top"></a>

# Counteroffers for infeasible impression minimums

## Experimental setup

Each original request is infeasible on the 200–1000 CPM grid at 5 CPM increments. The benchmark first runs without counteroffers, then repeats the request with `allow_counter_offer=True`. The offer uses the midpoint of 600 CPM and sets the minimum to `floor(forecast × 0.9)`. Both are fixed before replay.

Accepting the offer changes only `min_impressions`. The price, budget, competitors and measured LP plan carry over without another bid search. Pacing uses the accepted minimum. Each seed reuses the same requests and winner-selection randomness.

Synthetic period: two hours 01.01.2024 UTC; **100 seeds**. The study tests the model and execution on synthetic traffic.

## Contents

- [Counteroffers for the original requests](#offers)
- [Conclusions](#conclusions)
- [Algorithms, delivery constraints and scenarios](#guide)
- [Delivery and total revenue](#delivery)
- [Search cost and completeness](#search)
- [Charts and full results](#materials)

<a id="offers"></a>

## Counteroffers for the original requests

This table uses exhaustive grid search. Forecast impressions and expected spend are evaluated at the offer CPM. The offered minimum applies the safety margin to those impressions.

| Scenario | Original minimum | Disabled | Enabled | CPM | Forecast | Offered minimum | Margin (impressions) | Expected spend / budget |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [single_buyer](#scenario-single_buyer) | 9000 | infeasible | counter_offer | 600 | 6000 | 5400 | 600 | 3600.00 / 4800 |
| [limited_competitor](#scenario-limited_competitor) | 5000 | infeasible | counter_offer | 600 | 3600 | 3240 | 360 | 2160.00 / 4800 |
| [budget_shortage](#scenario-budget_shortage) | 4000 | infeasible | counter_offer | 600 | 1000 | 900 | 100 | 600.00 / 600 |
| [traffic_shortage](#scenario-traffic_shortage) | 9000 | infeasible | counter_offer | 600 | 6000 | 5400 | 600 | 3600.00 / 4800 |
| [targeting_shift](#scenario-targeting_shift) | 9000 | infeasible | counter_offer | 600 | 6000 | 5400 | 600 | 3600.00 / 4800 |
| [blocked](#scenario-blocked) | 9000 | infeasible | infeasible | — | — | — | — | — |

<a id="conclusions"></a>

## Meeting the offered minimum

The Wilson interval describes the share of replays meeting the offered minimum in this generator. The original target is tracked separately.

| Scenario | Offer met with plan_capped | Offer met with pacing | Original minimum met with plan_capped |
| --- | --- | --- | ---: |
| [single_buyer](#scenario-single_buyer) | 100% (100/100); 96.3%–100.0% | 100% (100/100); 96.3%–100.0% | 0% |
| [limited_competitor](#scenario-limited_competitor) | 100% (100/100); 96.3%–100.0% | 100% (100/100); 96.3%–100.0% | 0% |
| [budget_shortage](#scenario-budget_shortage) | 100% (100/100); 96.3%–100.0% | 100% (100/100); 96.3%–100.0% | 0% |
| [traffic_shortage](#scenario-traffic_shortage) | 0% (0/100); 0.0%–3.7% | 0% (0/100); 0.0%–3.7% | 0% |
| [targeting_shift](#scenario-targeting_shift) | 0% (0/100); 0.0%–3.7% | 0% (0/100); 0.0%–3.7% | 0% |

The offered minimum was missed in at least one plan_capped replay in 2 scenarios: `traffic_shortage`, `targeting_shift`.

The 10% margin can be exhausted by errors in traffic volume or audience composition. When a higher bidder fills the audience, there may be no positive-volume offer. A dash indicates results for an offer that could not be made.

When grid and adaptive_full produce the same price, minimum and plan, the benchmark reuses the same replay results.

In `budget_shortage`, the midpoint forecasts 1000 impressions at CPM 600. Another evaluated price forecasts 3000 impressions at CPM 200. The first counteroffer policy uses the midpoint CPM.

<a id="guide"></a>

## Algorithms, delivery constraints and scenarios

| Algorithm | Description |
| --- | --- |
| without_offer | Exhaustive grid search with counteroffers disabled. |
| grid | Exhaustive grid search with an evaluated midpoint offer after proven infeasibility. |
| adaptive_full | Adaptive search capped at 10,000 evaluations. It can cover the grid and produce the same offer. |
| adaptive_32 | Limit 32: Untested prices give search_exhausted, the counteroffer is not returned. |

| Delivery policy | Description |
| --- | --- |
| budget_only | New campaign cash quota, initial competitor quotas; constant weights LP. |
| plan_capped | In addition, each campaign is limited to its final LP plan. |
| seasonal_pacing | Plan and budget limits, seasonal ceiling and weight adjustments every 100 request; price fixed. |

SDK filters check activity, dates, targeting, frequency and minimum spacing. Every scenario uses LP mode 1, which permits reallocation of competitors, and has no per-user caps. The LP maximizes revenue for a fixed CPM. The counteroffer midpoint is a pricing rule.

<a id="scenario-single_buyer"></a>

### `single_buyer`

**Unattainable initial target without competitors: 9000 impressions are required when predicting 6000 target queries.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 4800, tolerance 0%, minimum 9000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-limited_competitor"></a>

### `limited_competitor`

**CPM’s dear competitor 1400 with a 2400 quota leaves our campaign with predictive 3600 impressions, less than the initial minimum of 5000..** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 4800, tolerance 0%, minimum 5000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: large: geo ∈ {msk}, CPM 1400, quota 2400, current_report=2400. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-budget_shortage"></a>

### `budget_shortage`

**The 4000 minimum is unattainable due to the 600: budget, even with the 200 CPM, the cash quota is only 3000 impressions.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 600, tolerance 0%, minimum 4000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-traffic_shortage"></a>

### `traffic_shortage`

**Same counterfer as no competitors, but actual flow on the 20% is below forecast.10%. stock adequacy check** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 8000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 4800, tolerance 0%, minimum 9000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-targeting_shift"></a>

### `targeting_shift`

**The same counter-offer, but the share of target Moscow in the stream falls from the forecast 60% to 45%. Audience Error Check.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 45% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 4800, tolerance 0%, minimum 9000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: none. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="scenario-blocked"></a>

### `blocked`

**Failure control: CPM competitor 1400 with a 6500 quota occupies the entire forecast target audience.** Period: 2024-01-01 00:00–02:00 UTC. The forecast has 10000 requests and the replay has 10000. Moscow accounts for 60% of the forecast and 60% of replay traffic. The rest is from Saint Petersburg. Each request selects uniformly from 10000 possible user IDs. New campaign ad_new: geo ∈ {msk}, budget 4800, tolerance 0%, minimum 9000 impressions, range 200–1000 CPM and objective to minimize CPM in LP mode 1. Competitors: large: geo ∈ {msk}, CPM 1400, quota 6500, current_report=6000. Hourly forecast and replay split: 50%/50%. All campaigns are active throughout the period and have a contractual minimum of zero. Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing.

[↑ Back to contents](#top)

<a id="delivery"></a>

## Delivery and total revenue after acceptance

The table includes results for every seed, including runs that miss the minimum. Min–max is the observed range. Total revenue sums impressions × CPM / 1000 across campaigns. Competitor losses sum positive shortfalls from current_report.

| Scenario | Algorithm | Delivery policy | CPM | Forecast | Offered minimum | Actual mean | Min–max | Offer met (successes/runs), 95% CI | Original minimum | New campaign spend | Total revenue | Competitor losses |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: |
| [single_buyer](#scenario-single_buyer) | without_offer | — | — | — | — | — | — | infeasible | — | — | — | — |
| [single_buyer](#scenario-single_buyer) | grid | budget_only | 600 | 6000 | 5400 | 5999.1 | 5893–6116 | 100% (100/100); 96.3%–100.0% | 0% | 3599.48 | 3599.48 | 0.0 |
| [single_buyer](#scenario-single_buyer) | grid | plan_capped | 600 | 6000 | 5400 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 0% | 3586.94 | 3586.94 | 0.0 |
| [single_buyer](#scenario-single_buyer) | grid | seasonal_pacing | 600 | 6000 | 5400 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 0% | 3575.71 | 3575.71 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive_full | budget_only | 600 | 6000 | 5400 | 5999.1 | 5893–6116 | 100% (100/100); 96.3%–100.0% | 0% | 3599.48 | 3599.48 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive_full | plan_capped | 600 | 6000 | 5400 | 5978.2 | 5893–6000 | 100% (100/100); 96.3%–100.0% | 0% | 3586.94 | 3586.94 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive_full | seasonal_pacing | 600 | 6000 | 5400 | 5959.5 | 5881–6000 | 100% (100/100); 96.3%–100.0% | 0% | 3575.71 | 3575.71 | 0.0 |
| [single_buyer](#scenario-single_buyer) | adaptive_32 | — | — | — | — | — | — | search_exhausted | — | — | — | — |
| [limited_competitor](#scenario-limited_competitor) | without_offer | — | — | — | — | — | — | infeasible | — | — | — | — |
| [limited_competitor](#scenario-limited_competitor) | grid | budget_only | 600 | 3600 | 3240 | 3616.8 | 3526–3716 | 100% (100/100); 96.3%–100.0% | 0% | 2170.07 | 5505.36 | 17.6 |
| [limited_competitor](#scenario-limited_competitor) | grid | plan_capped | 600 | 3600 | 3240 | 3588.8 | 3526–3600 | 100% (100/100); 96.3%–100.0% | 0% | 2153.28 | 5498.48 | 10.6 |
| [limited_competitor](#scenario-limited_competitor) | grid | seasonal_pacing | 600 | 3600 | 3240 | 3597.6 | 3579–3600 | 100% (100/100); 96.3%–100.0% | 0% | 2158.55 | 5491.42 | 19.4 |
| [limited_competitor](#scenario-limited_competitor) | adaptive_full | budget_only | 600 | 3600 | 3240 | 3616.8 | 3526–3716 | 100% (100/100); 96.3%–100.0% | 0% | 2170.07 | 5505.36 | 17.6 |
| [limited_competitor](#scenario-limited_competitor) | adaptive_full | plan_capped | 600 | 3600 | 3240 | 3588.8 | 3526–3600 | 100% (100/100); 96.3%–100.0% | 0% | 2153.28 | 5498.48 | 10.6 |
| [limited_competitor](#scenario-limited_competitor) | adaptive_full | seasonal_pacing | 600 | 3600 | 3240 | 3597.6 | 3579–3600 | 100% (100/100); 96.3%–100.0% | 0% | 2158.55 | 5491.42 | 19.4 |
| [limited_competitor](#scenario-limited_competitor) | adaptive_32 | — | — | — | — | — | — | search_exhausted | — | — | — | — |
| [budget_shortage](#scenario-budget_shortage) | without_offer | — | — | — | — | — | — | infeasible | — | — | — | — |
| [budget_shortage](#scenario-budget_shortage) | grid | budget_only | 600 | 1000 | 900 | 1000.0 | 1000–1000 | 100% (100/100); 96.3%–100.0% | 0% | 600.00 | 600.00 | 0.0 |
| [budget_shortage](#scenario-budget_shortage) | grid | plan_capped | 600 | 1000 | 900 | 1000.0 | 1000–1000 | 100% (100/100); 96.3%–100.0% | 0% | 600.00 | 600.00 | 0.0 |
| [budget_shortage](#scenario-budget_shortage) | grid | seasonal_pacing | 600 | 1000 | 900 | 1000.0 | 1000–1000 | 100% (100/100); 96.3%–100.0% | 0% | 600.00 | 600.00 | 0.0 |
| [budget_shortage](#scenario-budget_shortage) | adaptive_full | budget_only | 600 | 1000 | 900 | 1000.0 | 1000–1000 | 100% (100/100); 96.3%–100.0% | 0% | 600.00 | 600.00 | 0.0 |
| [budget_shortage](#scenario-budget_shortage) | adaptive_full | plan_capped | 600 | 1000 | 900 | 1000.0 | 1000–1000 | 100% (100/100); 96.3%–100.0% | 0% | 600.00 | 600.00 | 0.0 |
| [budget_shortage](#scenario-budget_shortage) | adaptive_full | seasonal_pacing | 600 | 1000 | 900 | 1000.0 | 1000–1000 | 100% (100/100); 96.3%–100.0% | 0% | 600.00 | 600.00 | 0.0 |
| [budget_shortage](#scenario-budget_shortage) | adaptive_32 | — | — | — | — | — | — | search_exhausted | — | — | — | — |
| [traffic_shortage](#scenario-traffic_shortage) | without_offer | — | — | — | — | — | — | infeasible | — | — | — | — |
| [traffic_shortage](#scenario-traffic_shortage) | grid | budget_only | 600 | 6000 | 5400 | 4801.3 | 4688–4915 | 0% (0/100); 0.0%–3.7% | 0% | 2880.80 | 2880.80 | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | grid | plan_capped | 600 | 6000 | 5400 | 4801.3 | 4688–4915 | 0% (0/100); 0.0%–3.7% | 0% | 2880.80 | 2880.80 | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | grid | seasonal_pacing | 600 | 6000 | 5400 | 4800.9 | 4688–4914 | 0% (0/100); 0.0%–3.7% | 0% | 2880.51 | 2880.51 | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive_full | budget_only | 600 | 6000 | 5400 | 4801.3 | 4688–4915 | 0% (0/100); 0.0%–3.7% | 0% | 2880.80 | 2880.80 | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive_full | plan_capped | 600 | 6000 | 5400 | 4801.3 | 4688–4915 | 0% (0/100); 0.0%–3.7% | 0% | 2880.80 | 2880.80 | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive_full | seasonal_pacing | 600 | 6000 | 5400 | 4800.9 | 4688–4914 | 0% (0/100); 0.0%–3.7% | 0% | 2880.51 | 2880.51 | 0.0 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive_32 | — | — | — | — | — | — | search_exhausted | — | — | — | — |
| [targeting_shift](#scenario-targeting_shift) | without_offer | — | — | — | — | — | — | infeasible | — | — | — | — |
| [targeting_shift](#scenario-targeting_shift) | grid | budget_only | 600 | 6000 | 5400 | 4505.0 | 4388–4638 | 0% (0/100); 0.0%–3.7% | 0% | 2703.00 | 2703.00 | 0.0 |
| [targeting_shift](#scenario-targeting_shift) | grid | plan_capped | 600 | 6000 | 5400 | 4505.0 | 4388–4638 | 0% (0/100); 0.0%–3.7% | 0% | 2703.00 | 2703.00 | 0.0 |
| [targeting_shift](#scenario-targeting_shift) | grid | seasonal_pacing | 600 | 6000 | 5400 | 4504.5 | 4385–4638 | 0% (0/100); 0.0%–3.7% | 0% | 2702.71 | 2702.71 | 0.0 |
| [targeting_shift](#scenario-targeting_shift) | adaptive_full | budget_only | 600 | 6000 | 5400 | 4505.0 | 4388–4638 | 0% (0/100); 0.0%–3.7% | 0% | 2703.00 | 2703.00 | 0.0 |
| [targeting_shift](#scenario-targeting_shift) | adaptive_full | plan_capped | 600 | 6000 | 5400 | 4505.0 | 4388–4638 | 0% (0/100); 0.0%–3.7% | 0% | 2703.00 | 2703.00 | 0.0 |
| [targeting_shift](#scenario-targeting_shift) | adaptive_full | seasonal_pacing | 600 | 6000 | 5400 | 4504.5 | 4385–4638 | 0% (0/100); 0.0%–3.7% | 0% | 2702.71 | 2702.71 | 0.0 |
| [targeting_shift](#scenario-targeting_shift) | adaptive_32 | — | — | — | — | — | — | search_exhausted | — | — | — | — |
| [blocked](#scenario-blocked) | without_offer | — | — | — | — | — | — | infeasible | — | — | — | — |
| [blocked](#scenario-blocked) | grid | — | — | — | — | — | — | infeasible | — | — | — | — |
| [blocked](#scenario-blocked) | adaptive_full | — | — | — | — | — | — | infeasible | — | — | — | — |
| [blocked](#scenario-blocked) | adaptive_32 | — | — | — | — | — | — | search_exhausted | — | — | — | — |

<a id="search"></a>

## Search cost and completeness

Timing is measured once for each algorithm and scenario. Evaluations are calls to the price evaluator and include the midpoint if it had not been checked. For counteroffers, grid optimality refers to the proof of infeasibility for the original request. The binding constraints here are targeted inventory, the budget cap or higher-priced demand.

| Scenario | Algorithm | Status | Evaluations | Grid optimality | Time (ms) |
| --- | --- | --- | ---: | --- | ---: |
| [single_buyer](#scenario-single_buyer) | without_offer | infeasible | 161 | grid | 42.75 |
| [single_buyer](#scenario-single_buyer) | grid | counter_offer | 161 | grid | 43.16 |
| [single_buyer](#scenario-single_buyer) | adaptive_full | counter_offer | 161 | grid | 39.82 |
| [single_buyer](#scenario-single_buyer) | adaptive_32 | search_exhausted | 32 | unresolved | 8.96 |
| [limited_competitor](#scenario-limited_competitor) | without_offer | infeasible | 161 | grid | 67.70 |
| [limited_competitor](#scenario-limited_competitor) | grid | counter_offer | 161 | grid | 67.24 |
| [limited_competitor](#scenario-limited_competitor) | adaptive_full | counter_offer | 161 | grid | 57.45 |
| [limited_competitor](#scenario-limited_competitor) | adaptive_32 | search_exhausted | 32 | unresolved | 14.34 |
| [budget_shortage](#scenario-budget_shortage) | without_offer | infeasible | 161 | grid | 49.22 |
| [budget_shortage](#scenario-budget_shortage) | grid | counter_offer | 161 | grid | 46.62 |
| [budget_shortage](#scenario-budget_shortage) | adaptive_full | counter_offer | 161 | grid | 42.37 |
| [budget_shortage](#scenario-budget_shortage) | adaptive_32 | search_exhausted | 32 | unresolved | 7.43 |
| [traffic_shortage](#scenario-traffic_shortage) | without_offer | infeasible | 161 | grid | 40.34 |
| [traffic_shortage](#scenario-traffic_shortage) | grid | counter_offer | 161 | grid | 48.64 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive_full | counter_offer | 161 | grid | 42.82 |
| [traffic_shortage](#scenario-traffic_shortage) | adaptive_32 | search_exhausted | 32 | unresolved | 7.37 |
| [targeting_shift](#scenario-targeting_shift) | without_offer | infeasible | 161 | grid | 45.63 |
| [targeting_shift](#scenario-targeting_shift) | grid | counter_offer | 161 | grid | 41.76 |
| [targeting_shift](#scenario-targeting_shift) | adaptive_full | counter_offer | 161 | grid | 38.95 |
| [targeting_shift](#scenario-targeting_shift) | adaptive_32 | search_exhausted | 32 | unresolved | 7.76 |
| [blocked](#scenario-blocked) | without_offer | infeasible | 161 | grid | 58.72 |
| [blocked](#scenario-blocked) | grid | infeasible | 161 | grid | 52.97 |
| [blocked](#scenario-blocked) | adaptive_full | infeasible | 161 | grid | 52.85 |
| [blocked](#scenario-blocked) | adaptive_32 | search_exhausted | 32 | unresolved | 10.24 |

<a id="materials"></a>

## Additional materials

[Full scenarios, forecasts and replay results](delivery_comparison.json).

![Forecast and simulated delivery](delivery_comparison.png)

### Impressions and revenue across CPMs after acceptance

For single_buyer, limited_competitor and budget_shortage, each price is replayed with the offered minimum and the same budget and competition. The sweep checks 200 to 1000 CPM in 200 CPM increments and includes ticks near in-range competitor prices. Each point recomputes the LP and plan_capped replay. The vertical line marks the accepted offer of 600 CPM.

A seed that misses the agreed minimum contributes zero impressions and revenue to the charts. A price that fails the LP requirements also contributes zero on the LP line. Raw payments remain in JSON. Solid lines show the replay mean, dashed lines show the LP forecast, and shaded regions show the replay range.

![Impressions by CPM](price_impressions.png)

![New campaign revenue by CPM](price_campaign_revenue.png)

![Total revenue by CPM](price_total_revenue.png)

[Price curves and raw results](price_curves.json).

Traffic streams are synthetic and independent. The study does not model competitor responses, external auctions or publisher costs. Wilson intervals describe sampling variation under the generator.

[↑ Back to contents](#top)
