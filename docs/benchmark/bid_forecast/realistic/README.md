# Close CPMs and buyer capacity

The [report](delivery_comparison.md) compares search and delivery at closer CPMs and different buying capacities. The [baseline study](../delivery_comparison.md) is available separately. The new campaign can choose 200–1000 CPM. Regular competitors bid 260–950 CPM and high bidders can bid 1250–1600 CPM. These ranges are synthetic. Bid price and buying capacity vary independently, so a high bidder with a low quota can leave traffic for other buyers.

The 12 scenarios cover:

- Five competitors at 420–590 CPM whose combined quotas exceed eligible traffic.
- Three regular buyers whose combined quotas leave inventory available.
- A 1400 CPM competitor with enough quota for only part of the audience.
- A 1400 CPM competitor with enough quota for the entire audience.
- Two competitors at 1250 and 1600 CPM whose combined quota covers the entire audience.
- The new campaign as the highest-capacity buyer, with a budget of 6000 and competitors at 260–380 CPM.
- Several large buyers, including the new campaign with a budget of 5000 and competitors at 850 and 950 CPM.
- A single campaign, with zero competitors.
- Overlapping geographic and age targeting at 380–540 CPM.
- A 20% reduction in realized traffic.
- A 10%/90% seasonal traffic split.
- Fixed competitor commitments in LP mode 2.

Each scenario forecasts 10,000 requests over two hours. Moscow represents 60% of the forecast. Where age applies, young and older users are each 50%, independently of geography. The new campaign’s budget is 2400, 5000 or 6000, with a minimum of 1000, 2000 or 3000 impressions. A competitor’s maximum payment is its quota × CPM / 1000.

The exhaustive and adaptive searches use a 5 CPM grid, while legacy binary search uses a 0.01 CPM tolerance. Adaptive search has a 32-evaluation cap. `infeasible` certifies that the grid contains no feasible price. `search_exhausted` indicates an incomplete search. Replay uses the original study’s SDK filters and three delivery policies.

The baseline comparison changes prices, budgets and competitor composition together. The price curves isolate CPM by holding the rest of the selected scenario fixed. Total revenue includes payments at every campaign’s own CPM.

## Reproduction

```bash
PYTHONPATH=src MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/realistic_suite.py \
  --workers 4 \
  --output-dir docs/benchmark/bid_forecast/realistic

MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/plot_delivery.py \
  --input docs/benchmark/bid_forecast/realistic/delivery_comparison.json \
  --output docs/benchmark/bid_forecast/realistic/delivery_comparison.png

PYTHONPATH=src MPLCONFIGDIR=/tmp/auction-bid-matplotlib python benchmarks/bid_forecast/plot_price_curves.py \
  --input docs/benchmark/bid_forecast/realistic/delivery_comparison.json \
  --output-dir docs/benchmark/bid_forecast/realistic --workers 3 \
  --scenarios peers_cluster external_whale_limited we_are_large
```

The delivery benchmark defaults to seeds 0–99 for each combination. Use `--seeds` to select a different set. The curve runner reads the seeds from the delivery JSON and generates one request stream at a time. `budget_only` and `plan_capped` reuse counters when LP plans and effective quotas match, recalculating payments at each CPM. Pacing additionally requires equal CPMs.

The fraction of runs meeting `min_impressions` is reported with success counts and a 95% Wilson interval. The interval measures variability within this synthetic generator.

Use `realistic_suite.py --render-only` to regenerate the report from saved results and `--plot-only` on the price-curve command to redraw the charts. Full inputs and results are in [delivery JSON](delivery_comparison.json) and [price curves](price_curves.json). The baseline JSON is read only for comparison.

Every seed below the minimum contributes zero to the plotted impression count and both revenue metrics. The averages include these zeros. Raw payments and counts remain in the JSON alongside `chart_metrics`. The replay applies the budget during delivery.
