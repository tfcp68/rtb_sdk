"""Compare legacy/fixed forecasts with SDK-filtered synthetic request replay.

Run with PYTHONPATH=src; writes JSON and a Markdown table to --output-dir.
Prices are CPM paid per served impression. This is internal plan execution,
not an external exchange simulator or historical causal evaluation.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta, datetime, timezone
import json
from pathlib import Path
import random
from statistics import mean, NormalDist
from time import perf_counter

from compare_search import base_params, ad, cases
from guide import legend
from legacy_forecast import forecast_bid as legacy_forecast_bid
from rtb_sdk.balancer.seasonal import (
    forecast_bid_detailed, SeasonalPacingController, seasonal_progress,
)
from rtb_sdk.balancer.seasonal.bid_search import campaign_at_bid, evaluate_bid, seasonal_params
from rtb_sdk.balancer.functions.auction import auction
from rtb_sdk.balancer.utils.report import convert_report_to_auction_data
from rtb_sdk.auction.simulation.driver.builder import create_mock_driver
from rtb_sdk.auction.simulation.driver.driver import (
    get_ad_timestamps, get_user_ad_timestamps, get_user_ad_show_times, update_statistics,
)
from rtb_sdk.auction.simulation.filters.active_filter import filter_by_active
from rtb_sdk.auction.simulation.filters.frequency_filter import filter_by_ad_frequency
from rtb_sdk.auction.simulation.filters.user_frequency_filter import filter_by_user_frequency
from rtb_sdk.auction.simulation.filters.min_interval_filter import filter_by_min_interval
from rtb_sdk.auction.simulation.filters.match_filter import filter_by_precise_match
from rtb_sdk.constants import AuctionType
from rtb_sdk.helpers import (
    create_ad, create_ads_dict, create_frequency_limits, create_request,
    create_request_tags, create_target_vector, get_ads_dict,
)


def scenarios() -> list[dict]:
    result = []
    for name, params, _ in cases():
        if name == 'reversed_bounds':
            continue
        params['bid_tick'] = 0.5
        result.append({'name': name, 'params': params, 'traffic_ratio': 1.,
                       'actual_msk_share': 0.6, 'user_count': 10000})
    for name, ratio, share in [('traffic_shortage', 0.6, 0.6), ('targeting_shift', 1., 0.3)]:
        result.append({'name': name, 'params': base_params(min_bid=10., max_bid=10.),
                       'traffic_ratio': ratio, 'actual_msk_share': share, 'user_count': 10000})
    params = base_params(min_bid=10., max_bid=10.)
    params['vocabs']['age'] = ['age:young', 'age:older']
    params['tag_probabilities'].update({'age:young': 0.5, 'age:older': 0.5})
    params['ad']['targets']['value']['age'] = ['young']
    params['ads']['ad_comp']['targets']['value'] = {'age': ['young']}
    result.append({'name': 'overlapping_targeting', 'params': params, 'traffic_ratio': 1.,
                   'actual_msk_share': 0.6, 'user_count': 10000})
    result.append({'name': 'adaptive_threshold', 'params': base_params(
        ads={'ad_comp': ad('ad_comp', volume=10000, cpm=60.)}, bid_tick=0.5),
        'traffic_ratio': 1., 'actual_msk_share': 0.6, 'user_count': 10000})
    params = base_params(min_bid=10., max_bid=10., bid_tick=0.5)
    params['seasonal_context']['context'][0]['weight'] = 0.1
    params['seasonal_context']['context'][1]['weight'] = 0.9
    result.append({'name': 'seasonal_peak', 'params': params, 'traffic_ratio': 1.,
                   'actual_msk_share': 0.6, 'user_count': 10000, 'actual_first_hour_share': 0.1})
    for name in ('single_campaign', 'many_competitors', 'broad_targeting', 'narrow_targeting'):
        params = base_params(bid_tick=0.5)
        if name == 'single_campaign':
            params.update(ads={}, current_report={})
        elif name == 'many_competitors':
            params['ads'] = {f'ad_comp_{i}': ad(f'ad_comp_{i}', volume=2000, cpm=price)
                             for i, price in enumerate((5., 15., 30., 60., 90.), 1)}
            params['current_report'] = {key: 1000 for key in params['ads']}
        elif name == 'broad_targeting':
            params['ad']['targets']['value'] = {}
        else:
            params['vocabs']['age'] = ['age:young', 'age:older']
            params['tag_probabilities'].update({'age:young': 0.5, 'age:older': 0.5})
            params['ad']['targets']['value'] = {'geo': ['spb'], 'age': ['young']}
            params['ads']['ad_comp']['targets']['value'] = {}
        result.append({'name': name, 'params': params, 'traffic_ratio': 1.,
                       'actual_msk_share': 0.6, 'user_count': 10000})
    return result


def requests_for(scenario: dict, seed: int) -> list[dict]:
    rng = random.Random(seed)
    params = scenario['params']
    count = round(params['total_traffic_volume'] * scenario['traffic_ratio'])
    start = params['period']['period_start']
    duration = (params['period']['period_end'] - start).total_seconds()
    requests = []
    for i in range(count):
        geo = 'msk' if rng.random() < scenario['actual_msk_share'] else 'spb'
        tags = {'geo': f'geo:{geo}'}
        if 'age' in params['vocabs']:
            tags['age'] = 'age:young' if rng.random() < 0.5 else 'age:older'
        fraction = (i + 0.5) / count
        first_share = scenario.get('actual_first_hour_share', 0.5)
        time_fraction = (0.5 * fraction / first_share if fraction < first_share
                         else 0.5 + 0.5 * (fraction - first_share) / (1 - first_share))
        requests.append(create_request(
            id=str(i), user_id=str(rng.randrange(scenario['user_count'])),
            date=start + timedelta(seconds=duration * time_fraction),
            tags=create_request_tags(tags),
        ))
    return requests


def prepared_ads(params: dict, bid: float) -> dict:
    raw = {**params.get('ads', {}), params['ad']['id']: campaign_at_bid(params, bid)}
    return {
        key: create_ad(
            id=key, targets=create_target_vector(value.get('targets', {}).get('value', {})),
            cpm=value['cpm'], volume=value.get('volume', 0), active=value.get('active', True),
            start_date=value.get('start_date', params['period']['period_start']),
            end_date=value.get('end_date', params['period']['period_end']),
            ad_frequency_limit=frequency(value.get('ad_frequency_limit', {})),
            user_frequency_limit=frequency(value.get('user_frequency_limit', {})),
        ) for key, value in raw.items()
    }


def frequency(limits: dict) -> dict:
    value = limits.get('value', {})
    return create_frequency_limits(ten_minutes=value.get('t', 0), hour=value.get('h', 0),
                                   day=value.get('d', 0), week=value.get('w', 0),
                                   month=value.get('m', 0), min_interval=value.get('min_interval', 0))


def simulate(params: dict, bid: float, plan: dict, requests: list[dict], seed: int, policy: str) -> dict:
    ads = prepared_ads(params, bid)
    caps = {key: value['volume'] if value['volume'] > 0 else len(requests) for key, value in ads.items()}
    # A zero monetary quota is zero, unlike the generic unlimited volume sentinel.
    caps[params['ad']['id']] = campaign_at_bid(params, bid)['volume']
    if policy in ('plan_capped', 'seasonal_pacing'):
        caps = {key: min(cap, plan.get(key, 0)) for key, cap in caps.items()}
    driver = create_mock_driver(create_ads_dict(ads), create_target_vector())
    data = convert_report_to_auction_data(ads, plan, seasonal_params(params))
    counts = dict.fromkeys(ads, 0)
    selected = params['ad']['id']
    controller = SeasonalPacingController(
        budget=params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100),
        minimum=params['min_impressions'], planned_impressions=plan.get(selected, 0),
        initial_bid=bid, min_bid=params['min_bid'], max_bid=params['max_bid'],
    ) if policy == 'seasonal_pacing' else None
    multiplier = 1.
    statuses = {}

    random_state = random.getstate()
    random.seed(seed + 100000)
    try:
        for request_index, request in enumerate(requests):
            now, user = request['date'], request['user_id']
            eligible = {key: value for key, value in ads.items() if counts[key] < caps[key]}
            if controller:
                progress = seasonal_progress(params['period'], params['seasonal_context'], now)
                spend_now = counts[selected] * bid / 1000
                if request_index % 100 == 0:
                    decision = controller.update(progress=progress, impressions=counts[selected], spend=spend_now)
                    multiplier = decision.weight_multiplier
                    statuses[decision.status] = statuses.get(decision.status, 0) + 1
                if not controller.can_serve(progress=progress, impressions=counts[selected], spend=spend_now, bid=bid):
                    eligible.pop(selected, None)
                data['ads_distribution'][selected] = plan.get(selected, 0) * multiplier
            candidates = create_ads_dict(eligible)
            candidates = filter_by_active(candidates, now)
            candidates = filter_by_precise_match(request, candidates)
            candidates = filter_by_ad_frequency(candidates, get_ad_timestamps(driver), now)
            candidates = filter_by_user_frequency(candidates, get_user_ad_timestamps(driver, user), now)
            candidates = filter_by_min_interval(candidates, get_user_ad_show_times(driver, user), now)
            tags = {key: value.split(':', 1)[1] for key, value in request['tags']['value'].items()}
            winner = auction(get_ads_dict(candidates), {'request': tags, 'balancer_data': data})
            if winner:
                counts[winner['id']] += 1
                update_statistics(driver, request, AuctionType.PRECISE, winner['id'])
    finally:
        random.setstate(random_state)
    impressions = counts[params['ad']['id']]
    spend = impressions * bid / 1000
    budget = params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100)
    losses = sum(max(0, volume - counts.get(key, 0)) for key, volume in params.get('current_report', {}).items())
    assert spend <= budget + 1e-9
    assert sum(counts.values()) <= len(requests)
    if policy in ('plan_capped', 'seasonal_pacing'):
        assert all(count <= plan.get(key, 0) for key, count in counts.items())
    return {'seed': seed, 'impressions': impressions, 'spend': spend, 'report': counts,
            'minimum_met': impressions >= params['min_impressions'],
            'total_cannibalization': losses, 'requests': len(requests), 'pacing_statuses': statuses}


def _simulate_job(arguments):
    scenario, bid, plan, seed, policy = arguments
    return simulate(scenario['params'], bid, plan, requests_for(scenario, seed), seed, policy)


def minimum_statistics(runs):
    """Empirical minimum success rate and a two-sided 95% Wilson interval."""
    count = len(runs)
    successes = sum(run['minimum_met'] for run in runs)
    fraction = successes / count
    z = NormalDist().inv_cdf(0.975)
    denominator = 1 + z * z / count
    center = (fraction + z * z / (2 * count)) / denominator
    radius = z * (fraction * (1 - fraction) / count + z * z / (4 * count * count)) ** 0.5 / denominator
    return {
        'run_count': count, 'minimum_met_count': successes,
        'minimum_met_fraction': fraction,
        'minimum_met_wilson_95': [max(0., center - radius), min(1., center + radius)],
    }


def run(seeds: list[int], executor=None, on_progress=None, scenario_list=None) -> dict:
    rows = []
    completed = []
    for scenario in scenarios() if scenario_list is None else scenario_list:
        params = scenario['params']
        forecasts = {}
        before = deepcopy(params)
        started = perf_counter()
        old = legacy_forecast_bid(params)
        forecasts['legacy'] = {**old, 'status': 'legacy_unverified',
                               'forecast_seconds': perf_counter() - started}
        started = perf_counter()
        new = forecast_bid_detailed(params)
        forecasts['grid'] = {**new, 'forecast_seconds': perf_counter() - started}
        started = perf_counter()
        adaptive = forecast_bid_detailed({**params, 'search_method': 'adaptive_grid', 'max_evaluations': 32})
        forecasts['adaptive'] = {**adaptive, 'forecast_seconds': perf_counter() - started}
        assert params == before
        execution_cache = {}
        for method, forecast in forecasts.items():
            bid = forecast['recommended_bid']
            if bid is None:
                rows.append({'scenario': scenario['name'], 'method': method,
                             'forecast': forecast, 'policy': None, 'runs': [], 'summary': None})
                continue
            measured = evaluate_bid(params, bid)
            plan = measured['report']
            if plan is None:
                rows.append({'scenario': scenario['name'], 'method': method,
                             'forecast': forecast, 'policy': None, 'runs': [], 'summary': None})
                continue
            for policy in ('budget_only', 'plan_capped', 'seasonal_pacing'):
                # Outside pacing, CPM affects monetary quotas and payments only.
                # Equal plans and effective quotas produce the same random draws.
                request_count = round(params['total_traffic_volume'] * scenario['traffic_ratio'])
                selected_cap = min(campaign_at_bid(params, bid)['volume'], request_count)
                if policy in ('plan_capped', 'seasonal_pacing'):
                    selected_cap = min(selected_cap, plan.get(params['ad']['id'], 0))
                cache_key = (bid if policy == 'seasonal_pacing' else None,
                             tuple(sorted(plan.items())), selected_cap, policy)
                if cache_key not in execution_cache:
                    jobs = [(scenario, bid, plan, seed, policy) for seed in seeds]
                    execution_cache[cache_key] = list(executor.map(_simulate_job, jobs) if executor
                                                      else map(_simulate_job, jobs))
                runs = [{**result, 'spend': result['impressions'] * bid / 1000}
                        for result in execution_cache[cache_key]]
                budget = params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100)
                assert all(result['spend'] <= budget + 1e-9 for result in runs)
                actual = [run['impressions'] for run in runs]
                average = mean(actual)
                summary = {
                    'mean_impressions': average, 'min_impressions': min(actual), 'max_impressions': max(actual),
                    'mean_spend': mean(run['spend'] for run in runs),
                    'signed_error': average - forecast['expected_impressions'],
                    'absolute_error': mean(abs(value - forecast['expected_impressions']) for value in actual),
                    **minimum_statistics(runs),
                    'mean_total_cannibalization': mean(run['total_cannibalization'] for run in runs),
                }
                rows.append({'scenario': scenario['name'], 'method': method, 'policy': policy,
                             'forecast': forecast, 'execution_plan': plan, 'runs': runs, 'summary': summary})
        completed.append(scenario)
        if on_progress:
            on_progress(_report(seeds, completed, rows))
        print(f"Completed {scenario['name']}", flush=True)
    return _report(seeds, completed, rows)


def _report(seeds, completed, rows):
    return {'generated_at': datetime.now(timezone.utc).isoformat(),
            'seeds': seeds, 'scenarios': completed, 'results': rows,
            'payment_model': 'served_impressions * CPM / 1000',
            'note': 'Synthetic replay; same request stream per method and policy. Not historical data.'}


def search_comparison(report: dict) -> list[str]:
    lines = ['', '[↑ Back to contents](#top)', '', '<a id="search"></a>', '', '## Adaptive and exhaustive search', '',
             'The comparison uses the same grid in each scenario. Evaluation counts are calls to the candidate price '
             'evaluator. The reported time is one measurement of the complete forecast, including its hourly LPs.', '',
             '| Scenario | Status adaptive | Optimum | Measurements grid/adaptive | Time, ms grid/adaptive | Deviation CPM | Missed grid |',
             '| --- | --- | --- | ---: | ---: | ---: | --- |']
    for scenario in report['scenarios']:
        forecasts = {row['method']: row['forecast'] for row in report['results'] if row['scenario'] == scenario['name']}
        grid, adaptive = forecasts['grid'], forecasts['adaptive']
        delta = (abs(grid['recommended_bid'] - adaptive['recommended_bid'])
                 if grid['recommended_bid'] is not None and adaptive['recommended_bid'] is not None else None)
        missed = grid['status'] == 'feasible' and adaptive['status'] != 'feasible'
        lines.append(f"| [{scenario['name']}](#scenario-{scenario['name']}) | {adaptive['status']} | {adaptive['search']['optimality']} | "
                     f"{grid['search']['evaluations']} / {adaptive['search']['evaluations']} | "
                     f"{grid['forecast_seconds'] * 1000:.2f} / {adaptive['forecast_seconds'] * 1000:.2f} | "
                     f"{delta if delta is not None else '—'} | {'yes' if missed else 'none'} |")
    return lines


def markdown(report: dict) -> str:
    lines = [
        '<a id="top"></a>', '', '# Bid forecasts and simulated delivery', '',
        '## Experimental setup', '',
        'The benchmark compares CPM selection before launch and impression delivery after launch. Each result '
        'combines a scenario, a search algorithm and a delivery policy, replayed across multiple random seeds.', '',
        '1. **Scenario** sets traffic forecast, seasonal profile, tag probabilities, targeting, ',
        '   competitor campaigns, prices, budget, minimum impressions and LP mode. ',
        '   The replay can differ from the forecast in traffic or audience composition.',
        '2. **Algorithm** (legacy, grid, adaptive) receives predictive parameters and selects CPM. ',
        '   Impressions and costs are evaluated by the seasonal LP-model of traffic distribution. ',
        '   Future queries, their random outcomes and simulation results are not available to the algorithm.',
        '3. **Delivery policy** (budget_only, plan_capped, seasonal_pacing) ',
        '   delivery at a fixed price: cash quota, ceilings of the LP-plan, the pace of impressions. ',
        '   Requests go through the SDK filters, then balancer.auction selects the winner.',
        '4. **Seed** specifies random flow and winner selection. ',
        '   Every comparison inside a scenario uses the same requests and starting random state. ',
        '   Coinciding price, LP plan and restrictions use one cached result. ',
        '   These are not independent observations.', '',
        f"Launch date: {report.get('generated_at', 'preserved')}. Seeds: {', '.join(map(str, report['seeds']))}.", '',
        'The benchmark uses synthetic streams and does not train on historical data. Each delivered impression is '
        'charged at the winning campaign’s CPM. Total revenue sums those payments.', '',
        '**Contents**', '',
        '- [Algorithms, delivery constraints and scenarios](#guide)',
        '- [Scenario details](#scenarios)',
        '- [Delivery and total revenue](#delivery)',
        '- [Search cost and completeness](#search)',
        '- [Findings](#findings)',
        '- [Limitations](#limits)',
        '- [Charts and full results](#materials)', '',
        'The benchmark recomputes the delivery plan at every recommended price using the corrected evaluator. The '
        'legacy column retains the legacy bid and forecast, so a recorded forecast of zero can coexist with a '
        'nonzero replay plan at that price.', '',
        *legend(report['scenarios']),
        '<a id="delivery"></a>', '', '## Delivery', '',
        '| Scenario | Algorithm | Delivery policy | CPM | Impression Forecast | Simulation Average | Min–max | Expenditure forecast/fact | Minimum share | Rival losses, fact |',
        '| --- | --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: |',
    ]
    for row in report['results']:
        f, s = row['forecast'], row['summary']
        if s is None:
            lines.append(f"| [{row['scenario']}](#scenario-{row['scenario']}) | {row['method']} | — | — | — | — | — | — | {f['status']} | — |")
        else:
            lines.append(f"| [{row['scenario']}](#scenario-{row['scenario']}) | {row['method']} | {row['policy']} | {f['recommended_bid']:.3f} | "
                         f"{f['expected_impressions']} | {s['mean_impressions']:.1f} | {s['min_impressions']}–{s['max_impressions']} | "
                         f"{f['expected_spend']:.3f} / {s['mean_spend']:.3f} | {s['minimum_met_fraction']:.0%} | {s['mean_total_cannibalization']:.1f} |")
    lines.extend(search_comparison(report))
    lines.extend(['', 'Full parameters, results of each seed, errors and losses of competitors: [JSON](delivery_comparison.json)', '',
                  '[↑ Back to contents](#top)', '', '<a id="findings"></a>', '', '## What the comparison shows', '',
                  'The corrected search checks feasibility in the forecast model. Actual requests can still fall short when '
                  'the impression minimum is close to the forecast supply. A delivery margin and delivery controls address '
                  'this risk.', '',
                  'When targeting overlaps, aggregate auction weights `report / P(ad)` do not reserve particular LP segments. '
                  'A competitor may win traffic intended for a more narrowly targeted campaign. A global campaign cap still '
                  'allows a different traffic mix. Preserving the mix requires segment-level allocation or delivery control.', '',
                  'The concentrated_users case is excluded. Its forecast had a one-impression daily cap but lacked the '
                  '50-user population and activity history, with user_activity_ratio empty. Replay was capped at 50 '
                  'impressions while the LP treated requests as available. A fair comparison would estimate the '
                  'frequency-limited audience from separate history aligned with the SDK’s rolling daily cap.', '',
                  'Seasonal pacing can move delivery closer to the plan and can raise competitor losses under scarce '
                  'inventory. The report shows both. In equal_bounds with no competitors, the cumulative seasonal cap '
                  'slightly reduces delivery by limiting early impressions against the later plan.', '',
                  '[↑ Back to contents](#top)', '', '<a id="limits"></a>', '', '## Limitations', '',
                  'The simulation replays an internal LP plan. There are no historical logs, external auctions or strategic '
                  'competitor reactions. Geography and age are independent. Stress cases vary traffic or the target audience '
                  'share. The seasonal_peak case supplies 10% of requests in the first hour and 90% in the second. Other '
                  'cases use an even profile. Winner weights come from the aggregate plan and there are no per-user frequency '
                  'caps in the replayed cases.', '',
                  'The fraction of the minimum is an observation on the listed seeds, not an estimate with guaranteed accuracy.',
                  'No run should exceed the effective budget; this checks the script.', '',
                  '[↑ Back to contents](#top)', '', '<a id="materials"></a>', '', '## Additional materials', '',
                  'Full parameters and results: [JSON delivery ](delivery_comparison.json).', '',
                  '![Forecast and simulated delivery](delivery_comparison.png)', '',
                  '### Impressions and revenue by CPM', '',
                  'The sweep evaluates 1 CPM, 5–100 CPM in 5 CPM increments and additional ticks. The new campaign’s budget '
                  'is 100 and competitor prices and quotas are fixed. Every price recomputes the LP and replays plan_capped '
                  'on the same seeds. Solid lines show mean replay, dashed lines show LP forecasts and shaded bands show '
                  'observed ranges.', '',
                  'The colors of the scripts are the same on all three charts:', '',
                  'Blue: [control_free](#scenario-control_free) — ad_new and competitor to Moscow; competitor to CPM 10, quota 5000.]',
                  'Orange: [many_competitors](#scenario-many_competitors) — ad_new and five competitors to Moscow, CPM 5/15/30/60/90, quotas for 2000.]',
                  '- Green: [narrow_targeting](#scenario-narrow_targeting) — ad_new to St. Petersburg and young; competitor to CPM 10 for any tags, quota 5000.', '',
                  'Lines connect measured prices. Each seed below min_impressions contributes zero to all three chart '
                  'metrics. The LP line is zero if price or forecast delivery fails its constraints. The simulator enforces '
                  'the budget cap. Raw competitor payments and other counters are retained in JSON beside chart_metrics. Each '
                  'campaign pays impressions × its CPM / 1000. Total revenue sums all campaign payments, with publisher costs '
                  'excluded.', '',
                  '![Impressions by CPM](price_impressions.png)', '',
                  '![New campaign revenue by CPM](price_campaign_revenue.png)', '',
                  '![Total revenue by CPM](price_total_revenue.png)', '',
                  'Points, LP-plans and counters of each seed: [JSON price curves ](price_curves.json).', '',
                  '[↑ Back to contents](#top)', ''])
    return '\n'.join(line.rstrip() for line in lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, nargs='+', default=list(range(100)))
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=1, help='Independent seed workers (default: 1).')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')
    args.output_dir.mkdir(parents=True, exist_ok=True)

    def save(report):
        for name, content in [
            ('delivery_comparison.json', json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n'),
            ('delivery_comparison.md', markdown(report)),
        ]:
            destination = args.output_dir / name
            temporary = destination.with_suffix(destination.suffix + '.tmp')
            temporary.write_text(content)
            temporary.replace(destination)

    if args.workers == 1:
        run(args.seeds, on_progress=save)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            run(args.seeds, executor=executor, on_progress=save)



if __name__ == '__main__':
    main()
