"""Measure infeasible requests, midpoint counter offers and accepted-offer delivery."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

from compare_search import ad, base_params
from guide import scenario_description
from plot_price_curves import revenues, sweep_scenario, qualify_curves, plot as plot_curves
from simulate_delivery import requests_for, simulate, minimum_statistics
from rtb_sdk.balancer.seasonal import forecast_bid_detailed
from rtb_sdk.balancer.seasonal.balance import seasonal_balance_traffic
from rtb_sdk.balancer.seasonal.bid_search import seasonal_params

POLICIES = ('budget_only', 'plan_capped', 'seasonal_pacing')
CURVES = ('single_buyer', 'limited_competitor', 'budget_shortage')


def scenarios():
    def make(name, description, *, budget=4800., minimum=9000, competitors=None):
        params = base_params(min_bid=200., max_bid=1000., bid_tick=5.,
                             max_budget=budget, min_impressions=minimum,
                             ads=competitors or {}, current_report={})
        if params['ads']:
            params['current_report'] = seasonal_balance_traffic(params['ads'], seasonal_params(params))
        return dict(name=name, description=description, params=params,
                    traffic_ratio=1., actual_msk_share=0.6, user_count=10000,
                    curve_bounds=[200., 1000.], curve_step=200.)

    single = make('single_buyer', 'Unattainable initial target without competitors: 9000 impressions are required when predicting 6000 target queries.')
    limited = make('limited_competitor', 'CPM’s dear competitor 1400 with a 2400 quota leaves our campaign with predictive 3600 impressions, less than the initial minimum of 5000..',
                   minimum=5000, competitors={'large': ad('large', cpm=1400., volume=2400)})
    budget = make('budget_shortage', 'The 4000 minimum is unattainable due to the 600: budget, even with the 200 CPM, the cash quota is only 3000 impressions.',
                  budget=600., minimum=4000)
    shortage = deepcopy(single)
    shortage.update(name='traffic_shortage', traffic_ratio=0.8,
                    description='Same counterfer as no competitors, but actual flow on the 20% is below forecast.10%. stock adequacy check')
    shift = deepcopy(single)
    shift.update(name='targeting_shift', actual_msk_share=0.45,
                 description='The same counter-offer, but the share of target Moscow in the stream falls from the forecast 60% to 45%. Audience Error Check.')
    blocked = make('blocked', 'Failure control: CPM competitor 1400 with a 6500 quota occupies the entire forecast target audience.',
                   competitors={'large': ad('large', cpm=1400., volume=6500)})
    return [single, limited, budget, shortage, shift, blocked]


def accepted_scenario(scenario, forecast):
    """Accept this exact offer, preserving its price, budget and measured plan."""
    if forecast['status'] != 'counter_offer':
        raise ValueError('Only a measured counter offer can be accepted.')
    accepted = deepcopy(scenario)
    accepted['original_min_impressions'] = scenario['params']['min_impressions']
    accepted['counter_offer_bid'] = forecast['recommended_bid']
    accepted['params']['min_impressions'] = forecast['guaranteed_impressions']
    return accepted


def replay_job(job):
    scenario, forecast, seed, policy = job
    p = scenario['params']
    bid = forecast['recommended_bid']
    result = simulate(p, bid, forecast['report'], requests_for(scenario, seed), seed, policy)
    return {**result, 'campaign_revenue': result['spend'],
            'total_revenue': revenues(result['report'], p, bid),
            'original_minimum_met': result['impressions'] >= scenario['original_min_impressions']}


def summarize(runs, forecast):
    actual = [r['impressions'] for r in runs]
    return dict(mean_impressions=mean(actual), min_impressions=min(actual), max_impressions=max(actual),
                mean_spend=mean(r['spend'] for r in runs),
                mean_total_revenue=mean(r['total_revenue'] for r in runs),
                signed_error=mean(actual) - forecast['expected_impressions'],
                absolute_error=mean(abs(v - forecast['expected_impressions']) for v in actual),
                mean_total_cannibalization=mean(r['total_cannibalization'] for r in runs),
                original_minimum_met_fraction=mean(r['original_minimum_met'] for r in runs),
                **minimum_statistics(runs))


def sweep_offers(accepted, seeds, executor=None, batch_size=10):
    # Split seeds too: a sweep with many distinct LP plans should not leave
    # the other workers idle behind one long scenario.
    jobs = [(deepcopy(s), seeds[start:start + batch_size])
            for s in accepted if s['name'] in CURVES
            for start in range(0, len(seeds), batch_size)]
    curves = {}
    for piece in executor.map(sweep_scenario, jobs) if executor else map(sweep_scenario, jobs):
        name = piece['scenario']
        if name not in curves:
            curves[name] = piece
            continue
        for target, source in zip(curves[name]['points'], piece['points'], strict=True):
            assert target['bid'] == source['bid']
            target['runs'].extend(source['runs'])
    return list(curves.values())


def run(seeds, scenario_list=None, executor=None, on_progress=None, resume_report=None):
    if not seeds:
        raise ValueError('At least one seed is required.')
    report = dict(suite='bid_forecast_counter_offer', generated_at=datetime.now(timezone.utc).isoformat(),
                  seeds=seeds, scenarios=[], accepted_scenarios=[], results=[],
                  payment_model='sum(served_impressions[campaign] * CPM[campaign] / 1000)',
                  note='Synthetic replay; same streams per method/policy. Offers use forecast inputs only.')
    if resume_report is not None:
        if resume_report['suite'] != report['suite'] or resume_report['seeds'] != seeds:
            raise ValueError('Resume requires the same suite and seeds.')
        report = deepcopy(resume_report)
    completed = {s['name']: s for s in report['scenarios']}
    for scenario in scenarios() if scenario_list is None else scenario_list:
        if scenario['name'] in completed:
            if json.dumps(scenario, sort_keys=True, default=str) != json.dumps(completed[scenario['name']], sort_keys=True, default=str):
                raise ValueError(f"Cannot resume changed scenario: {scenario['name']}")
            continue
        before = deepcopy(scenario)
        p = scenario['params']
        forecasts = {}
        for method, options in (
            ('without_offer', {}),
            ('grid', {'allow_counter_offer': True}),
            ('adaptive_full', {'allow_counter_offer': True, 'search_method': 'adaptive_grid'}),
            ('adaptive_32', {'allow_counter_offer': True, 'search_method': 'adaptive_grid', 'max_evaluations': 32}),
        ):
            started = perf_counter()
            forecasts[method] = {**forecast_bid_detailed({**p, **options}),
                                 'forecast_seconds': perf_counter() - started}
        original = forecasts['without_offer']
        if original['status'] != 'infeasible':
            raise ValueError(f"{scenario['name']}: expected a proven infeasible original request")
        cache = {}
        for method, f in forecasts.items():
            common = dict(scenario=scenario['name'], method=method, forecast=f,
                          original_forecast=original,
                          original_min_impressions=p['min_impressions'])
            if f['status'] != 'counter_offer':
                report['results'].append({**common, 'policy': None, 'runs': [], 'summary': None})
                continue
            accepted = accepted_scenario(scenario, f)
            if method == 'grid':
                report['accepted_scenarios'].append(accepted)
            for policy in POLICIES:
                key = (f['recommended_bid'], f['guaranteed_impressions'], tuple(sorted(f['report'].items())), policy)
                if key not in cache:
                    jobs = [(accepted, f, seed, policy) for seed in seeds]
                    cache[key] = list(executor.map(replay_job, jobs) if executor else map(replay_job, jobs))
                runs = deepcopy(cache[key])
                report['results'].append({**common, 'policy': policy, 'accepted_params': accepted['params'],
                                          'execution_plan': f['report'], 'runs': runs, 'summary': summarize(runs, f)})
        assert scenario == before
        report['scenarios'].append(scenario)
        if on_progress:
            on_progress(report)
        print(f"Completed counter offer: {scenario['name']}", flush=True)
    return report


def success_text(summary):
    lo, hi = summary['minimum_met_wilson_95']
    return (f"{summary['minimum_met_fraction']:.0%} ({summary['minimum_met_count']}/{summary['run_count']}); "
            f"{lo:.1%}–{hi:.1%}")


def markdown(report):
    lines = ['<a id="top"></a>', '', '# Counteroffers for infeasible impression minimums', '',
             '## Experimental setup', '',
             'Each original request is infeasible on the 200–1000 CPM grid at 5 CPM increments. The benchmark first runs '
             'without counteroffers, then repeats the request with `allow_counter_offer=True`. The offer uses the '
             'midpoint of 600 CPM and sets the minimum to `floor(forecast × 0.9)`. Both are fixed before replay.', '',
             'Accepting the offer changes only `min_impressions`. The price, budget, competitors and measured LP plan '
             'carry over without another bid search. Pacing uses the accepted minimum. Each seed reuses the same '
             'requests and winner-selection randomness.', '',
             f"Synthetic period: two hours 01.01.2024 UTC; **{len(report['seeds'])} seeds**. "
             'The study tests the model and execution on synthetic traffic.', '',
             '## Contents', '',
             '- [Counteroffers for the original requests](#offers)',
             '- [Conclusions](#conclusions)',
             '- [Algorithms, delivery constraints and scenarios](#guide)',
             '- [Delivery and total revenue](#delivery)',
             '- [Search cost and completeness](#search)',
             '- [Charts and full results](#materials)', '',
             '<a id="offers"></a>', '', '## Counteroffers for the original requests', '',
             'This table uses exhaustive grid search. Forecast impressions and expected spend are evaluated at the offer '
             'CPM. The offered minimum applies the safety margin to those impressions.', '',
             '| Scenario | Original minimum | Disabled | Enabled | CPM | Forecast | Offered minimum | Margin (impressions) | Expected spend / budget |',
             '| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |']
    grid = {r['scenario']: r for r in report['results'] if r['method'] == 'grid' and r['policy'] in ('plan_capped', None)}
    for scenario in report['scenarios']:
        name, p = scenario['name'], scenario['params']
        f = grid[name]['forecast']
        values = (f"{f['recommended_bid']:g} | {f['expected_impressions']} | {f['guaranteed_impressions']} | "
                  f"{f['expected_impressions'] - f['guaranteed_impressions']} | {f['expected_spend']:.2f} / {p['max_budget']:g}"
                  if f['status'] == 'counter_offer' else '— | — | — | — | —')
        lines.append(f"| [{name}](#scenario-{name}) | {p['min_impressions']} | {grid[name]['original_forecast']['status']} | {f['status']} | {values} |")
    lines += ['', '<a id="conclusions"></a>', '', '## Meeting the offered minimum', '',
              'The Wilson interval describes the share of replays meeting the offered minimum in this generator. The '
              'original target is tracked separately.', '',
              '| Scenario | Offer met with plan_capped | Offer met with pacing | Original minimum met with plan_capped |',
              '| --- | --- | --- | ---: |']
    for name, row in grid.items():
        if not row['summary']:
            continue
        paced = next(r for r in report['results'] if r['scenario'] == name and r['method'] == 'grid' and r['policy'] == 'seasonal_pacing')
        lines.append(f"| [{name}](#scenario-{name}) | {success_text(row['summary'])} | {success_text(paced['summary'])} | {row['summary']['original_minimum_met_fraction']:.0%} |")
    failed = [name for name, r in grid.items() if r['summary'] and r['summary']['minimum_met_fraction'] < 1]
    lines += ['', f"The offered minimum was missed in at least one plan_capped replay in {len(failed)} scenarios: "
              + (', '.join(f'`{n}`' for n in failed) or 'none') + '.', '',
              'The 10% margin can be exhausted by errors in traffic volume or audience composition. When a higher bidder '
              'fills the audience, there may be no positive-volume offer. A dash indicates results for an offer that '
              'could not be made.', '',
              'When grid and adaptive_full produce the same price, minimum and plan, the benchmark reuses the same replay '
              'results.', '']
    for name, row in grid.items():
        best, offer = row['original_forecast']['best_effort'], row['forecast']
        if row['summary'] and best and best['expected_impressions'] > offer['expected_impressions']:
            lines += [f"In `{name}`, the midpoint forecasts {offer['expected_impressions']} impressions at "
                      f"CPM {offer['recommended_bid']:g}. Another evaluated price forecasts "
                      f"{best['expected_impressions']} impressions at CPM {best['bid']:g}. "
                      'The first counteroffer policy uses the midpoint CPM.', '']
    lines += [
              '<a id="guide"></a>', '', '## Algorithms, delivery constraints and scenarios', '',
              '| Algorithm | Description |', '| --- | --- |',
              '| without_offer | Exhaustive grid search with counteroffers disabled. |',
              '| grid | Exhaustive grid search with an evaluated midpoint offer after proven infeasibility. |',
              '| adaptive_full | Adaptive search capped at 10,000 evaluations. It can cover the grid and produce the same offer. |',
              '| adaptive_32 | Limit 32: Untested prices give search_exhausted, the counteroffer is not returned. |', '',
              '| Delivery policy | Description |', '| --- | --- |',
              '| budget_only | New campaign cash quota, initial competitor quotas; constant weights LP. |',
              '| plan_capped | In addition, each campaign is limited to its final LP plan. |',
              '| seasonal_pacing | Plan and budget limits, seasonal ceiling and weight adjustments every 100 request; price fixed. |', '',
              'SDK filters check activity, dates, targeting, frequency and minimum spacing. Every scenario uses LP mode '
              '1, which permits reallocation of competitors, and has no per-user caps. The LP maximizes revenue for a '
              'fixed CPM. The counteroffer midpoint is a pricing rule.', '']
    for scenario in report['scenarios']:
        lines += [f'<a id="scenario-{scenario["name"]}"></a>', '', f'### `{scenario["name"]}`', '',
                  scenario_description(scenario), '', '[↑ Back to contents](#top)', '']
    lines += ['<a id="delivery"></a>', '', '## Delivery and total revenue after acceptance', '',
              'The table includes results for every seed, including runs that miss the minimum. Min–max is the observed '
              'range. Total revenue sums impressions × CPM / 1000 across campaigns. Competitor losses sum positive '
              'shortfalls from current_report.', '',
              '| Scenario | Algorithm | Delivery policy | CPM | Forecast | Offered minimum | Actual mean | Min–max | Offer met (successes/runs), 95% CI | Original minimum | New campaign spend | Total revenue | Competitor losses |',
              '| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: |']
    for row in report['results']:
        f, s = row['forecast'], row['summary']
        prefix = f"| [{row['scenario']}](#scenario-{row['scenario']}) | {row['method']} | {row['policy'] or '—'} |"
        if s:
            lines.append(f"{prefix} {f['recommended_bid']:g} | {f['expected_impressions']} | {f['guaranteed_impressions']} | "
                         f"{s['mean_impressions']:.1f} | {s['min_impressions']}–{s['max_impressions']} | {success_text(s)} | "
                         f"{s['original_minimum_met_fraction']:.0%} | {s['mean_spend']:.2f} | {s['mean_total_revenue']:.2f} | {s['mean_total_cannibalization']:.1f} |")
        else:
            lines.append(f"{prefix} — | — | — | — | — | {f['status']} | — | — | — | — |")
    lines += ['', '<a id="search"></a>', '', '## Search cost and completeness', '',
              'Timing is measured once for each algorithm and scenario. Evaluations are calls to the price evaluator and '
              'include the midpoint if it had not been checked. For counteroffers, grid optimality refers to the proof of '
              'infeasibility for the original request. The binding constraints here are targeted inventory, the budget '
              'cap or higher-priced demand.', '',
              '| Scenario | Algorithm | Status | Evaluations | Grid optimality | Time (ms) |',
              '| --- | --- | --- | ---: | --- | ---: |']
    for row in report['results']:
        if row['policy'] not in (None, 'plan_capped'):
            continue
        f = row['forecast']
        lines.append(f"| [{row['scenario']}](#scenario-{row['scenario']}) | {row['method']} | {f['status']} | "
                     f"{f['search']['evaluations']} | {f['search']['optimality']} | {f['forecast_seconds'] * 1000:.2f} |")
    lines += ['', '<a id="materials"></a>', '', '## Additional materials', '',
              '[Full scenarios, forecasts and replay results](delivery_comparison.json).', '',
              '![Forecast and simulated delivery](delivery_comparison.png)', '',
              '### Impressions and revenue across CPMs after acceptance', '',
              'For single_buyer, limited_competitor and budget_shortage, each price is replayed with the offered minimum '
              'and the same budget and competition. The sweep checks 200 to 1000 CPM in 200 CPM increments and includes '
              'ticks near in-range competitor prices. Each point recomputes the LP and plan_capped replay. The vertical '
              'line marks the accepted offer of 600 CPM.', '',
              'A seed that misses the agreed minimum contributes zero impressions and revenue to the charts. A price that '
              'fails the LP requirements also contributes zero on the LP line. Raw payments remain in JSON. Solid lines '
              'show the replay mean, dashed lines show the LP forecast, and shaded regions show the replay range.', '',
              '![Impressions by CPM](price_impressions.png)', '',
              '![New campaign revenue by CPM](price_campaign_revenue.png)', '',
              '![Total revenue by CPM](price_total_revenue.png)', '',
              '[Price curves and raw results](price_curves.json).', '',
              'Traffic streams are synthetic and independent. The study does not model competitor responses, external '
              'auctions or publisher costs. Wilson intervals describe sampling variation under the generator.', '',
              '[↑ Back to contents](#top)', '']
    return '\n'.join(line.rstrip() for line in lines)


def plot_delivery(report, destination):
    import matplotlib.pyplot as plt
    rows = [r for r in report['results'] if r['method'] == 'grid' and r['policy'] == 'plan_capped']
    fig, axis = plt.subplots(figsize=(13, 8))
    for i, row in enumerate(rows):
        f, s = row['forecast'], row['summary']
        axis.barh(i - 0.25, f['expected_impressions'], height=0.23, color='#4c78a8', label='LP forecast' if i == 0 else None)
        axis.barh(i, s['mean_impressions'], height=0.23, color='#f28e2b',
                  xerr=[[s['mean_impressions'] - s['min_impressions']], [s['max_impressions'] - s['mean_impressions']]],
                  capsize=3, label='plan_capped: mean, min–max' if i == 0 else None)
        paced = next(r['summary'] for r in report['results'] if r['method'] == 'grid'
                     and r['scenario'] == row['scenario'] and r['policy'] == 'seasonal_pacing')
        axis.barh(i + 0.25, paced['mean_impressions'], height=0.23, color='#76b7b2',
                  xerr=[[paced['mean_impressions'] - paced['min_impressions']],
                        [paced['max_impressions'] - paced['mean_impressions']]], capsize=3,
                  label='pacing: mean, min–max' if i == 0 else None)
        axis.scatter(f['guaranteed_impressions'], i, color='#59a14f', marker='D', s=55, zorder=5,
                     label='Counteroffer minimum' if i == 0 else None)
        axis.scatter(row['original_min_impressions'], i, color='#e15759', marker='x', s=70, zorder=5,
                     label='Original minimum' if i == 0 else None)
    axis.set_yticks(range(len(rows)), [r['scenario'] for r in rows])
    axis.invert_yaxis()
    axis.set(xlabel='ad_new impressions', title=f"Accepted counteroffer at 600 CPM: {len(report['seeds'])} seeds")
    axis.grid(axis='x', alpha=0.2)
    axis.legend(loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(destination, dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, nargs='+', default=list(range(100)))
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--output-dir', type=Path, default=Path('docs/benchmark/bid_forecast/counter_offer'))
    parser.add_argument('--render-only', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Reuse completed scenarios with matching inputs and seeds')
    args = parser.parse_args()
    if args.workers < 1 or len(args.seeds) != len(set(args.seeds)):
        parser.error('workers must be positive and seeds must be distinct')
    args.output_dir.mkdir(parents=True, exist_ok=True)

    def save(report):
        for name, content in (
            ('delivery_comparison.json', json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n'),
            ('delivery_comparison.md', markdown(report)),
        ):
            destination = args.output_dir / name
            temporary = destination.with_suffix(destination.suffix + '.tmp')
            temporary.write_text(content)
            temporary.replace(destination)

    if args.render_only:
        report = json.loads((args.output_dir / 'delivery_comparison.json').read_text())
        save(report)
        curves = json.loads((args.output_dir / 'price_curves.json').read_text())
    else:
        existing = (json.loads((args.output_dir / 'delivery_comparison.json').read_text())
                    if args.resume else None)
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            report = run(args.seeds, executor=executor, on_progress=save, resume_report=existing)
            # Sweep needs JSON datetime/hour-key representation, as in the main benchmark.
            accepted = json.loads(json.dumps(report['accepted_scenarios'], default=str))
            curves = dict(seeds=args.seeds, policy='plan_capped',
                          source_generated_at=report['generated_at'],
                          curves=sweep_offers(accepted, args.seeds, executor))
            qualify_curves(curves, {'scenarios': accepted})
            for curve in curves['curves']:
                scenario = next(s for s in accepted if s['name'] == curve['scenario'])
                curve.update(original_min_impressions=scenario['original_min_impressions'],
                             counter_offer_bid=scenario['counter_offer_bid'])
            (args.output_dir / 'price_curves.json').write_text(json.dumps(curves, ensure_ascii=False, indent=2) + '\n')
    plot_delivery(report, args.output_dir / 'delivery_comparison.png')
    plot_curves(curves, args.output_dir)


if __name__ == '__main__':
    main()
