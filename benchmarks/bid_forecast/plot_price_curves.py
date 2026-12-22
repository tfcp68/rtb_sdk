"""Replay price sweeps and plot campaign impressions and platform revenue.

Each price is an independent counterfactual, with fixed competitor prices.
Uses the scenario definitions, seeds and parameters from the delivery report.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
import json
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from simulate_delivery import requests_for, simulate
from rtb_sdk.balancer.seasonal.bid_search import evaluate_bid, campaign_at_bid

SCENARIOS = ('control_free', 'many_competitors', 'narrow_targeting')
COLORS = ('#4c78a8', '#f28e2b', '#59a14f')
METRICS = (
    ('impressions', 'Selected campaign (ad_new) impressions', 'Impressions', 'price_impressions.png'),
    ('campaign_revenue', 'Publisher revenue from the selected campaign (ad_new)', 'Currency units', 'price_campaign_revenue.png'),
    ('total_revenue', 'Total publisher revenue from all campaigns', 'Currency units', 'price_total_revenue.png'),
)


def revenues(counts, params, bid):
    prices = {key: value['cpm'] for key, value in params['ads'].items()}
    prices[params['ad']['id']] = bid
    return sum(count * prices[key] / 1000 for key, count in counts.items())


def sweep_scenario(job):
    scenario, seeds = job
    params = scenario['params']
    # JSON serialization preserves dates as strings; restore for SDK filters.
    for key in ('period_start', 'period_end'):
        params['period'][key] = datetime.fromisoformat(params['period'][key])
    params['seasonal_context']['context'] = {
        int(hour): context for hour, context in params['seasonal_context']['context'].items()}
    lo, hi = scenario.get('curve_bounds', (1., 100.))
    step = scenario.get('curve_step', 5.)
    tick = params.get('bid_tick', 0.5)
    prices = {lo, hi}
    prices.update(lo + i * step for i in range(1, int((hi - lo) / step) + 1))
    if 'curve_bounds' not in scenario:
        prices = {1., 100., *map(float, range(5, 101, 5))}
    for campaign in params['ads'].values():
        prices.update(campaign['cpm'] + offset for offset in (-tick, 0, tick)
                      if lo <= campaign['cpm'] + offset <= hi)
    points = []
    for bid in sorted(prices):
        measured = evaluate_bid(params, bid)
        plan = measured['report']
        if plan is None:
            points.append({'bid': bid, 'status': measured['reason'], 'runs': []})
            continue
        points.append({
            'bid': bid, 'status': measured['reason'] or 'feasible', 'plan': plan,
            'forecast': {'impressions': measured['expected_impressions'],
                         'campaign_revenue': measured['expected_spend'],
                         'total_revenue': revenues(plan, params, bid)},
            'runs': [],
        })
    # Keep one request stream in memory even when the report has many seeds.
    for seed in seeds:
        requests = requests_for(scenario, seed)
        execution_cache = {}
        for point in points:
            if 'plan' not in point:
                continue
            bid = point['bid']
            plan = point['plan']
            selected_cap = min(campaign_at_bid(params, bid)['volume'], plan.get(params['ad']['id'], 0))
            # With plan_capped, auction weights and filters depend on the plan
            # and effective quotas. CPM changes payments, not the random draw.
            key = (tuple(sorted(plan.items())), selected_cap)
            if key not in execution_cache:
                execution_cache[key] = simulate(params, bid, plan, requests, seed, 'plan_capped')
            run = deepcopy(execution_cache[key])
            run['spend'] = run['impressions'] * bid / 1000
            budget = params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100)
            assert run['spend'] <= budget + 1e-9
            point['runs'].append({**run, 'campaign_revenue': run['spend'],
                                  'total_revenue': revenues(run['report'], params, bid)})
    print(f"Completed price sweep: {scenario['name']} ({len(points)} prices)", flush=True)
    return {'scenario': scenario['name'], 'points': points}


def qualify_curves(report, delivery):
    """Keep raw replay outcomes; score every failed-minimum seed as zero on charts."""
    scenarios = {s['name']: s for s in delivery['scenarios']}
    for curve in report['curves']:
        params = scenarios[curve['scenario']]['params']
        minimum = params['min_impressions']
        budget = params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100)
        curve['minimum_impressions'] = minimum
        curve['effective_budget'] = budget
        for point in curve['points']:
            forecast = point.get('forecast')
            eligible = (forecast is not None and point['status'] == 'feasible'
                        and forecast['impressions'] >= minimum
                        and forecast['campaign_revenue'] <= budget + 1e-9)
            point['chart_forecast'] = {key: forecast[key] if eligible else 0.
                                       for key, *_ in METRICS}
            point['forecast_chart_eligible'] = eligible
            for run in point['runs']:
                eligible = run['impressions'] >= minimum and run['spend'] <= budget + 1e-9
                run['chart_eligible'] = eligible
                run['chart_metrics'] = {key: run[key] if eligible else 0. for key, *_ in METRICS}
    report['chart_rule'] = ('Per seed: zero all three chart metrics if candidate impressions < minimum '
                            'or candidate spend > effective budget; average over all seeds, including zeros. '
                            'LP forecast is zero unless feasible. Raw counts and payments are preserved. '
                            'Zero total revenue denotes an unqualified run, not absence of competitor payments.')
    return report


def plot(report, output_dir):
    for metric, title, ylabel, filename in METRICS:
        fig, axis = plt.subplots(figsize=(12, 6))
        for index, curve in enumerate(report['curves']):
            color = plt.get_cmap('tab10')(index) if len(report['curves']) > 3 else COLORS[index]
            points = curve['points']
            bids = [point['bid'] for point in points]
            values = [[run['chart_metrics'][metric] for run in point['runs']]
                      or [0.] * len(report['seeds']) for point in points]
            averages = [mean(v) for v in values]
            label = (f"{curve['scenario']}: minimum {curve['minimum_impressions']}"
                     if 'counter_offer_bid' in curve else curve['scenario'])
            axis.plot(bids, averages, color=color, marker='.', label=label)
            axis.fill_between(bids, [min(v) for v in values], [max(v) for v in values], color=color, alpha=0.15)
            axis.plot(bids, [point['chart_forecast'][metric] for point in points], color=color, linestyle='--', alpha=0.7)
        for bid in sorted({c['counter_offer_bid'] for c in report['curves'] if 'counter_offer_bid' in c}):
            axis.axvline(bid, color='#777777', linestyle=':', label=f'Counteroffer: {bid:g} CPM')
        axis.set(xlabel='Selected campaign (ad_new) CPM', ylabel=ylabel, title=title)
        axis.set_title(title + '\nMetrics count only when the impression minimum is met', pad=32)
        axis.set_ylim(bottom=0)
        axis.text(0, 1.01, f"plan_capped; {len(report['seeds'])} seeds; solid: simulation, dashed: LP", transform=axis.transAxes, fontsize=9)
        axis.grid(alpha=0.2)
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / filename, dpi=160)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='delivery_comparison.json')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--scenarios', nargs='+', default=list(SCENARIOS))
    parser.add_argument('--plot-only', action='store_true', help='Reuse saved price_curves.json')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / 'price_curves.json'
    if args.plot_only:
        report = json.loads(path.read_text())
    else:
        delivery = json.loads(args.input.read_text())
        selected = {s['name']: s for s in delivery['scenarios']}
        jobs = [(selected[name], delivery['seeds']) for name in args.scenarios]
        if args.workers == 1:
            curves = list(map(sweep_scenario, jobs))
        else:
            with ProcessPoolExecutor(max_workers=args.workers) as executor:
                curves = list(executor.map(sweep_scenario, jobs))
        report = {'seeds': delivery['seeds'], 'policy': 'plan_capped', 'curves': curves,
                  'source_generated_at': delivery['generated_at'],
                  'payment_model': 'sum(served_impressions[campaign] * CPM[campaign] / 1000)'}
    delivery = json.loads(args.input.read_text())
    qualify_curves(report, delivery)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    plot(report, args.output_dir)


if __name__ == '__main__':
    main()
