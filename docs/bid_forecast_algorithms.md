# Campaign bid selection and forecasting improvements

Code and source verification date: 30 November 2026

`forecast_bid` selects the CPM of one campaign through a seasonal LP balancer. In the previous search, errors were confirmed on valid inputs. These were corrected through an explicit result contract and a search by the final set of allowed bets. The next areas are probability prediction, dynamic budget management, and joint calculation of campaign rates.

Here, the confirmed SDK behavior, the experimental brute force implementation, and the proposed changes are divided. A more general overview of the bidding mechanisms is in [Optimal auction design](optimal_auction_design_review.md). The results of the reproducible comparison are in [audit search](benchmark/bid_forecast/README.md).]

## December 2026 implementation

Implemented `forecast_bid_detailed`, a single candidate meter and an orderly end-grid search. `bid_tick` sets the step; without it, `search_accuracy`, the default 0,5 CPM, is used. Both boundaries enter the domain, including the top boundary outside the regular grid. The first allowable measurement is optimal on this end domain. `max_evaluations` limits the number of LP measurements, 10 000. default Adds an adaptive grid and a separate seasonal pacing controller; external pricing model and joint betting remain research directions.

The detailed API returns `feasible` status, `infeasible` status on a given grid, or `search_exhausted` status, measured `report` plan, diagnostics, and separate `best_effort`. The old `forecast_bid` retains a successful result type, but now issues `BalancerError(NO_SOLUTION)` status if it fails. Entry parameters are checked; budget tolerance is used consistently in quota and expense. Zero CPM has a quota for physical traffic. The original `Ad.volume` is still replaced by a budget quota.

In addition, `prepare_slot_ads` was found to reset `min_vol`, and `ad_to_inner` also set a zero minimum. So the previous description of 3 mode as a strict LP constraint was inconsistent. The new prediction checks `ad.min_vol` of all campaigns on the final report and rejects underperformance; the 3 mode is so far compatible with 1. mode This is not an implementation of a joint LP with guaranteed lower bounds: such an LP can find an acceptable distribution that the current meter did not select.

[Comparison with execution in simulation](benchmark/bid_forecast/delivery_comparison.md) It contains the forecast and the actual impressions, the cost and the minimum performance rate on multiple threads. [comparison](../benchmarks/bid_forecast/legacy_forecast.py) The following sections of the audit capture the behavior of ** before fixing **, and the development plan separates the already implemented search from future models.

## Adaptive search and seasonal pacing

`forecast_bid_detailed({...params, "search_method": "adaptive_grid", "max_evaluations": 32})` uses the same end domain as the exact search. First, the boundaries, the rough nodes, and the neighboring price tics of competitors are measured. Then the intervals are divided, primarily with the transition of tolerance. The measurements are cached; their order is visible in `search.evaluated_bids`. The intervals with prices below the price already found can be missed by the target, but the unacceptable ends do not exclude the acceptable middle.

The rate found is always checked by the meter; `optimality="grid"` is returned only after checking all the best ticks for the purpose. Otherwise, the acceptable result is `optimality="unresolved"`. In the absence of a recommendation, an incomplete search returns `search_exhausted`, the full search returns `infeasible`. The default method remains `discrete_grid`; quick search does not receive guarantees from local refinement.

`SeasonalPacingController` gets accumulated real impressions and costs, seasonal share of past traffic and optional estimate of the balance of available inventory. It updates the multiplier by deviation from the seasonal plan, limits the rate of change and the multiplier range. Impression deficit increases priority, ahead of costs reduces it. For external first-price placement, CPM is separately calculated with price restrictions and budget balance. Inventory or money for the minimum is indicated by `minimum_unreachable`.

In the current internal auction, CPM does not manage online selection: the controller changes the weight of the new campaign, saving the payment CPM. `can_serve` checks before showing the cash balance and the accumulated seasonal ceiling of the plan. This is an experimental delivery policy that can lose early traffic if a seasonal forecast error is made; comparison with `plan_capped` is mandatory. Parameters, integration and an example API are described in [SDK](../src/rtb_sdk/balancer/README.md) guide].

In [benche](benchmark/bid_forecast/delivery_comparison.md) Now the search methods are compared separately (`legacy`, `grid`, `adaptive`) and performance (`budget_only`, `plan_capped`, `seasonal_pacing`The memo explains each scenario and column: External price models, dual optimization, joint equilibrium, ORTB and DP/RL are not included in this stage: for them, the document highlights independent inputs and productions that the current LP forecast does not have.

## Forecast model and constraints

Code: [forecast.py](../src/rtb_sdk/balancer/seasonal/forecast.py), [balancer_schemas.py](../src/rtb_sdk/schemas/balancer_schemas.py) scheme, [season balancer ](../src/rtb_sdk/balancer/seasonal/balance.py). Public import: `from rtb_sdk.balancer.seasonal import forecast_bid`].

At the entrance, one modifiable `ad` campaign, the remaining `ads` campaigns, `B` budget, `M` minimum impressions, period, traffic profile, targeting and CPM boundaries. For the `b > 0` trial bet, the code sets:

```text
volume(b) = floor(1000 × B / b)
report(b) = seasonal_LP(ad with CPM=b and volume=volume(b), other campaigns)
I(b) = report(b)[ad.id]
C(b) = I(b) × b / 1000
```

The `bid_direction='minimize'` goal is the minimum allowable CPM; `'maximize'` is the maximum. This does not equal the minimum total cost: the volume of `I(b)` also changes. To minimize costs, you need a separate `min C(b)` goal.

| LP mode | Candidate measurement | Restrictions on other campaigns |
| --- | --- | --- |
| 1 | Seasonal balancing | Free redistribution of volumes |
| 2 | Addition of the campaign | Volumes recorded by `current_report` |
| 3 | Seasonal balancing | As in 1, mode, `ad.min_vol` is additionally explicitly transferred |
| 4 | Seasonal Balancing and Loss Checking | Total loss of impressions is no more than `max_cannibalization` |

The old 1 mode kept `ad.min_vol` in the dictionary, but subsequent conversions of the seasonal balancer and `Ad → InnerAd` reset the minimum; the 3 mode did not actually provide it either; `min_impressions` sets the search target; the new meter additionally checks the contract `ad.min_vol` according to the report. Automatic conversion of the first to the second would change the competition.

The feature recommends a bet within a distribution model. It doesn't restore advertisers' unknown real rates. Targeting, budget, and minimum impressions aren't enough to pinpoint someone else's bet: you need competition observations or additional assumptions about participants' behavior.

## Confirmed problems

Staff checks from the initial audit: 90 forecast and seasonality tests, 581 whole balancer test passed in Python 3.12.7. They do not cover the violations below. Numerical examples are repeated by a separate [compare_search.py](../benchmarks/bid_forecast/compare_search.py) script; all parameters are saved in [JSON](benchmark/bid_forecast/search_comparison.json).

Basic scenario: 10 000 requests for two identical time slots; Moscow occupies 60% traffic; both campaigns are targeted at Moscow. The budget of the new campaign is 100 monetary units, minimum 1000 impressions. Competitor CPM - 10, limit of its impressions - 5000, base report - 3000. Deviations from these conditions are indicated in the table.

| Problem | Modification of baseline scenario | The result of the SDK | Expected behaviour |
| --- | --- | --- | --- |
| Boundaries not checked | No competitors; `min_bid=max_bid=10` | CPM 10, zero impressions | Evaluate the single allowed bid. The model forecasts 6000 impressions. |
| Maximization misses the upper feasible region | Competitor CPM 60, limit 10 000; direction `maximize`; range 1–100 | CPM 1, zero impressions | CPM 100 gives 1000 impressions and spend of 100 |
| Nonmonotone feasibility | Mode 4 with a zero-loss limit; 1–100 range | CPM ≈33,327 | CPM 1 already gives 1000 impressions with zero competitor losses |
| No infeasibility status | 9000 impressions required with available 6000 | CPM ≈11,111, zero impressions | Report the target as infeasible |
| Reversed bounds accepted | `min_bid=20`, `max_bid=10` | Returning CPM 10 | Input error |
| Budget tolerance omitted from the cap | No competitors; budget 10, tolerance 10%; range 10,5–10,9 | CPM 10,9, zero impressions | CPM 10,5 gives 1047 impressions at spend of 10.9935 ≤ 11 |

### Why binary search is not enough

Increasing the CPM increases the campaign coefficient in the target LP function, but at the same time reduces its budget quota. Therefore, the number of impressions does not need to increase. In the base scenario, the model gives approximately 6000 impressions at CPM 11, 2000 at CPM 50 and 1000 at CPM 100..

In 4 mode, admissibility can have several unrelated regions:

| CPM | New campaign impressions | Competitor losses against the 3000-impression baseline | Feasible at the zero-loss limit |
| ---: | ---: | ---: | --- |
| 1 | 1000 | 0 | Yes |
| 11 | 6000 | 3000 | No |
| 50 | 2000 | 0 | Yes |
| 100 | 1000 | 0 | Yes |

Binary search cannot choose a direction for one `False`: too low a rate, budget quota and excess losses require different actions, even checking both ends does not prove the absence of acceptable internal areas.

### Contract and documentation discrepancies

[Science.md](../src/rtb_sdk/balancer/Science.md) asserts the monotony of impressions and describes the limitation of each competitor's losses as a percentage. Real 4 mode checks ** for the total absolute number of lost impressions **. It also promises the best achievable result for an unattainable goal; the code can instead use an empty report. This also creates false competitors' losses: the lack of a calculated result is interpreted as their zero delivery.

`max_bid` is marked as an internal curve parameter in the diagram, although `_search_bounds` takes this into account in the public forecast. `_mode6_curve` and `_mode1_opportunity` are available only as internal functions; the numbering of some names and tests remains from the previous six modes.

## Proposed corrections to the SDK

### Validation and unified calculation of the candidate

1. Check mandatory fields, mode, direction, finiteness of numbers, `B ≥ 0`, integer `M ≥ 0`, `search_accuracy > 0`, consistency of campaign dictionaries and report. Return `BalancerError(INPUT_VALIDATION_ERROR)` for negative prices.
2. If the `max_bid < min_bid` is explicitly set, return the login error: If the upper bound is lower because of budget, the input is correct, but the goal is unattainable in the pay-as-you-go model.
3. Once you compute `B_eff = B × (1 + budget_tolerance / 100)` and use it in quotas, search limits, and cost checks. The proposed tolerance semantics is a user-authorized overrun, so `budget_tolerance ≥ 0`.
4. With `M=0`, require a final `max_bid` or a separate restricted search policy. Without an upper bound, the bid maximization problem may not have a final solution.
5. With `min_bid=max_bid`, measure this rate once, and check the range more narrowly than the search accuracy.
6. Select `evaluate_bid` with a single calculation of the report, impressions, expenses, losses and reasons for inadmissibility, the final result is always obtained from the measurement of the selected bet.

The zero rate requires a separate branch: when free screening is allowed, the budget does not limit the quota, but the physical volume and limits of the campaign are maintained. Substituting the arbitrary `1e9` hides this semantics. The experimental search below supports only positive CPMs.

Now, the budget quota is replacing `Ad.volume`; the tests use that contract. Before changing, it's explicitly splitting `requested_impressions` and `max_impressions_cap`. If the original `Ad.volume` becomes a strict restriction, apply `min(cap, floor(1000 × B_eff / b))` with a separate rule for the unlimited volume designation used in the SDK, and that's behavior change, not mechanical editing.

### Result and compatibility

The main fields of the implemented detailed result:

```python
{
    "status": "feasible",  # feasible | infeasible | search_exhausted
    "recommended_bid": 10.5,  # None when no feasible bid has been found
    "expected_impressions": 1047,
    "expected_spend": 10.9935,
    "cannibalization": {...},
    "search": {
        "method": "discrete_grid",
        "evaluations": 2,
        "optimality": "grid",  # grid | unresolved
    },
    "best_effort": None,
    "reason": None,
}
```

`infeasible` stands for proven unattainability: for example, insufficient physical capacity, incompatible budget or no solution on ** all-permissible discrete domain **. If only a sample of continuous range is examined, a negative result is `search_exhausted`. The acceptable rate found does not mean global optimality; this reflects `optimality`.

The `best_effort` is stored separately: the maximum volume found while respecting budget, prices and loss limits; with equality, the minimum cost. You can't pass it off as performing `M`. For real delivery, the minimum remains the model prediction.

In order not to change the existing type of `recommended_bid: float` without migrating, first add an extended API, such as `forecast_bid_detailed`. The old API now delegates the calculations to it and returns the old type only when an acceptable result is achieved; if unattainable, it gives out `BalancerError(NO_SOLUTION)` instead of a fictitious recommendation.

Intercept as inadmissibility of a particular candidate only `NO_SOLUTION` from LP. Errors of data and calculations do not turn into "there is no suitable rate".

### Semantics of losses and minimums

In the first step, save the current `max_cannibalization` as the absolute total limit and correct the documentation, enter the separate `max_total_lost_impressions` and `max_loss_percent_per_ad` if necessary, without changing the units of the existing parameter covertly. For zero base volume, the loss percentage is zero.

For the 2 mode, verify that the saved result actually complies with the obligations of each campaign. For the 1 and 3 modes, select and document the difference in `ad.min_vol` processing; while maintaining common current semantics, combine them with the 3. mode obsolescence period.

## Algorithms for choosing a single bid

### Exhaustive search over discrete bids

For a finite set of allowed `G` CPMs, measure each candidate and choose the minimum or maximum acceptable. The method does not require monotony and gives an accurate answer to ** on G**. The price is `O(|G| × seasonal LP cost)`; one seasonal calculation already contains decisions on hour slots.

This option is implemented as an exploratory [prototype ](../benchmarks/bid_forecast/compare_search.py). The grid starts in `min_bid` with 0,5 CPM increments, includes an upper bound, and uses a single efficient budget. This is a control grid, not a statement about the real price step of the platform. If the platform installs a discrete `bid_tick`, you should list all valid tics, not arbitrary physical CPMs.

The prototype demonstrates a replay fix without changing the SDK. It does not implement a full future validation contract, free impressions, all optional seasonal LP settings, or multiple bet co-settlement.

### Adaptive grid

The quick option that we're offering is to start with the boundaries and the rough grid, then refine the areas around the tolerance transitions and the best rate found. It's useful to add competitors' CPMs and nearby price tics, cache measurements, limit the number of LP calls, and return the diagnostic curve.

Without proven model regularity, this procedure remains a heuristic: a narrow allowable area can be between two unacceptable nodes. To guarantee the final price domain, you need to check the still not excluded tics or use proven upper and lower scores. Achieving the width of the local interval does not itself give global accuracy.

The choice offered is a complete brute force as a benchmark in small scenarios; an adaptive grid as an explicitly labeled fast mode; binary search only for a separately proven monotone predicate. Acceleration should be measured, not inferred from the starting nodes.

## Models and research for further development

### Probability of winning and market price

For an external auction, rate `F(b | x) = P(winning price ≤ b | context x)`, where the context includes targeting, time and site. Win-only learning biases the sample: when you lose, you usually only know that the required price is higher than our bet. At equal stakes, you need to consider the rules for resolving draws.

[Ren et al., Deep Landscape Forecasting for Real-time Bidding Advertising, KDD 2019](https://arxiv.org/abs/1905.03028) It combines price distribution modeling with survival analysis for censored observations, and it's the basis for working with incomplete auction logs, not a ready-made replacement for LP. The first experiment for a project might be a simple estimation of segment distribution with proper censorship accounting; a complex neural network is worth comparing with this basic option.

If `N_s` is the forecast of the number of available segment queries and `b` is measured in CPM, then when you pay your bet:

```text
I(b) = Σ_s N_s × F_s(b)
C_first(b) = b × I(b) / 1000
```

When paying the threshold price without additional commissions:

```text
C_second(b) = Σ_s N_s × E[Z_s × 1{Z_s ≤ b}] / 1000
```

Here, `Z_s` is the threshold for winning a CPM based on the minimum price of the site. These expressions set the expected volumes before taking into account additional delivery constraints. Frequency, targeting intersections and total inventory require separate accounting. Second-price costs cannot be considered as `b × I / 1000` by default.

It requires logs of all the queries involved, proposed bets, wins and losses, actual payments and context. The response of the 200/204 manager is not in itself an observation of the external market price.

### Adaptive pacing

[Balseiro and Gur, Learning in Repeated Auctions with Budgets, Management Science 2019](https://pubsonline.informs.org/doi/abs/10.1287/mnsc.2018.3174) They consider the adaptation of rates for actual expenses under budgetary constraints and analyze it in certain competitive regimes.

For the project, this is the next layer after the preliminary forecast: periodically compare real costs and impressions with the seasonal plan and update the rate ratio. The controller must take into account the remainder of time, available inventory, budget and deficit to the minimum amount. If the plan is no longer possible, raising the rate does not replace the diagnosis of unattainability.

A seasonal profile is better than a uniform plan when the available traffic is uneven; you need speed limits and protection against fluctuations; specific parameters are checked in a simulation; minimum impressions are not guaranteed only from the introduction of pacing.

### Dual optimization

[Balseiro, Lu and Mirrokni, Dual Mirror Descent for Online Allocation Problems, ICML 2020](https://proceedings.mlr.press/v119/balseiro20a.html) They support the dual multipliers of limited resources and update them online. There are applications for bidding with a budget; theoretical results depend on assumptions about the flow and scaling of resources.

The proposed adaptation: a budget multiplier raises the internal cost of spending money, and a single impression deficit multiplier prioritizes an underperforming campaign. This addition of a minimum of impressions requires its own feasibility and sustainability check: the source article warranties are not automatically carried over to it. At known internal placement prices, you can first solve a joint LP by volume, using dual estimates as priority signals rather than as the actual payment price.

### Joint optimization through pacing equilibrium

[Conitzer et al., Pacing Equilibrium in First-Price Auction Markets, EC 2019](https://arxiv.org/abs/1811.07166) They study the joint equilibrium of budget multipliers in the first-price market and calculate it through the convex Eisenberg-Gale program. The properties of singularity and computability relate to the formulation of the work.

For the all-campaign bet mode, this is a standalone candidate: for the `i` advertiser, the `s` bet is `alpha_i × value_i,s`. You need budgets and segment value estimates; a single budget to determine `value` is not enough. Our impression minimums, CPM limits, frequencies and contractual obligations will require model extensions. So independent calls to the current `forecast_bid` should not be declared equilibrium calculations.

### ORTB for clicks and conversions

[Zhang, Yuan and Wang, Optimal Real-Time Bidding for Display Advertising, KDD 2014](https://wnzhang.net/papers/ortb-kdd.pdf) In the initial formulation, the bet is used as an upper estimate of the cost of winning; the formula cannot be automatically transferred to any payment model.

If a campaign goal is to include clicks or conversions, CTR/CVR forecasting and calibration will be required, with the sole goal of “getting a minimum of impressions,” this is additional complexity; market price modeling and budget management are closer to the current task.

### Dynamic programming and reinforcement learning

[Cai et al., Real-Time Bidding by Reinforcement Learning in Display Advertising, WSDM 2017](https://arxiv.org/abs/1701.02490) They're formulating the bet as a sequential solution with the state of the campaign and future results. For a project, you can first build a small benchmark of dynamic programming by budget and time balances. Reinforcement learning makes sense after checking the simulator, payment models and simple pacing controllers: winning in a synthetic environment does not establish an improvement in real delivery.

## Implementation and validation plan

| Phase | Change | Acceptance criteria |
| --- | --- | --- |
| 1 | Uniform `evaluate_bid`, Validation, Budget, Border Check, Statuses | Reproduced errors covered by regression tests; no recommendations from an empty report |
| 2 | Full Discrete Search and Advanced API | Checked all tics of the declared domain; the selected bid re-passes the restrictions |
| 3 | Adaptive grid behind a separate parameter | Measured omissions of permissible areas, deviation from complete search and number of LP-calls |
| 4 | Probability of winning and pacing | Payment forecast, budget and delivery on deferred periods checked |
| 5 | Co-optimizing campaigns | Values and purpose are agreed upon; general constraints and mutual influence are controlled. |

For stages 1–2 need meaningful checks: equal and inverse boundaries; narrow range; `M=0`; zero budget; supported policy of free impressions; necessary budget admission; unattainable due to targeting and frequencies; LP without a solution; permissible area on the right; disjointed permissible areas; draw CPM; maintaining the volume of the mode 2; units of regime loss 4; no mutation of inputs. Compare small random tasks to a complete brute, checking **limiting the outcome**, not just the presence of fields.

For models on logs, use time separation of training and validation, take into account censorship, and not equate the counterfactual result with the observed one. When all bets are changed, conventional replay with fixed competitors does not simulate their response.

The main metrics are: the percentage of false recommendations, the implementation of the minimum impressions, cost overruns and its value, total and individual losses of other campaigns, volume costs, p50/p95 calculation time and number of LP calls. For heuristics, additionally measure the difference with the best rate of full discrete brute force and the frequency of skipping existing solutions. The threshold of acceptable time should be chosen by the call location: campaign planning and processing of each request have different limitations.

## Initial implementation plan

The plan to implement the changes described above is to start with an extended API, a single measurement and a complete search of the final price domain. Leave the existing seasonal LP with the distribution meter; redesign the `_mode6_curve` over the common meter so that the budget and constraints coincide with the forecast. Then add adaptive search as an acceleration with an explicit indication of optimality limitations.

For online delivery, the next experiment is to choose a pacing with a seasonal plan, market price model and co-equilibrium to separate strategies with their own inputs, which will allow you to compare approaches on the same metrics without mixing model quality, search algorithm and payment rules.
