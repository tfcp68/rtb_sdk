"""Accepted offers must use the offered minimum in real replay and chart scoring."""
from copy import deepcopy
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def suite(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / 'benchmarks' / 'bid_forecast'))
    return importlib.import_module('counter_offer_suite')


def small_scenario(suite):
    scenario = suite.scenarios()[0]
    scenario['params'].update(total_traffic_volume=200, min_impressions=180,
                              max_budget=96., min_bid=200., max_bid=202., bid_tick=1.)
    scenario.update(curve_bounds=[200., 202.], curve_step=1.)
    return scenario


def test_accepted_offer_replay_matches_direct_execution_and_preserves_input(suite):
    scenario = small_scenario(suite)
    before = deepcopy(scenario)
    report = suite.run([0, 1], scenario_list=[scenario])
    assert scenario == before
    no_offer = next(r for r in report['results'] if r['method'] == 'without_offer')
    assert no_offer['forecast']['status'] == 'infeasible'
    assert no_offer['summary'] is None
    accepted = report['accepted_scenarios'][0]
    assert accepted['params']['min_impressions'] == 108
    assert accepted['original_min_impressions'] == 180
    assert accepted['counter_offer_bid'] == 201.
    for policy in suite.POLICIES:
        grid = next(r for r in report['results'] if r['method'] == 'grid' and r['policy'] == policy)
        adaptive = next(r for r in report['results'] if r['method'] == 'adaptive_full' and r['policy'] == policy)
        assert grid['runs'] == adaptive['runs']
        for result in grid['runs']:
            direct = suite.simulate(accepted['params'], 201., grid['execution_plan'],
                                    suite.requests_for(accepted, result['seed']), result['seed'], policy)
            assert {key: result[key] for key in direct} == direct
            assert result['minimum_met'] == (result['impressions'] >= 108)
            assert not result['original_minimum_met']
            assert result['total_revenue'] == result['spend']
        assert grid['summary']['original_minimum_met_fraction'] == 0
        assert grid['summary']['mean_impressions'] <= grid['forecast']['expected_impressions'] or policy == 'budget_only'
    text = suite.markdown(report)
    assert 'Offered minimum' in text
    assert '95% CI' in text
    assert 'Total revenue' in text


def test_no_offer_means_no_execution_and_exhaustion_is_not_a_counter_offer(suite):
    blocked = suite.scenarios()[-1]
    blocked['params'].update(min_bid=200., max_bid=202., bid_tick=1.)
    report = suite.run([0], scenario_list=[blocked])
    assert report['accepted_scenarios'] == []
    assert all(r['summary'] is None and r['runs'] == [] for r in report['results'])
    original = suite.scenarios()[0]
    report = suite.run([0], scenario_list=[original])
    adaptive = next(r for r in report['results'] if r['method'] == 'adaptive_32')
    assert adaptive['forecast']['status'] == 'search_exhausted'
    assert adaptive['summary'] is None
    with pytest.raises(ValueError):
        suite.accepted_scenario(original, adaptive['forecast'])


def test_price_sweeps_score_accepted_minimum_and_keep_original_request(suite):
    original = small_scenario(suite)
    forecast = suite.forecast_bid_detailed({**original['params'], 'allow_counter_offer': True})
    accepted = suite.accepted_scenario(original, forecast)
    serialized = json.loads(json.dumps(accepted, default=str))
    curve = suite.sweep_scenario((serialized, [0, 1]))
    batched = suite.sweep_offers([json.loads(json.dumps(accepted, default=str))], [0, 1], batch_size=1)
    assert batched == [curve]
    report = suite.qualify_curves({'seeds': [0, 1], 'curves': [curve]}, {'scenarios': [accepted]})
    assert report['curves'][0]['minimum_impressions'] == 108
    midpoint = next(p for p in curve['points'] if p['bid'] == 201.)
    assert midpoint['forecast_chart_eligible']
    assert midpoint['chart_forecast']['impressions'] == 120
    for run in midpoint['runs']:
        assert run['chart_eligible'] == (run['impressions'] >= 108)
        assert run['impressions'] < original['params']['min_impressions']
        assert run['total_revenue'] == pytest.approx(run['impressions'] * 201 / 1000)


def test_resume_reuses_completed_scenarios_but_rejects_changed_inputs(suite, monkeypatch):
    scenario = small_scenario(suite)
    saved = json.loads(json.dumps(suite.run([0], scenario_list=[scenario]), default=str))

    def unexpected(*args, **kwargs):
        raise AssertionError('Completed forecasts must not be rerun')

    monkeypatch.setattr(suite, 'forecast_bid_detailed', unexpected)
    assert suite.run([0], scenario_list=[scenario], resume_report=saved) == saved
    changed = deepcopy(scenario)
    changed['traffic_ratio'] = 0.9
    with pytest.raises(ValueError, match='changed scenario'):
        suite.run([0], scenario_list=[changed], resume_report=saved)
    with pytest.raises(ValueError, match='same suite and seeds'):
        suite.run([1], scenario_list=[scenario], resume_report=saved)
