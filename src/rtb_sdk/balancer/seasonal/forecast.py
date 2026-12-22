"""Recommended CPM search and delivery-curve helpers.

Modes 1/3 re-balance competitors, mode 2 freezes their volumes, and mode 4
also caps total lost impressions. Search uses an ordered or adaptive finite grid.
"""

from rtb_sdk.balancer.seasonal.balance import seasonal_balance_traffic
from rtb_sdk.balancer.seasonal.bid_search import (
    forecast_bid_detailed, evaluate_bid, seasonal_params,
)
from rtb_sdk.errors.balancer import BalancerError, ErrorCodes
from rtb_sdk.schemas.balancer_schemas import (
    BidForecastParams, BidForecastResult, DeliveryPoint, DeliveryResult, OpportunityResult,
)


def forecast_bid(params: BidForecastParams) -> BidForecastResult:
    """Return a feasible CPM on the declared price grid.

    bid_tick defaults to search_accuracy (0.5). Both price bounds are included.
    The default discrete_grid proves the minimum/maximum feasible CPM. With
    adaptive_grid use the detailed API to inspect unresolved optimality.
    Raises INPUT_VALIDATION_ERROR for invalid inputs and NO_SOLUTION if no
    feasible bid was found. Use forecast_bid_detailed to distinguish an
    exhausted search budget from grid infeasibility and inspect the plan.
    allow_counter_offer opts into a measured midpoint offer when the grid is
    infeasible, with guaranteed_impressions below the forecast by a configurable
    margin (default 10%). This haircut is not a statistical confidence bound.
    """
    result = forecast_bid_detailed(params)
    if result['status'] not in ('feasible', 'counter_offer'):
        raise BalancerError(ErrorCodes.NO_SOLUTION,
                            f"Bid forecast {result['status']}: {result['reason']}.")
    forecast = BidForecastResult(
        recommended_bid=result['recommended_bid'],
        expected_impressions=result['expected_impressions'],
        expected_spend=result['expected_spend'],
        cannibalization=result['cannibalization'],
    )
    if result['status'] == 'counter_offer':
        forecast.update(is_counter_offer=True,
                        guaranteed_impressions=result['guaranteed_impressions'])
    return forecast


def _mode1_opportunity(params: BidForecastParams) -> OpportunityResult:
    """Ceiling without competitors, using the original campaign volume."""
    ad = params['ad']
    report = seasonal_balance_traffic({ad['id']: ad}, seasonal_params(params))
    impressions = report.get(ad['id'], 0)
    return OpportunityResult(max_impressions=impressions,
                             max_spend=impressions * params.get('min_bid', 0) / 1000)


def _mode6_curve(params: BidForecastParams) -> DeliveryResult:
    """Measure a uniform curve using the same evaluator as bid search."""
    lo, hi = params['min_bid'], params['max_bid']
    if hi <= lo:
        raise ValueError('The delivery curve requires max_bid > min_bid.')
    count = params.get('n_points', 50)
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError('n_points must be a positive integer.')
    curve = []
    for i in range(count):
        bid = lo + i * (hi - lo) / max(count - 1, 1)
        point = evaluate_bid(params, bid)
        curve.append(DeliveryPoint(bid=bid, impressions=point['expected_impressions'],
                                   spend=point['expected_spend']))
    return DeliveryResult(curve=curve, opportunity=_mode1_opportunity(params)['max_impressions'])
