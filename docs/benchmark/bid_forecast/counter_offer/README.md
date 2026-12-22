# Counteroffers for infeasible impression minimums

The [report](delivery_comparison.md) compares an infeasible impression request with a midpoint CPM and a lower offered minimum. Replay tests that offered minimum and reports the original target separately. Accepted offers keep the same price, budget and LP allocation. Pacing uses the offered minimum as its target.

The six scenarios cover an uncontested campaign, a high bidder with a limited quota, insufficient budget, a 20% traffic decline, an audience shift and a competitor that exhausts eligible traffic. All original requests are infeasible on the grid. The offer is 600 CPM within the 200–1000 range, with a 10% haircut on forecast impressions. The saved run uses seeds 0–99.

## Reproduce or redraw

From the repository root with project dependencies and Matplotlib installed:

```bash
PYTHONPATH=src MPLCONFIGDIR=/tmp/auction-bid-matplotlib \
  python benchmarks/bid_forecast/counter_offer_suite.py --workers 3
```

The runner writes JSON, Markdown and four PNGs to this folder. For a smoke run, use `--seeds 0 1 2 --output-dir /tmp/counter-offer-smoke`. Use `--render-only` to redraw from saved results, or `--resume` to reuse completed scenarios with matching inputs and seeds.

The [delivery JSON](delivery_comparison.json) records original and accepted parameters, offers, plans, per-seed results and Wilson intervals. The [price curves](price_curves.json) retain raw payments separately from values plotted only when the offered minimum is reached.

The study compares exhaustive grid search with and without counteroffers, adaptive search with enough evaluations to cover the grid, and adaptive search capped at 32 evaluations. The capped search can return `search_exhausted`, which provides no proof of infeasibility and yields no offer. Identical accepted deals reuse the same replay. The 10% margin is a fixed policy whose sensitivity to forecast errors is measured here.
