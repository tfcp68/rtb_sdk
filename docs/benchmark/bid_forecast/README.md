# Bid forecast benchmark

Research prototypes for estimating campaign bid landscapes and market-price distributions. The implementations of Cui (2011) and Wang (2016) are exploratory and are not part of the production auction path.

## Findings and artifacts

- [Evaluation report](bid_forecast_report.md): problem setup and conclusions.
- [Method comparison](winning_price_distribution_methods.md): assumptions and model details.
- [`results/synthetic.md`](results/synthetic.md): deterministic synthetic comparison of both papers' methods.
- [`results/price/results.md`](results/price/results.md): price and win-probability evaluation across three seeds.
- [`results/stand_logs/results.md`](results/stand_logs/results.md): evaluation on closed-stand response logs. These logs do not contain valid market-price labels.
- `results/` also contains the JSON inputs and provenance for saved runs.

The synthetic data is illustrative; it is not a reproduction of the papers' original experiments. Stand responses (200/204) describe simulated seller feedback, not clearing prices. See each report for its scope and limitations.

## Reproducing runs

Run the prototype commands from the repository root; see [`benchmarks/bid_forecast_benchmark/README.md`](../../../benchmarks/bid_forecast_benchmark/README.md). Runners save results here by default. Keep each run in a separate output directory when a runner refuses to overwrite existing files.
# Bid search and delivery audit

The [delivery report](delivery_comparison.md) compares legacy, exhaustive grid and adaptive CPM search in 17 synthetic scenarios. The SDK supports the two grid methods as `discrete_grid` and `adaptive_grid`. Each chosen price is replayed with budget caps, LP plan caps or seasonal pacing. LP modes 1–4 control how the forecast handles competitor commitments and losses.

Related studies cover [close CPMs and buyer capacity](realistic/README.md) and [counteroffers for infeasible goals](counter_offer/README.md).

## Reproduce the delivery comparison

```bash
PYTHONPATH=src MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/simulate_delivery.py \
  --seeds 0 1 2 3 4 --workers 4 --output-dir docs/benchmark/bid_forecast

MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/plot_delivery.py \
  --input docs/benchmark/bid_forecast/delivery_comparison.json \
  --output docs/benchmark/bid_forecast/delivery_comparison.png
```

New runs use seeds 0–99 by default. The five seeds supplied above reproduce the saved baseline. `--workers` controls how many processes replay independent seeds, with identical counters in serial and parallel runs. JSON and Markdown are saved after each scenario. `budget_only` and `plan_capped` reuse counters when the LP plan and effective quotas agree, then compute spending at each price. Seasonal pacing additionally requires matching CPMs.

The [delivery JSON](delivery_comparison.json) contains inputs, forecasts and per-seed counters for free and fixed allocations, equal price bounds, infeasible goals, budget tolerance, traffic and geographic shifts, overlapping targeting, seasonal peaks and different competitor sets. The audit excludes `concentrated_users` because replay filters had access to the 50-user population and activity history while the forecast only received a one-impression daily cap. A comparable forecast would need historical reach estimates aligned with the SDK’s rolling daily window.

## Render price curves

```bash
PYTHONPATH=src MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/plot_price_curves.py \
  --input docs/benchmark/bid_forecast/delivery_comparison.json \
  --output-dir docs/benchmark/bid_forecast --workers 3
```

For `control_free`, `many_competitors` and `narrow_targeting`, the sweep varies only the new campaign’s CPM. Each point recalculates the LP and replays `plan_capped` delivery across the baseline’s five seeds. The [charts](delivery_comparison.md#materials) show impressions, new campaign revenue and total revenue. Campaigns pay their own CPM. The shaded band shows the minimum and maximum across seeds.

The [price curve JSON](price_curves.json) stores plans, counters and revenue. Use `--plot-only` to redraw the saved results. Any seed below the impression minimum contributes zero to all three chart metrics. Raw competitor payments remain available in JSON. The simulation enforces budget limits during delivery and models neither external second-price auctions nor publisher costs.

## Audit of the legacy SDK

The audit ran on 30 November 2026 using Python 3.12.7. It compares the [preserved legacy algorithm](../../../benchmarks/bid_forecast/legacy_forecast.py) with exhaustive search over a finite grid using the effective budget. See the [algorithm review](../../bid_forecast_algorithms.md), [complete inputs and results](search_comparison.json) and [audit runner](../../../benchmarks/bid_forecast/compare_search.py).

```bash
PYTHONPATH=src MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/compare_search.py \
  --output docs/benchmark/bid_forecast/search_comparison.json
```

The script checks the reference bids with assertions and propagates unexpected solver errors. It simulates two hours of synthetic traffic on 1 January 2024.

| Scenario | Legacy CPM | Legacy impressions | Grid CPM | Grid result |
| --- | ---: | ---: | ---: | --- |
| Free competitor reallocation | 1.00604 | 1000 | 1 | Feasible |
| Fixed competitor commitments | 1.00604 | 3000 | 1 | Feasible |
| Mode 3 | 1.00604 | 1000 | 1 | Feasible |
| Equal price bounds | 10 | 0 | 10 | 6000 impressions |
| Maximize against a competitor at 60 CPM | 1 | 0 | 100 | 1000 impressions |
| Disconnected regions with competitor loss cap | 33.32727 | 3000 | 1 | 1000 impressions, zero losses |
| Infeasible minimum of 9000 | 11.11111 | 0 | — | No solution on the grid |
| Reversed price bounds | 10 | 0 | — | Invalid input |
| Requires 10% budget tolerance | 10.9 | 0 | 10.5 | 1047 impressions, spend 10.9935 |

The control scenarios agree within the legacy precision of 0.01 CPM. Other differences come from endpoint handling, search direction, nonmonotone feasibility and budget caps. The reference checks every 0.5 CPM tick from `min_bid` and includes `max_bid`. Its optimality applies to that finite grid. The 9000-impression case is also infeasible over the continuous range because targeting leaves only 6000 requests.

The prototype covers all four modes, finite positive bids and one fixed seasonal configuration. It retains the policy of replacing `Ad.volume` with the budget-based cap. The mode 3 case is a smoke test with `min_vol=0`. These results demonstrate search defects within the model. `elapsed_seconds` covers both algorithms together.
