"""Check that price sweeps preserve scenario inputs and include competitor income."""
from copy import deepcopy
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def benchmark(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / 'benchmarks' / 'bid_forecast'))
    return importlib.import_module('plot_price_curves')


def test_serialized_sweep_preserves_lp_plan_and_accounts_for_all_campaigns(benchmark):
    delivery = importlib.import_module('simulate_delivery')
    scenario = next(s for s in delivery.scenarios() if s['name'] == 'control_free')
    params = scenario['params']
    params.update(total_traffic_volume=200, min_impressions=20, max_budget=1.)
    params['ads']['ad_comp']['volume'] = 100
    params['current_report']['ad_comp'] = 60
    original = deepcopy(params)
    serialized = json.loads(json.dumps(scenario, default=str))
    curve = benchmark.sweep_scenario((serialized, [0, 1]))
    # Native datetime/hour-key inputs and restored JSON must produce identical plans.
    competitor_income_observed = False
    for point in curve['points']:
        native = benchmark.evaluate_bid(original, point['bid'])
        assert point['plan'] == native['report']
        assert point['forecast']['impressions'] == native['expected_impressions']
        for run in point['runs']:
            direct = delivery.simulate(original, point['bid'], point['plan'],
                                       delivery.requests_for(scenario, run['seed']), run['seed'], 'plan_capped')
            assert {key: run[key] for key in direct} == direct
            new, competitor = run['report']['ad_new'], run['report']['ad_comp']
            assert run['campaign_revenue'] == pytest.approx(new * point['bid'] / 1000)
            assert run['total_revenue'] == pytest.approx((new * point['bid'] + competitor * 10) / 1000)
            competitor_income_observed |= run['total_revenue'] > run['campaign_revenue']
            assert sum(run['report'].values()) <= 200
    assert competitor_income_observed
    # Curves include insufficient-delivery prices, rather than only recommended bids.
    assert any(point['status'] == 'insufficient_impressions' for point in curve['points'])
    assert params == original


def test_new_scenario_dimensions_have_explicit_forecast_inputs(benchmark):
    delivery = importlib.import_module('simulate_delivery')
    scenarios = {s['name']: s for s in delivery.scenarios()}
    assert 'concentrated_users' not in scenarios
    assert len(scenarios['single_campaign']['params']['ads']) == 0
    assert len(scenarios['many_competitors']['params']['ads']) == 5
    broad = scenarios['broad_targeting']['params']
    narrow = scenarios['narrow_targeting']['params']
    assert broad['ad']['targets']['value'] == {}
    assert narrow['ad']['targets']['value'] == {'geo': ['spb'], 'age': ['young']}
    # The predictor sees the probabilities of every age/geography tag it targets.
    assert narrow['tag_probabilities']['age:young'] == 0.5
    assert narrow['tag_probabilities']['geo:spb'] == 0.4


def test_realistic_prices_preserve_external_buyers_and_feasibility(benchmark):
    suite = importlib.import_module('realistic_suite')
    scenarios = {s['name']: s for s in suite.scenarios()}
    for scenario in scenarios.values():
        p = scenario['params']
        assert (p['min_bid'], p['max_bid'], p['bid_tick']) == (200, 1000, 5)
        assert all(c['cpm'] >= 200 for c in p['ads'].values())
    blocked = scenarios['external_whale_blocking']['params']
    assert blocked['ads']['large']['cpm'] > blocked['max_bid']
    from rtb_sdk.balancer.seasonal import forecast_bid_detailed
    # An expensive buyer is not clamped to the candidate's price domain.
    for name in ('external_whale_blocking', 'several_external_large', 'peers_fixed_volumes'):
        f = forecast_bid_detailed(scenarios[name]['params'])
        assert f['status'] == 'infeasible'
        assert f['recommended_bid'] is None
    limited = forecast_bid_detailed(scenarios['external_whale_limited']['params'])
    assert limited['status'] == 'feasible'
    assert limited['expected_impressions'] >= 1000
    assert limited['recommended_bid'] < 1000
    large = forecast_bid_detailed(scenarios['we_are_large']['params'])
    assert large['recommended_bid'] == 1000
    assert large['expected_impressions'] == 6000


def test_realistic_sweep_stays_in_our_range_without_clamping_competitors(benchmark):
    suite = importlib.import_module('realistic_suite')
    scenario = next(s for s in suite.scenarios() if s['name']=='external_whale_limited')
    p = scenario['params']
    p.update(total_traffic_volume=200, max_budget=48., min_impressions=20)
    for c in p['ads'].values():
        c['volume'] //= 50
    p['current_report'] = {}
    result = benchmark.sweep_scenario((json.loads(json.dumps(scenario, default=str)), [0]))
    assert min(point['bid'] for point in result['points']) == 200
    assert max(point['bid'] for point in result['points']) == 1000
    for point in result['points']:
        if point['runs']:
            run = point['runs'][0]
            income = (run['report'].get('large',0)*1400 +
                      run['report'].get('peer_1',0)*450 +
                      run['report'].get('peer_2',0)*550 +
                      run['report'].get('ad_new',0)*point['bid']) / 1000
            assert run['total_revenue'] == pytest.approx(income)


def test_price_charts_zero_each_failed_seed_without_erasing_actual_income(benchmark):
    report = {'seeds': [0,1,2], 'curves': [{'scenario': 'example', 'points': [
        {'bid': 1., 'status': 'feasible',
         'forecast': {'impressions': 1000, 'campaign_revenue': 1., 'total_revenue': 6.},
         'runs': [
             {'impressions': 999, 'spend': .999, 'campaign_revenue': .999, 'total_revenue': 5.},
             {'impressions': 1000, 'spend': 1., 'campaign_revenue': 1., 'total_revenue': 6.},
             {'impressions': 1001, 'spend': 3., 'campaign_revenue': 3., 'total_revenue': 8.},
         ]},
        {'bid': 10., 'status': 'insufficient_impressions',
         'forecast': {'impressions': 999, 'campaign_revenue': .999, 'total_revenue': 5.},
         'runs': []},
        {'bid': 20., 'status': 'lp_infeasible', 'runs': []},
    ]}]}
    delivery = {'scenarios': [{'name': 'example', 'params': {
        'min_impressions': 1000, 'max_budget': 2., 'budget_tolerance': 0}}]}
    benchmark.qualify_curves(report, delivery)
    points = report['curves'][0]['points']
    runs = points[0]['runs']
    assert [r['chart_eligible'] for r in runs] == [False, True, False]
    assert runs[0]['impressions'] == 999
    assert runs[0]['total_revenue'] == 5.  # competitors' real payments are retained
    assert runs[0]['chart_metrics'] == dict(impressions=0, campaign_revenue=0, total_revenue=0)
    assert runs[1]['chart_metrics'] == dict(impressions=1000, campaign_revenue=1, total_revenue=6)
    assert sum(r['chart_metrics']['total_revenue'] for r in runs)/len(runs) == 2.
    assert points[0]['chart_forecast']['total_revenue'] == 6.
    for point in points[1:]:
        assert not point['forecast_chart_eligible']
        assert all(v == 0 for v in point['chart_forecast'].values())
    before = deepcopy(report)
    benchmark.qualify_curves(report, delivery)
    assert report == before


@pytest.mark.parametrize('successes, count, expected_interval', [
    (0, 100, (0., 0.0369935)),
    (100, 100, (0.9630065, 1.)),
    (5, 5, (0.5655175, 1.)),
    (50, 100, (0.4038315, 0.5961685)),
])
def test_minimum_success_statistics_quantify_finite_sample_uncertainty(
        benchmark, successes, count, expected_interval):
    delivery = importlib.import_module('simulate_delivery')
    runs = [{'minimum_met': i < successes} for i in range(count)]
    stats = delivery.minimum_statistics(runs)
    assert stats['run_count'] == count
    assert stats['minimum_met_count'] == successes
    assert stats['minimum_met_fraction'] == successes / count
    assert stats['minimum_met_wilson_95'] == pytest.approx(expected_interval, abs=1e-6)


@pytest.mark.parametrize('budget', [0.1, 1.])
def test_delivery_reuse_matches_direct_replay_including_monetary_caps(benchmark, budget):
    delivery = importlib.import_module('simulate_delivery')
    scenario = next(s for s in delivery.scenarios() if s['name'] == 'control_free')
    params = scenario['params']
    params.update(total_traffic_volume=200, min_impressions=20, max_budget=budget)
    params['ads']['ad_comp']['volume'] = 100
    params['current_report']['ad_comp'] = 60
    report = delivery.run([0, 1], scenario_list=[scenario])
    for row in report['results']:
        if not row['runs']:
            continue
        for run in row['runs']:
            direct = delivery.simulate(params, row['forecast']['recommended_bid'],
                                       row['execution_plan'], delivery.requests_for(scenario, run['seed']),
                                       run['seed'], row['policy'])
            assert run == direct
