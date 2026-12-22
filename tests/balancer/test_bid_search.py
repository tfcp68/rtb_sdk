"""Regressions for feasibility, bounded work and exact price-grid selection."""
from copy import deepcopy

import pytest

from rtb_sdk.balancer.seasonal import forecast_bid, forecast_bid_detailed
from rtb_sdk.balancer.seasonal import bid_search
from rtb_sdk.errors.balancer import BalancerError, ErrorCodes
from tests.balancer.test_forecast_bid import _base_params, _ad


@pytest.mark.parametrize('overrides,bid,impressions', [
    ({'ads': {}, 'current_report': {}, 'min_bid': 10., 'max_bid': 10.}, 10., 6000),
    ({'bid_direction': 'maximize', 'max_bid': 100.,
      'ads': {'ad_comp': _ad('ad_comp', volume=10000, cpm=60.)}}, 100., 1000),
    ({'mode': 4, 'max_cannibalization': 0, 'max_bid': 100.}, 1., 1000),
    ({'ads': {}, 'current_report': {}, 'max_budget': 10., 'budget_tolerance': 10.,
      'min_bid': 10.5, 'max_bid': 10.9}, 10.5, 1047),
    ({'ads': {}, 'current_report': {}, 'max_budget': 0.,
      'min_bid': 0., 'max_bid': 0.}, 0., 6000),
    ({'ads': {}, 'current_report': {}, 'min_bid': 10., 'max_bid': 10.1,
      'bid_direction': 'maximize'}, 10.1, 6000),
])
def test_previously_missed_feasible_bids(overrides, bid, impressions):
    params = {**_base_params(1), **overrides}
    before = deepcopy(params)
    result = forecast_bid_detailed(params)
    assert result['status'] == 'feasible'
    assert result['recommended_bid'] == bid
    assert result['expected_impressions'] == impressions
    assert result['expected_spend'] <= params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100) + 1e-9
    assert params == before
    assert forecast_bid(params)['recommended_bid'] == bid


@pytest.mark.parametrize('overrides', [
    {'min_bid': 20, 'max_bid': 10}, {'min_bid': -1}, {'max_bid': float('inf')},
    {'min_bid': float('nan')}, {'search_accuracy': 0}, {'bid_tick': -1},
    {'mode': 5}, {'mode': True}, {'min_impressions': 1.5}, {'max_budget': -1},
    {'max_evaluations': 0}, {'bid_direction': 'sideways'}, {'budget_tolerance': -1},
    {'min_impressions': 0}, {'mode': 4}, {'ad': {}},
    {'current_report': {'unknown': 1}},
])
def test_invalid_inputs_are_explicit(overrides):
    with pytest.raises(BalancerError) as caught:
        forecast_bid_detailed({**_base_params(1), **overrides})
    assert caught.value.error_code == ErrorCodes.INPUT_VALIDATION_ERROR


def test_impossible_goal_has_no_recommendation_or_fabricated_losses():
    params = _base_params(1, min_impressions=9000, max_bid=10., bid_tick=1.)
    result = forecast_bid_detailed(params)
    assert result['status'] == 'infeasible'
    assert result['recommended_bid'] is None
    assert result['report'] is None
    assert result['cannibalization'] is None
    assert result['best_effort']['expected_impressions'] > 0
    with pytest.raises(BalancerError) as caught:
        forecast_bid(params)
    assert caught.value.error_code == ErrorCodes.NO_SOLUTION


def test_work_limit_is_not_a_proof_of_infeasibility():
    params = _base_params(1, max_bid=100., max_evaluations=2,
                         ads={'ad_comp': _ad('ad_comp', volume=10000, cpm=60.)})
    result = forecast_bid_detailed(params)
    assert result['status'] == 'search_exhausted'
    assert result['search']['evaluations'] == 2
    assert result['recommended_bid'] is None


def test_lp_infeasibility_rejects_candidate_without_hiding_solver_errors(monkeypatch):
    params = _base_params(1, min_bid=10., max_bid=10.)
    params['ad']['min_vol'] = 99999
    assert forecast_bid_detailed(params)['status'] == 'infeasible'
    def infeasible(*args, **kwargs):
        raise BalancerError(ErrorCodes.NO_SOLUTION, 'no LP allocation')
    monkeypatch.setattr(bid_search, 'seasonal_balance_traffic', infeasible)
    assert forecast_bid_detailed(params)['status'] == 'infeasible'
    def broken(*args, **kwargs):
        raise BalancerError(ErrorCodes.COMPUTATION_ERROR, 'broken solver')
    monkeypatch.setattr(bid_search, 'seasonal_balance_traffic', broken)
    with pytest.raises(BalancerError) as caught:
        forecast_bid_detailed(params)
    assert caught.value.error_code == ErrorCodes.COMPUTATION_ERROR


def test_fixed_competitors_and_nonzero_minimum():
    params = _base_params(2, max_bid=10.)
    result = forecast_bid_detailed(params)
    assert result['report']['ad_comp'] == params['current_report']['ad_comp']
    assert result['cannibalization'] is None
    for mode in (1, 3):
        params = _base_params(mode, min_bid=1., max_bid=20.)
        params['ad']['min_vol'] = 1500
        result = forecast_bid_detailed(params)
        assert result['status'] == 'feasible'
        assert result['expected_impressions'] >= 1500


def test_zero_minimum_with_finite_bounds_and_zero_budget():
    result = forecast_bid_detailed(_base_params(1, min_impressions=0, max_budget=0,
                                              min_bid=1., max_bid=2.))
    assert result['status'] == 'feasible'
    assert result['expected_spend'] == 0
    assert result['expected_impressions'] == 0


@pytest.mark.parametrize('direction', ['minimize', 'maximize'])
def test_grid_choice_against_independently_enumerated_small_domains(direction):
    for competitor_price in (2., 4., 7.):
        params = _base_params(4, min_bid=1., max_bid=8., bid_tick=1.,
                             bid_direction=direction, max_cannibalization=2000,
                             ads={'ad_comp': _ad('ad_comp', cpm=competitor_price)})
        feasible = [point for bid in range(1, 9)
                    if (point := bid_search.evaluate_bid(params, float(bid)))['feasible']]
        result = forecast_bid_detailed(params)
        assert result['status'] == ('feasible' if feasible else 'infeasible')
        if feasible:
            expected = feasible[0] if direction == 'minimize' else feasible[-1]
            assert result['recommended_bid'] == expected['bid']


@pytest.mark.parametrize('direction', ['minimize', 'maximize'])
def test_adaptive_complete_search_matches_grid_on_disconnected_domains(monkeypatch, direction):
    # Deliberately narrow islands; interpolation cannot prove their absence.
    for feasible_indices in ({3, 17}, {8}, set(), {0, 20}):
        calls = []

        def evaluator(params, bid):
            calls.append(bid)
            feasible = bid in feasible_indices
            return dict(bid=bid, feasible=feasible, admissible=True,
                        expected_impressions=1000 if feasible else int(bid),
                        expected_spend=bid, report={'ad_new': 1000 if feasible else int(bid)},
                        cannibalization=None, reason=None if feasible else 'insufficient_impressions')

        monkeypatch.setattr(bid_search, 'evaluate_bid', evaluator)
        params = _base_params(1, min_bid=0., max_bid=20., bid_tick=1.,
                             search_method='adaptive_grid', max_evaluations=21,
                             bid_direction=direction)
        result = forecast_bid_detailed(params)
        assert len(calls) == len(set(calls)) <= 21
        assert result['status'] == ('feasible' if feasible_indices else 'infeasible')
        assert result['search']['optimality'] == 'grid'
        if feasible_indices:
            assert result['recommended_bid'] == (max(feasible_indices) if direction == 'maximize' else min(feasible_indices))


def test_adaptive_partial_solution_does_not_claim_optimality(monkeypatch):
    def evaluator(params, bid):
        return dict(bid=bid, feasible=bid >= 50, admissible=True,
                    expected_impressions=1000, expected_spend=bid, report={'ad_new': 1000},
                    cannibalization=None, reason=None if bid >= 50 else 'insufficient_impressions')
    monkeypatch.setattr(bid_search, 'evaluate_bid', evaluator)
    params = _base_params(1, min_bid=1., max_bid=100., bid_tick=1.,
                         search_method='adaptive_grid', max_evaluations=2)
    result = forecast_bid_detailed(params)
    assert result['status'] == 'feasible'
    assert result['recommended_bid'] == 100
    assert result['search']['optimality'] == 'unresolved'
    assert result['search']['evaluations'] == 2


@pytest.mark.parametrize('mode', [1, 2, 3, 4])
@pytest.mark.parametrize('direction', ['minimize', 'maximize'])
def test_adaptive_real_lp_result_satisfies_same_constraints(mode, direction):
    params = _base_params(mode, min_bid=1., max_bid=20.2, bid_tick=1.,
                          bid_direction=direction, max_cannibalization=2000,
                          search_method='adaptive_grid', max_evaluations=30)
    before = deepcopy(params)
    adaptive = forecast_bid_detailed(params)
    exact = forecast_bid_detailed({**params, 'search_method': 'discrete_grid'})
    assert adaptive['status'] == exact['status']
    assert adaptive['recommended_bid'] == exact['recommended_bid']
    assert adaptive['search']['optimality'] == 'grid'
    assert params == before
    if adaptive['status'] == 'feasible':
        point = bid_search.evaluate_bid(params, adaptive['recommended_bid'])
        assert point['feasible']
        assert point['report'] == adaptive['report']


def test_invalid_search_method():
    with pytest.raises(BalancerError) as caught:
        forecast_bid_detailed(_base_params(1, search_method='binary'))
    assert caught.value.error_code == ErrorCodes.INPUT_VALIDATION_ERROR


@pytest.mark.parametrize('mode', [1, 2, 3, 4])
@pytest.mark.parametrize('margin', [10, 25.5])
@pytest.mark.parametrize('method', ['discrete_grid', 'adaptive_grid'])
def test_counter_offer_measures_midpoint_and_preserves_constraints(mode, margin, method):
    params = _base_params(mode, min_impressions=9000, min_bid=2., max_bid=9.,
                          bid_tick=2., max_cannibalization=2000,
                          allow_counter_offer=True, counter_offer_margin_percent=margin,
                          search_method=method)
    before = deepcopy(params)
    detailed = forecast_bid_detailed(params)
    point = bid_search.evaluate_bid(params, 5.5)
    result = forecast_bid(params)
    assert detailed['status'] == 'counter_offer'
    assert detailed['reason'] == 'no_feasible_bid_on_grid'
    assert point['admissible']
    assert result == {
        'recommended_bid': 5.5,
        'expected_impressions': point['expected_impressions'],
        'expected_spend': point['expected_spend'],
        'cannibalization': point['cannibalization'],
        'is_counter_offer': True,
        'guaranteed_impressions': int(point['expected_impressions'] * (1 - margin / 100)),
    }
    assert 0 < result['guaranteed_impressions'] < result['expected_impressions'] < 9000
    assert result['expected_spend'] <= params['max_budget']
    assert detailed['report'] == point['report']
    assert sorted(detailed['search']['evaluated_bids']) == [2., 4., 5.5, 6., 8., 9.]
    assert detailed['search']['evaluations'] == 6
    assert params == before


def test_counter_offer_defaults_and_reuses_measured_midpoint():
    params = _base_params(1, min_impressions=9000, min_bid=1., max_bid=3.,
                          allow_counter_offer=True)
    result = forecast_bid_detailed(params)
    assert result['status'] == 'counter_offer'
    assert result['recommended_bid'] == 2.
    assert result['guaranteed_impressions'] == result['expected_impressions'] * 9 // 10
    assert result['search']['evaluated_bids'] == [1., 2., 3.]


def test_counter_offer_does_not_change_success_or_mask_exhausted_search():
    params = _base_params(1, max_bid=10.)
    assert forecast_bid({**params, 'allow_counter_offer': True}) == forecast_bid(params)
    params.update(min_impressions=9000, max_evaluations=1, allow_counter_offer=True)
    result = forecast_bid_detailed(params)
    assert result['status'] == 'search_exhausted'
    assert result['search']['evaluations'] == 1
    with pytest.raises(BalancerError) as caught:
        forecast_bid(params)
    assert caught.value.error_code == ErrorCodes.NO_SOLUTION


@pytest.mark.parametrize('overrides', [
    {'max_budget': 0},
    {'total_traffic_volume': 0},
    {'ad': _ad('ad_new', min_vol=99999)},
    {'mode': 4, 'max_cannibalization': 0, 'min_bid': 11., 'max_bid': 11.},
])
def test_counter_offer_does_not_relax_other_constraints(overrides):
    params = {**_base_params(1, min_impressions=9000, min_bid=10., max_bid=10.,
                            allow_counter_offer=True), **overrides}
    assert forecast_bid_detailed(params)['status'] == 'infeasible'
    with pytest.raises(BalancerError) as caught:
        forecast_bid(params)
    assert caught.value.error_code == ErrorCodes.NO_SOLUTION


@pytest.mark.parametrize('overrides', [
    {'allow_counter_offer': 1}, {'allow_counter_offer': 'true'},
    {'counter_offer_margin_percent': 0}, {'counter_offer_margin_percent': 100},
    {'counter_offer_margin_percent': -1}, {'counter_offer_margin_percent': float('nan')},
    {'counter_offer_margin_percent': float('inf')}, {'counter_offer_margin_percent': True},
])
def test_invalid_counter_offer_options(overrides):
    with pytest.raises(BalancerError) as caught:
        forecast_bid_detailed({**_base_params(1), **overrides})
    assert caught.value.error_code == ErrorCodes.INPUT_VALIDATION_ERROR


def test_counter_offer_inferred_bounds_and_equal_bounds():
    params = _base_params(1, min_impressions=9000, min_bid=10.,
                          allow_counter_offer=True)
    upper = params['max_budget'] * 1000 / params['min_impressions']
    assert forecast_bid(params)['recommended_bid'] == pytest.approx((10. + upper) / 2)
    params['max_bid'] = 10.
    detailed = forecast_bid_detailed(params)
    assert detailed['status'] == 'counter_offer'
    assert detailed['recommended_bid'] == 10.
    assert detailed['search']['evaluations'] == 1


def test_counter_offer_propagates_midpoint_solver_errors(monkeypatch):
    original = bid_search.evaluate_bid

    def evaluator(params, bid):
        if bid == 2.5:
            raise BalancerError(ErrorCodes.COMPUTATION_ERROR, 'broken midpoint solver')
        return original(params, bid)

    monkeypatch.setattr(bid_search, 'evaluate_bid', evaluator)
    params = _base_params(1, min_impressions=9000, min_bid=1., max_bid=4.,
                          bid_tick=3., allow_counter_offer=True)
    with pytest.raises(BalancerError) as caught:
        forecast_bid(params)
    assert caught.value.error_code == ErrorCodes.COMPUTATION_ERROR
