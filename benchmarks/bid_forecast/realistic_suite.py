"""Separate bid-forecast study with CPM 200–1000 and asymmetric buying power."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from statistics import mean

from compare_search import ad, base_params
from guide import legend
from simulate_delivery import run, search_comparison, minimum_statistics
from rtb_sdk.balancer.seasonal.balance import seasonal_balance_traffic
from rtb_sdk.balancer.seasonal.bid_search import seasonal_params

CURVES = ('peers_cluster', 'external_whale_limited', 'we_are_large')


def scenarios():
    def make(name, description, competitors, *, budget=2400., minimum=1000, direction='minimize'):
        params = base_params(min_bid=200., max_bid=1000., bid_tick=5.,
                             max_budget=budget, min_impressions=minimum, bid_direction=direction,
                             ads={key: ad(key, cpm=price, volume=volume)
                                  for key, price, volume in competitors}, current_report={})
        return {'name': name, 'description': description, 'params': params,
                'traffic_ratio': 1., 'actual_msk_share': 0.6, 'user_count': 10000,
                'curve_bounds': [200., 1000.], 'curve_step': 50.}

    peers = [(f'peer_{i}', price, 1400) for i, price in enumerate((420., 460., 510., 550., 590.), 1)]
    result = [
        make('peers_cluster', 'Close prices: five competitors with CPM 420–590, quotas for 1400. Total demand for 7000 exceeds expected 6000 requests for Moscow; price threshold is checked among comparable buyers.', peers),
        make('no_large_player', 'No big buyer: three competitors with 300, 380 and 460 CPM and 1400. quotas, their combined 4200 quota leaves the new campaign\'s available traffic even at a lower price.', [('peer_1',300.,1400), ('peer_2',380.,1400), ('peer_3',460.,1400)]),
        make('external_whale_limited', 'One expensive competitor above our ceiling: CPM 1400, quota 2400. It can not be beaten by the price, but after its quota there is traffic; other competitors have CPM 450 and 550, quotas on 1800.', [('large',1400.,2400), ('peer_1',450.,1800), ('peer_2',550.,1800)]),
        make('external_whale_blocking', 'One expensive competitor absorbs the entire target audience: CPM 1400, quota 6500 expectedly 6000 The honest refusal of the recommendation in the range is checked. 200–1000.', [('large',1400.,6500), ('peer_1',450.,1400)]),
        make('several_external_large', 'Two expensive competitors above our ceiling: CPM 1250 and 1600, quotas for 3000. Jointly close the expected 6000 requests of Moscow; neither of them has a CPM equal to our maximum.', [('large_1',1250.,3000), ('large_2',1600.,3000), ('peer',500.,1400)]),
        make('we_are_large', 'The big buyer is our campaign: 6000, budget minimum 3000, maximizing CPM to 1000; competitors with 260, 320, 380 CPM and 1800. quotas have enough money for 6000 impressions at the top price.', [('peer_1',260.,1800), ('peer_2',320.,1800), ('peer_3',380.,1800)], budget=6000., minimum=3000, direction='maximize'),
        make('several_large_including_us', 'Several large buyers, including us: our 5000, budget minimum 2000, maximizing CPM; competitors with CPM 850 and 950 and quotas on 1800, another with CPM 350 and 1800. quota', [('large_1',850.,1800), ('large_2',950.,1800), ('peer',350.,1800)], budget=5000., minimum=2000, direction='maximize'),
        make('single_buyer', 'Sole Buyer: No Competitors Check 200 Lower Price with 2400 Budget and 1000. Minimum', []),
    ]
    mixed = make('mixed_targeting', 'Intersection of different audiences at close prices: our campaign for Moscow and young; competitors for Moscow, St. Petersburg, young in all cities and for the whole stream. Geography and age are independent.', [('msk',380.,1800), ('spb',420.,1400), ('young',480.,1800), ('broad',540.,2000)])
    p = mixed['params']
    p['vocabs']['age'] = ['age:young', 'age:older']
    p['tag_probabilities'].update({'age:young': 0.5, 'age:older': 0.5})
    p['ad']['targets']['value'] = {'geo': ['msk'], 'age': ['young']}
    p['ads']['spb']['targets']['value'] = {'geo': ['spb']}
    p['ads']['young']['targets']['value'] = {'age': ['young']}
    p['ads']['broad']['targets']['value'] = {}
    result.append(mixed)
    shortage = deepcopy(result[0])
    shortage.update(name='peers_traffic_shortage', traffic_ratio=0.8,
                    description='Reduction of actual traffic on 20% at close prices: 10 000 queries forecast, 8000 stream; five competitors with 420–590 CPM and 1400. quotas Check delivery sensitivity to moderate forecast error.')
    result.append(shortage)
    peak = deepcopy(result[0])
    peak.update(name='peers_seasonal_peak', actual_first_hour_share=0.1,
                description='Seasonal peak at close prices: forecast and flow are distributed by 10%/90% over two hours; five competitors with CPM 420–590, quotas over 1400. Check pacing under uneven demand.')
    peak['params']['seasonal_context']['context'][0]['weight'] = 0.1
    peak['params']['seasonal_context']['context'][1]['weight'] = 0.9
    result.append(peak)
    fixed = deepcopy(result[0])
    fixed.update(name='peers_fixed_volumes', description='Keeping the agreed volumes of competitors at close prices: the LP 2 mode captures the competitors’ plan, calculated without our campaign. With Moscow fully filled, there is no free space for a new campaign.')
    fixed['params']['mode'] = 2
    result.append(fixed)
    for scenario in result:
        p = scenario['params']
        # Reference volumes are an actual LP plan without the candidate campaign,
        # rather than arbitrary quotas. They use forecast inputs only.
        if p['ads']:
            p['current_report'] = seasonal_balance_traffic(p['ads'], seasonal_params(p))
        scenario['competitor_spend_caps'] = {key: value['volume'] * value['cpm'] / 1000
                                              for key, value in p['ads'].items()}
    return result


def minimum_result(row):
    stats = minimum_statistics(row['runs'])
    lo, hi = stats['minimum_met_wilson_95']
    return (f"{stats['minimum_met_fraction']:.0%} ({stats['minimum_met_count']}/{stats['run_count']}); "
            f"{lo:.1%}–{hi:.1%}")


def total_income(row, params):
    bid = row['forecast']['recommended_bid']
    prices = {key: value['cpm'] for key, value in params['ads'].items()}
    prices[params['ad']['id']] = bid
    return mean(sum(count * prices[key] / 1000 for key, count in run['report'].items()) for run in row['runs'])


def conclusions(report):
    """Derive algorithm and delivery conclusions from completed measurements."""
    indexed = {(r['scenario'], r['method'], r['policy']): r for r in report['results']}
    forecasts = {(r['scenario'], r['method']): r['forecast'] for r in report['results']}
    names = [s['name'] for s in report['scenarios']]
    feasible = [n for n in names if forecasts[n, 'grid']['status'] == 'feasible']
    equal = [n for n in feasible if forecasts[n, 'grid']['recommended_bid'] == forecasts[n, 'adaptive']['recommended_bid']]
    lines = ['<a id="conclusions"></a>', '', '## Conclusions: which algorithm to choose', '',
             f"In the completed scenarios, the adaptive matched the grid at the selected price in **{len(equal)} of {len(feasible)}** cases where the grid has found a solution. ",
             'This is the result of this set, not a guarantee of matching at other inputs. ',
             'As a search criterion, the admissibility, extremeness of CPM and the number of LP measurements are compared; ',
             'Delivery is compared separately under the same restrictions.', '',
             '| Conditions | Observation in the run | Practical choice |',
             '| --- | --- | --- |']
    endpoints = [n for n in feasible if forecasts[n,'grid']['search']['evaluations'] == 1]
    if endpoints:
        refs = ', '.join(f'[{n}](#scenario-{n})' for n in endpoints)
        lines.append(f'| Solution at the boundary of the range: {refs} | Grid and adaptive check one price and certify the same optimum. | Use grid for the same evaluation cost. |')
    thresholds = [n for n in feasible if forecasts[n,'grid']['search']['evaluations'] > forecasts[n,'adaptive']['search']['evaluations']]
    if thresholds:
        details = '; '.join(f"[{n}](#scenario-{n}): {forecasts[n,'grid']['search']['evaluations']} / {forecasts[n,'adaptive']['search']['evaluations']}" for n in thresholds)
        unresolved = sum(forecasts[n,'adaptive']['search']['optimality']=='unresolved' for n in thresholds)
        lines.append(f'| Price threshold among comparable buyers | Measurements grid/adaptive: {details}. Adaptive left optimality unresolved in {unresolved} of these cases. | adaptive, if saving LP calls is important and an incomplete warranty is permissible; grid, if you need a proven grid extreme. |')
    blocked = [n for n in names if forecasts[n,'grid']['status']=='infeasible']
    if blocked:
        details = '; '.join(f"[{n}](#scenario-{n}): grid {forecasts[n,'grid']['search']['evaluations']}, adaptive {forecasts[n,'adaptive']['search']['evaluations']}" for n in blocked)
        legacy_false = [n for n in blocked if forecasts[n,'legacy']['recommended_bid'] is not None]
        lines.append(f'| Traffic is occupied by more expensive buyers or fixed obligations | {details}. grid proves no allowable price; adaptive reports search_exhausted. legacy returns price without meeting target {len(legacy_false)} cases. | grid for final failure; adaptive is suitable as a limited stage followed by a full search. legacy is not suitable here as a source of confirmed recommendation. |')
    lines += ['', '** Binary Legacy is not the preferred common algorithm.** ',
              'It can choose a price slightly below the grid because it works with 0.01 CPM accuracy. ',
              'A grid/adaptive with a 5 CPM allowed, for example, can be priced immediately higher. ',
              'This difference in itself does not mean the best. ',
              'Search: valid price domains vary. If out-of-the-box prices are allowed by the product, ',
              'You need a separate run of the grid with a smaller pitch. ',
              'It doesn\'t have a reliable waiver contract.', '',
              '### Delivery Limitations: Separate Results', '',
              'Below is used only grid.Cages: average impressions / fraction of seeds with a performed minimum. ',
              'More impressions are not always more profitable: budget_only can spend more money and exceed ',
              'Pacing can redistribute traffic to the detriment of competitors.', '',
              '| Scenario | budget_only | plan_capped | seasonal_pacing | Rival Losses: plan/pacing | Income for all: plan/pacing |',
              '| --- | --- | --- | --- | --- | --- |']
    for n in ('peers_cluster','peers_traffic_shortage','peers_seasonal_peak','mixed_targeting'):
        rows = [indexed.get((n,'grid',policy)) for policy in ('budget_only','plan_capped','seasonal_pacing')]
        if not all(rows):
            continue
        cells = [f"{r['summary']['mean_impressions']:.1f} / {r['summary']['minimum_met_fraction']:.0%}" for r in rows]
        p = next(s['params'] for s in report['scenarios'] if s['name']==n)
        plan, paced = rows[1], rows[2]
        losses = f"{plan['summary']['mean_total_cannibalization']:.1f} / {paced['summary']['mean_total_cannibalization']:.1f}"
        income = f"{total_income(plan,p):.2f} / {total_income(paced,p):.2f}"
        lines.append(f"| [{n}](#scenario-{n}) | {' | '.join(cells)} | {losses} | {income} |")
    fully_met = sum(all(indexed[n,'grid',policy]['summary']['minimum_met_fraction'] == 1
                        for policy in ('budget_only','plan_capped','seasonal_pacing')) for n in feasible)
    lines += ['', f"In **{fully_met} of {len(feasible)}** valid grid scenarios all three constraints provided a minimum on each seed. ",
              'Therefore, on this set, the advantage of pacing to meet the minimum goal is not found. ',
              'Its effect is to get closer to a larger LP plan, which can be worth the revenue and impressions of competitors.', '']
    for n in ('peers_traffic_shortage','mixed_targeting'):
        plan = indexed.get((n,'grid','plan_capped'))
        paced = indexed.get((n,'grid','seasonal_pacing'))
        if plan and paced:
            p = next(s['params'] for s in report['scenarios'] if s['name']==n)
            a, b = plan['summary'], paced['summary']
            lines += [f"- [{n}](#scenario-{n}): pacing has changed the average delivery with {a['mean_impressions']:.1f} before {b['mean_impressions']:.1f}, "
                      f"the loss of competitors, with {a['mean_total_cannibalization']:.1f} before {b['mean_total_cannibalization']:.1f}, "
                      f"total income {total_income(plan,p):.2f} before {total_income(paced,p):.2f}."]
    lines += ['', 'On verified threads, plan_capped performs the minimum in these scenarios. ',
              'If you want delivery closer to the full LP-plan, seasonal_pacing gives more impressions of our ',
              'campaign, but in the above cases is inferior in total income. ',
              'Undoubtedly, the best for the purpose of income site results do not allow.', '']
    lines += ['', 'The change in delivery in this table relates to the restrictions and the pacing controller. ',
              'If the grid and the adaptive choose the same price, the plan ',
              'and delivery policy, they reuse identical counters.', '',
              '** Selection for further verification: ** grid - standard of correctness and finality ',
              'Confirmation of unattainability on the grid; adaptive – acceleration in internal scenarios ',
              'Preserving the status of unsolved, limiting acceleration solutions ',
              'None of the three algorithms here directly maximise the total. ',
              'Revenue: Minimize/maximize refers to the price of a new campaign. ',
              f"Conclusions are limited to the listed synthetic inputs and {len(report['seeds'])} seeds.  ",
              'The forecast time is performed once per scenario, so for comparison of labor intensity ',
              'The number of LP measurements is used here.', '', '[↑ Back to contents](#top)', '']
    return lines


def markdown(report, baseline=None):
    params = {s['name']: s['params'] for s in report['scenarios']}
    lines = [
        '<a id="top"></a>', '', '# Close CPMs and buyer capacity', '',
        '## Experimental setup', '',
        'The new campaign can bid 200–1000 CPM in 5 CPM increments. Regular competitors bid 260–950 CPM and some '
        'high bidders bid 1250–1600 CPM. Competitor bids can exceed our cap. No competitor bids exactly 1000 CPM in '
        'these scenarios.', '',
        'The setup uses synthetic prices and quotas. A high bidder needs enough capacity to fill the audience. The '
        'new campaign has a budget of 2400, 5000 or 6000. Competitor spending is capped at quota × CPM / 1000. The '
        'forecast computes current_report without the new campaign and uses it to measure losses and preserve '
        'commitments in LP mode 2.', '',
        'Each row combines a scenario, a search algorithm and a delivery policy. The scenario defines the traffic '
        'and audience forecast, seasonality, competitor prices and quotas and the new campaign’s budget and goal. '
        'The search chooses CPM using the forecast LP. SDK filters and balancer.auction then replay the same seeded '
        'requests for each policy. Budget-only and plan-capped replays reuse counters when allocations and '
        'effective quotas match and recalculate payments at each CPM. Seasonal pacing additionally requires '
        'matching CPMs. The forecast uses the inputs available before replay.', '',
        f"Date: {report['generated_at']}. Number of runs per combination: **{len(report['seeds'])}**. Seeds: {', '.join(map(str, report['seeds']))}.", '',
        'The minimum is met when a replay delivers at least min_impressions. The results show successful runs, '
        'total runs and 95% Wilson intervals. With 100 successes in 100 runs, the interval is approximately '
        '96.3%–100% under the generator. Because the LP plan can exceed the minimum, mean delivery and its observed '
        'range are also reported.', '',
        '**Contents**', '',
        '- [Findings](#findings)',
        '- [Conclusions](#conclusions)',
        '- [Algorithms, delivery constraints and scenarios](#guide)',
        '- [Scenario details](#scenarios)',
        '- [Delivery and total revenue](#delivery)',
        '- [Search cost and completeness](#search)',
        '- [Charts and full results](#materials)', '',
        '<a id="findings"></a>', '', '## Top results', '',
        'The summary uses exhaustive grid search and plan_capped replay. The complete results include every '
        'algorithm and policy. A high-priced buyer with enough quota can make the new campaign infeasible.', '',
        '| Scenario | Grid Status | CPM | Forecast/delivery | Minimum: Share (successes/runs); 95% CI | Total revenue |',
        '| --- | --- | ---: | --- | ---: | ---: |',
    ]
    for scenario in report['scenarios']:
        name = scenario['name']
        row = next(r for r in report['results'] if r['scenario'] == name and r['method'] == 'grid' and r['policy'] in ('plan_capped', None))
        f, s = row['forecast'], row['summary']
        values = (f"{f['recommended_bid']:.2f} | {f['expected_impressions']} / {s['mean_impressions']:.1f} | {minimum_result(row)} | {total_income(row, params[name]):.2f}" if s else '— | — | — | —')
        lines.append(f"| [{name}](#scenario-{name}) | {f['status']} | {values} |")
    if baseline:
        lines += ['', '### Comparison with the saved original study', '',
                  'Both studies use grid search and plan_capped replay. They differ in prices, budgets, competitor counts and '
                  'quotas. The comparison reports actual delivery relative to the forecast and the fraction of runs meeting '
                  'the minimum.',
                  f"The initial study contains {len(baseline['seeds'])} seeds and this study uses {len(report['seeds'])}, so the estimates have different sampling uncertainty.", '',
                  '| Study/Scenario | CPM/Range | Fact/Prognosis | Completed minimum |',
                  '| --- | --- | ---: | ---: |']
        for data, name, label in [(baseline,'control_free','Reference'), (baseline,'many_competitors','Reference'),
                                  (report,'peers_cluster','Close prices'), (report,'no_large_player','Close prices'), (report,'we_are_large','Close prices')]:
            row = next((r for r in data['results'] if r['scenario']==name and r['method']=='grid' and r['policy']=='plan_capped'),None)
            if row:
                p = next(s['params'] for s in data['scenarios'] if s['name']==name)
                f, s = row['forecast'], row['summary']
                ratio = s['mean_impressions']/f['expected_impressions'] if f['expected_impressions'] else 0
                lines.append(f"| {label}: {name} | {f['recommended_bid']:g} / {p['min_bid']:g}–{p['max_bid']:g} | {ratio:.1%} | {s['minimum_met_fraction']:.0%} |")
        lines += ['', '[The original ](../delivery_comparison.md) report is retained unchanged.', '']
    lines += ['', '',
              'Raising CPM improves priority and reduces the number of impressions the budget can buy. This trade-off can '
              'still make feasibility nonmonotone at close prices. A high bidder with a small quota can leave traffic '
              'available. Multiple high bidders can fill all available traffic across the entire 200–1000 CPM range. '
              'Whether the new campaign bids high also depends on the objective to minimize or maximize CPM.', '',
              'Min–max is the observed range. The simulation has no personal frequency cap and models neither external '
              'auctions nor competitor responses. Total revenue sums all campaign payments, with no deduction for '
              'publisher costs.', '',
              '[↑ Back to contents](#top)', '', *conclusions(report), *legend(report['scenarios'], bid_tick=5),
              '<a id="delivery"></a>', '', '## Delivery and Total Income', '',
              '| Scenario | Algorithm | Delivery policy | CPM | Forecast | Actual mean | Min–max | Minimum completed: share (successes/runs); 95% CI | New campaign spend | Total revenue | Competitor losses |',
              '| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |']
    for row in report['results']:
        f, s = row['forecast'], row['summary']
        prefix = f"| [{row['scenario']}](#scenario-{row['scenario']}) | {row['method']} | {row['policy'] or '—'} |"
        if s:
            lines.append(f"{prefix} {f['recommended_bid']:.2f} | {f['expected_impressions']} | {s['mean_impressions']:.1f} | {s['min_impressions']}–{s['max_impressions']} | {minimum_result(row)} | {s['mean_spend']:.2f} | {total_income(row, params[row['scenario']]):.2f} | {s['mean_total_cannibalization']:.1f} |")
        else:
            lines.append(f"{prefix} — | — | — | — | {f['status']} | — | — | — |")
    lines += search_comparison(report)
    lines += ['', '[↑ Back to contents](#top)', '', '<a id="materials"></a>', '', '## Additional materials', '',
              '[Full inputs and replay results](delivery_comparison.json).', '',
              '![Forecast and simulated delivery](delivery_comparison.png)', '',
              '### Impressions and revenue by CPM', '',
              'The price sweep varies ad_new CPM from 200 to 1000 in increments of 50. It also checks in-range competitor '
              'prices and adjacent ±5 CPM ticks. The LP is recomputed at each price.',
              f"The benchmark replays plan_capped delivery for {len(report['seeds'])} seeds with fixed budgets and quotas. ",
              'Each seed that misses min_impressions contributes zero to all three chart metrics, and the LP line is zero '
              'where the price is infeasible or the forecast falls short. The budget limits delivery inside the '
              'simulator. The JSON preserves raw impressions and payments as well as chart_metrics. Solid lines show '
              'replay means, dashed lines show forecasts, and shaded regions show observed ranges.', '',
              '- Blue: [peers_cluster](#scenario-peers_cluster), five comparable competitors, our 2400. budget]',
              '- Orange: [external_whale_limited](#scenario-external_whale_limited), CPM competitor 1400 with 2400 quota and two conventional; our budget 2400.',
              '- Green: [we_are_large](#scenario-we_are_large), we are a big buyer with a budget 6000, three competitors CPM 260/320/380.]', '',
              'Our campaign revenue = its impressions × its CPM / 1000. Total site revenue = ',
              '**Σ (shows of each campaign × its CPM / 1000)**, including competitors.', '',
              '![Impressions by CPM](price_impressions.png)', '',
              '![New campaign revenue by CPM](price_campaign_revenue.png)', '',
              '![Total revenue by CPM](price_total_revenue.png)', '',
              '[Price curves and raw results](price_curves.json).', '',
              '[↑ Back to contents](#top)', '']
    return '\n'.join(line.rstrip() for line in lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, nargs='+', default=list(range(100)))
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--output-dir', type=Path, default=Path('docs/benchmark/bid_forecast/realistic'))
    parser.add_argument('--baseline', type=Path, default=Path('docs/benchmark/bid_forecast/delivery_comparison.json'))
    parser.add_argument('--render-only', action='store_true')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    baseline = json.loads(args.baseline.read_text()) if args.baseline.exists() else None

    def save(report):
        report['suite'] = 'realistic_cpm_200_1000'
        report['baseline_generated_at'] = baseline['generated_at'] if baseline else None
        for name, content in [('delivery_comparison.json',json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n'),
                              ('delivery_comparison.md',markdown(report, baseline))]:
            destination = args.output_dir / name
            temporary = destination.with_suffix(destination.suffix+'.tmp')
            temporary.write_text(content)
            temporary.replace(destination)

    if args.render_only:
        save(json.loads((args.output_dir/'delivery_comparison.json').read_text()))
    elif args.workers == 1:
        run(args.seeds,on_progress=save,scenario_list=scenarios())
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            run(args.seeds,executor=executor,on_progress=save,scenario_list=scenarios())


if __name__ == '__main__':
    main()
