from datetime import datetime, timedelta, timezone

import pytest

from rtb_sdk.balancer.seasonal import SeasonalPacingController, seasonal_progress


def controller(**overrides):
    return SeasonalPacingController(**{
        'budget': 10., 'minimum': 500, 'planned_impressions': 1000,
        'initial_bid': 10., 'min_bid': 1., 'max_bid': 100., **overrides,
    })


def test_progress_uses_seasonal_mass_and_partial_hours():
    start = datetime(2024, 1, 1, 0, 30, tzinfo=timezone.utc)
    period = {'period_start': start, 'period_end': start + timedelta(hours=2)}
    context = {'mode': 'hour_of_day', 'context': {
        0: {'weight': 1.}, 1: {'weight': 3.}, 2: {'weight': 1.},
    }}
    assert seasonal_progress(period, context, start - timedelta(hours=1)) == 0
    assert seasonal_progress(period, context, start + timedelta(minutes=30)) == 0.125
    assert seasonal_progress(period, context, start + timedelta(hours=1)) == 0.5
    assert seasonal_progress(period, context, period['period_end']) == 1
    context['mode'] = 'hour_of_week'  # Monday: same indices
    assert seasonal_progress(period, context, start + timedelta(hours=1)) == 0.5
    context['context'] = {}
    with pytest.raises(ValueError):
        seasonal_progress(period, context, start)


def test_feedback_catches_up_and_throttles_with_bounded_steps():
    behind = controller().update(progress=0.5, impressions=100, spend=1.)
    ahead = controller().update(progress=0.5, impressions=900, spend=9.)
    assert 1 < behind.weight_multiplier <= 1.222
    assert 0.818 <= ahead.weight_multiplier < 1
    assert behind.bid > 10 > ahead.bid
    assert behind.target_impressions == 500
    assert behind.target_spend == 5


def test_feedback_keeps_bid_bounds_and_reserves_budget_for_minimum():
    pacing = controller(min_bid=5., max_bid=11.)
    decision = pacing.update(progress=0.9, impressions=450, spend=9.9)
    assert decision.bid == 5.
    assert decision.status == 'minimum_unreachable'
    assert decision.remaining_impressions == 50
    assert not pacing.can_serve(progress=0.9, impressions=450, spend=9.999, bid=10)


def test_seasonal_gate_and_budget_guard_are_enforced_at_serve_time():
    pacing = controller()
    assert not pacing.can_serve(progress=0., impressions=0, spend=0, bid=10)
    assert pacing.can_serve(progress=0.5, impressions=499, spend=4.99, bid=10)
    assert not pacing.can_serve(progress=0.5, impressions=500, spend=5, bid=10)
    assert not pacing.can_serve(progress=1., impressions=1000, spend=10, bid=10)
    # Free impressions are still possible with no monetary resources.
    free = controller(budget=0., initial_bid=0., min_bid=0.)
    assert free.can_serve(progress=0.5, impressions=0, spend=0, bid=0)
    assert free.update(progress=0.5, impressions=0, spend=0).bid == 0


def test_unreachable_inventory_completion_and_expiry():
    pacing = controller()
    assert pacing.update(progress=0.1, impressions=0, spend=0, remaining_inventory=499).status == 'minimum_unreachable'
    assert pacing.update(progress=1., impressions=499, spend=4.99).status == 'period_ended'
    assert controller().update(progress=1., impressions=1000, spend=10).status == 'completed'


@pytest.mark.parametrize('overrides', [
    {'budget': -1}, {'minimum': 1.5}, {'max_bid': 2}, {'gain': float('nan')},
    {'min_multiplier': 0}, {'max_log_step': -1},
])
def test_invalid_controller_configuration(overrides):
    with pytest.raises(ValueError):
        controller(**overrides)


def test_observations_must_be_cumulative_and_finite():
    pacing = controller()
    pacing.update(progress=0.5, impressions=100, spend=1.)
    for values in [dict(progress=0.4, impressions=100, spend=1.),
                   dict(progress=0.5, impressions=99, spend=1.),
                   dict(progress=0.5, impressions=100, spend=float('nan')),
                   dict(progress=1.1, impressions=100, spend=1.)]:
        with pytest.raises(ValueError):
            pacing.update(**values)
