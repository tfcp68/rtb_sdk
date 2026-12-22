"""Seasonal feedback controller for one campaign.

For internal allocation apply ``weight_multiplier`` to the campaign's auction
weight. For an external first-price auction use ``bid`` and enforce the budget
before every impression. The controller does not change the LP forecast.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import math

from rtb_sdk.balancer.seasonal.slots import hour_type


def _nonnegative(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f'{name} must be finite and non-negative.')


def seasonal_progress(period: dict, context: dict, now: datetime) -> float:
    """Elapsed share of seasonal traffic; normalize over the actual period.

    Partial hours are weighted by their duration. Zero total profile weight is
    an invalid plan, rather than a silent switch to uniform traffic.
    """
    start, end = period['period_start'], period['period_end']
    if end <= start:
        raise ValueError('period_end must follow period_start.')
    if context['mode'] not in ('hour_of_day', 'hour_of_week'):
        raise ValueError('Unsupported seasonality mode.')
    elapsed = total = 0.0
    cursor = start
    while cursor < end:
        stop = min(end, cursor.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
        weight = context['context'].get(hour_type(cursor, context['mode']), {}).get('weight', 0)
        _nonnegative(weight, 'seasonal weight')
        total += weight * (stop - cursor).total_seconds()
        elapsed += weight * max(0, (min(now, stop) - cursor).total_seconds())
        cursor = stop
    if total <= 0:
        raise ValueError('Seasonal profile must have positive mass in the period.')
    return min(1., max(0., elapsed / total))


@dataclass(frozen=True)
class PacingDecision:
    bid: float
    weight_multiplier: float
    target_impressions: float
    target_spend: float
    remaining_budget: float
    remaining_impressions: int
    status: str  # active | completed | budget_exhausted | minimum_unreachable | period_ended


class SeasonalPacingController:
    """Bounded multiplicative feedback against cumulative seasonal targets.

    ``update`` consumes cumulative counters at a chosen control interval (e.g.
    100 requests). ``can_serve`` checks current money/plan caps per impression.
    A zero starting bid remains free; the multiplier still controls allocation.
    """

    def __init__(self, *, budget: float, minimum: int, planned_impressions: int,
                 initial_bid: float, min_bid: float, max_bid: float,
                 gain: float = 0.5, max_log_step: float = 0.2,
                 min_multiplier: float = 0.05, max_multiplier: float = 20.):
        for name, value in locals().copy().items():
            if name != 'self':
                _nonnegative(value, name)
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (minimum, planned_impressions)):
            raise ValueError('Impression counts must be integers.')
        if not min_bid <= initial_bid <= max_bid or min_multiplier <= 0 or max_multiplier < min_multiplier:
            raise ValueError('Inconsistent bid or multiplier bounds.')
        self.budget, self.minimum = budget, minimum
        self.planned_impressions = planned_impressions
        self.initial_bid, self.min_bid, self.max_bid = initial_bid, min_bid, max_bid
        self.planned_spend = min(budget, planned_impressions * initial_bid / 1000)
        self.gain, self.max_log_step = gain, max_log_step
        self.min_multiplier, self.max_multiplier = min_multiplier, max_multiplier
        self.multiplier = min(max_multiplier, max(min_multiplier, 1.))
        self._previous = (0., 0, 0.)

    def update(self, *, progress: float, impressions: int, spend: float,
               remaining_inventory: int | None = None) -> PacingDecision:
        for name, value in [('progress', progress), ('impressions', impressions), ('spend', spend)]:
            _nonnegative(value, name)
        if progress > 1 or isinstance(impressions, bool) or not isinstance(impressions, int):
            raise ValueError('progress must be in [0, 1]; impressions must be an integer.')
        if remaining_inventory is not None:
            _nonnegative(remaining_inventory, 'remaining_inventory')
        if any(v < old for v, old in zip((progress, impressions, spend), self._previous)):
            raise ValueError('Cumulative progress, impressions and spend cannot decrease.')
        self._previous = progress, impressions, spend
        target_i, target_c = self.planned_impressions * progress, self.planned_spend * progress
        remaining_money = max(0., self.budget - spend)
        deficit = max(0, self.minimum - impressions)
        error = ((target_i - impressions) / max(1, self.planned_impressions)
                 - (spend - target_c) / max(self.budget, 1e-12))
        step = max(-self.max_log_step, min(self.max_log_step, self.gain * error))
        log_multiplier = min(math.log(self.max_multiplier),
                             max(math.log(self.min_multiplier), math.log(self.multiplier) + step))
        self.multiplier = math.exp(log_multiplier)
        bid = min(self.max_bid, max(self.min_bid, self.initial_bid * self.multiplier))
        # Reserve enough money for the remaining minimum at a constant own CPM.
        affordable_bid = remaining_money * 1000 / deficit if deficit else self.max_bid
        bid = max(self.min_bid, min(bid, affordable_bid))
        status = 'active'
        if impressions >= self.planned_impressions:
            status = 'completed'
        elif progress >= 1:
            status = 'period_ended'
        elif (self.planned_impressions < self.minimum
              or (remaining_inventory is not None and remaining_inventory < deficit)
              or affordable_bid < self.min_bid):
            status = 'minimum_unreachable'
        elif remaining_money < bid / 1000 or (remaining_money == 0 and bid > 0):
            status = 'budget_exhausted'
        return PacingDecision(bid=bid, weight_multiplier=self.multiplier,
                              target_impressions=target_i, target_spend=target_c,
                              remaining_budget=remaining_money, remaining_impressions=deficit, status=status)

    def can_serve(self, *, progress: float, impressions: int, spend: float, bid: float) -> bool:
        """Own-price money guard and seasonal ceiling; call before each serve.

        Use the actual served CPM. Weight pacing in an internal auction keeps
        the forecast CPM; it does not apply the decision's external bid.
        """
        for name, value in [('progress', progress), ('impressions', impressions), ('spend', spend), ('bid', bid)]:
            _nonnegative(value, name)
        if progress > 1:
            raise ValueError('progress must be in [0, 1].')
        return (self.min_bid <= bid <= self.max_bid
                and impressions < min(self.planned_impressions, math.ceil(self.planned_impressions * progress))
                and spend + bid / 1000 <= self.budget + 1e-12)
