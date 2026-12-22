"""Finite-domain bid search with explicit feasibility and bounded LP work."""

from __future__ import annotations

from decimal import Decimal
import math
import heapq

from rtb_sdk.balancer.seasonal.balance import (
    seasonal_add_new_balanced_campaign,
    seasonal_balance_traffic,
)
from rtb_sdk.errors.balancer import BalancerError, ErrorCodes
from rtb_sdk.schemas.balancer_schemas import (
    BidForecastParams, BidForecastDetailedResult, BidEvaluation,
    CannibalizationReport, SeasonalBalancingParams,
)


_BID_KEYS = {
    'ad', 'ads', 'current_report', 'mode', 'bid_direction', 'min_bid', 'max_bid',
    'max_budget', 'min_impressions', 'budget_tolerance', 'search_accuracy',
    'max_cannibalization', 'n_points', 'bid_tick', 'max_evaluations', 'search_method',
    'allow_counter_offer', 'counter_offer_margin_percent',
}


def seasonal_params(params: BidForecastParams) -> SeasonalBalancingParams:
    return {key: value for key, value in params.items() if key not in _BID_KEYS}


def _invalid(message: str) -> None:
    raise BalancerError(ErrorCodes.INPUT_VALIDATION_ERROR, message)


def _number(value, name: str, *, positive: bool = False) -> None:
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0 or (positive and value == 0)):
        _invalid(f'{name} must be finite and {"positive" if positive else "non-negative"}.')


def validate(params: BidForecastParams) -> None:
    for key in ('ad', 'mode', 'max_budget', 'min_impressions', 'min_bid',
                'period', 'seasonal_context', 'total_traffic_volume',
                'vocabs', 'tag_probabilities'):
        if key not in params:
            _invalid(f'Missing bid forecast parameter: {key}.')
    if not isinstance(params.get('allow_counter_offer', False), bool):
        _invalid('allow_counter_offer must be a boolean.')
    margin = params.get('counter_offer_margin_percent', 10)
    _number(margin, 'counter_offer_margin_percent', positive=True)
    if margin >= 100:
        _invalid('counter_offer_margin_percent must be less than 100.')
    if isinstance(params['mode'], bool) or not isinstance(params['mode'], int) or params['mode'] not in (1, 2, 3, 4):
        _invalid('mode must be one of 1, 2, 3, 4.')
    if params.get('search_method', 'discrete_grid') not in ('discrete_grid', 'adaptive_grid'):
        _invalid('search_method must be discrete_grid or adaptive_grid.')
    if params.get('bid_direction', 'minimize') not in ('minimize', 'maximize'):
        _invalid('bid_direction must be minimize or maximize.')
    for key, default in (('max_budget', 0), ('min_bid', 0), ('budget_tolerance', 0),
                         ('total_traffic_volume', 0)):
        _number(params.get(key, default), key)
    for key in ('min_impressions', 'max_evaluations'):
        value = params.get(key, 10000)
        if isinstance(value, bool) or not isinstance(value, int) or value < (1 if key == 'max_evaluations' else 0):
            _invalid(f'{key} must be a non-negative integer (positive for max_evaluations).')
    _number(params.get('search_accuracy', 0.5), 'search_accuracy', positive=True)
    _number(params.get('bid_tick', params.get('search_accuracy', 0.5)), 'bid_tick', positive=True)
    if 'max_bid' in params:
        _number(params['max_bid'], 'max_bid')
        if params['max_bid'] < params['min_bid']:
            _invalid('max_bid must be at least min_bid.')
    elif params['min_impressions'] == 0:
        _invalid('A finite max_bid is required when min_impressions is zero.')
    if params['mode'] == 4:
        if 'max_cannibalization' not in params:
            _invalid('mode=4 requires max_cannibalization (total lost impressions).')
        _number(params['max_cannibalization'], 'max_cannibalization')
    ad = params['ad']
    if not isinstance(ad, dict) or not isinstance(ad.get('id'), str) or not ad['id']:
        _invalid('ad must contain a non-empty id.')
    ads, report = params.get('ads', {}), params.get('current_report', {})
    if not isinstance(ads, dict) or not isinstance(report, dict):
        _invalid('ads and current_report must be dictionaries.')
    for ad_id, other in ads.items():
        if not isinstance(other, dict) or other.get('id') != ad_id:
            _invalid('Each ads key must match its campaign id.')
    for ad_id, volume in report.items():
        if ad_id not in ads and ad_id != ad['id']:
            _invalid(f'current_report contains an unknown campaign: {ad_id}.')
        if isinstance(volume, bool) or not isinstance(volume, int) or volume < 0:
            _invalid('current_report volumes must be non-negative integers.')
    if params['mode'] == 2 and ad['id'] in report:
        _invalid('The selected campaign must not be frozen in current_report.')
    for campaign in [ad, *ads.values()]:
        value = campaign.get('min_vol', 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            _invalid('ad.min_vol must be a non-negative integer.')
    if not math.isfinite(effective_budget(params)):
        _invalid('Effective budget is not finite.')


def effective_budget(params: BidForecastParams) -> float:
    return params['max_budget'] * (1 + params.get('budget_tolerance', 0) / 100)


def campaign_at_bid(params: BidForecastParams, bid: float) -> dict:
    """Preserve the SDK contract: monetary quota replaces the original volume.

    A free campaign is capped by the physical request count instead of a sentinel.
    Decimal arithmetic avoids losing an impression at an exact money boundary.
    """
    quota = (int(Decimal(str(effective_budget(params))) * 1000 / Decimal(str(bid)))
             if bid > 0 else math.ceil(params['total_traffic_volume']))
    return {**params['ad'], 'cpm': bid, 'volume': quota}


def cannibalization(params: BidForecastParams, report: dict) -> CannibalizationReport:
    losses = {ad_id: max(0, volume - report.get(ad_id, 0))
              for ad_id, volume in params.get('current_report', {}).items()
              if ad_id != params['ad']['id']}
    return CannibalizationReport(
        per_ad=losses,
        relative={ad_id: loss / params['current_report'][ad_id] * 100
                  if params['current_report'][ad_id] else 0.0
                  for ad_id, loss in losses.items()},
        total=sum(losses.values()),
    )


def evaluate_bid(params: BidForecastParams, bid: float) -> BidEvaluation:
    """Measure one candidate. Only LP infeasibility is treated as rejection."""
    _number(bid, 'bid')
    campaign = campaign_at_bid(params, bid)
    ads = {**params.get('ads', {}), campaign['id']: campaign}
    try:
        if params['mode'] == 2:
            report = seasonal_add_new_balanced_campaign(
                ads, params.get('current_report', {}), seasonal_params(params),
            )['report']
        else:
            report = seasonal_balance_traffic(ads, seasonal_params(params))
    except BalancerError as exc:
        if exc.error_code != ErrorCodes.NO_SOLUTION:
            raise
        return BidEvaluation(bid=bid, feasible=False, admissible=False,
                             reason='lp_infeasible', report=None,
                             expected_impressions=0, expected_spend=0.0, cannibalization=None)
    impressions = report.get(campaign['id'], 0)
    spend = impressions * bid / 1000
    losses = cannibalization(params, report)
    reason = None
    if spend > effective_budget(params) + 1e-9:
        reason = 'budget_exceeded'
    elif params['mode'] == 4 and losses['total'] > params['max_cannibalization']:
        reason = 'cannibalization_exceeded'
    elif params['mode'] == 2 and any(
        report.get(ad_id, 0) != volume
        for ad_id, volume in params.get('current_report', {}).items()
    ):
        reason = 'frozen_volume_changed'
    elif any(report.get(ad_id, 0) < campaign.get('min_vol', 0)
             for ad_id, campaign in ads.items()):
        # Seasonal slot preparation and Ad -> InnerAd currently discard min_vol.
        # Reject under-delivery rather than promise a minimum the LP did not enforce.
        reason = 'min_vol_unmet'
    admissible = reason is None
    if reason is None and impressions < params['min_impressions']:
        reason = 'insufficient_impressions'
    return BidEvaluation(
        bid=bid, feasible=reason is None, admissible=admissible, reason=reason,
        expected_impressions=impressions, expected_spend=spend, report=report,
        cannibalization=None if params['mode'] == 2 else losses,
    )


def forecast_bid_detailed(params: BidForecastParams) -> BidForecastDetailedResult:
    """Search price ticks, including both bounds, without monotonicity.

    In ordered search the first feasible tick is optimal on this finite domain.
    If the work budget
    expires, absence of a solution is reported as search_exhausted, not infeasible.
    adaptive_grid refines coarse intervals; a feasible sampled bid may have
    unresolved optimality when better unmeasured ticks remain.
    """
    validate(params)
    lo = Decimal(str(params['min_bid']))
    hi = Decimal(str(params.get('max_bid',
        effective_budget(params) * 1000 / params['min_impressions']
        if params['min_impressions'] else 0)))
    tick = Decimal(str(params.get('bid_tick', params.get('search_accuracy', 0.5))))
    limit = params.get('max_evaluations', 10000)
    result = BidForecastDetailedResult(
        status='infeasible', recommended_bid=None, expected_impressions=0,
        expected_spend=0.0, cannibalization=None, report=None, best_effort=None,
        reason='no_feasible_bid_on_grid',
        search={'method': params.get('search_method', 'discrete_grid'), 'bid_tick': float(tick),
                'evaluations': 0, 'optimality': 'grid', 'evaluated_bids': []},
    )
    if hi < lo:
        result['reason'] = 'budget_below_minimum_bid'
        return result
    regular_count = int((hi - lo) // tick) + 1
    has_extra_endpoint = lo + (regular_count - 1) * tick != hi
    total = regular_count + int(has_extra_endpoint)
    maximize = params.get('bid_direction', 'minimize') == 'maximize'
    method = params.get('search_method', 'discrete_grid')
    result['search']['method'] = method
    measured = {}
    selected = None

    def price(index):
        return float(hi if index == regular_count else lo + index * tick)

    def measure(index):
        nonlocal selected
        point = evaluate_bid(params, price(index))
        measured[index] = point
        result['search']['evaluations'] += 1
        result['search']['evaluated_bids'].append(point['bid'])
        if point['admissible']:
            previous = result['best_effort']
            if previous is None or (point['expected_impressions'], -point['expected_spend']) > (
                previous['expected_impressions'], -previous['expected_spend']
            ):
                result['best_effort'] = point
        if point['feasible'] and (selected is None or
                (index > selected if maximize else index < selected)):
            selected = index

    def proven():
        if selected is None:
            return False
        required = total - selected if maximize else selected + 1
        return sum(i >= selected if maximize else i <= selected for i in measured) == required

    if method == 'discrete_grid':
        for offset in range(min(total, limit)):
            measure(total - 1 - offset if maximize else offset)
            if selected is not None:
                break
    else:
        # Bounds first, then a coarse grid and neighbours of competitor CPMs.
        # All candidates are indices of the SAME domain as the exact search.
        seeds = [total - 1, 0] if maximize else [0, total - 1]
        seeds += [i * (total - 1) // 8 for i in range(1, 8)]
        for campaign in params.get('ads', {}).values():
            cpm = campaign.get('cpm', 0)
            if isinstance(cpm, (int, float)) and math.isfinite(cpm):
                index = int((Decimal(str(cpm)) - lo) // tick)
                seeds += [index - 1, index, index + 1]
        for index in dict.fromkeys(seeds):
            if len(measured) >= limit or proven():
                break
            if 0 <= index < total:
                measure(index)
        intervals = []

        def add_interval(left, right):
            if right - left <= 1:
                return
            transition = measured[left]['feasible'] != measured[right]['feasible']
            proximity = -right if maximize else left
            heapq.heappush(intervals, (not transition, -(right - left), proximity, left, right))

        ordered = sorted(measured)
        for left, right in zip(ordered, ordered[1:]):
            add_interval(left, right)
        while intervals and len(measured) < limit and not proven():
            *_, left, right = heapq.heappop(intervals)
            # Worse prices cannot improve the chosen objective. This says
            # nothing about feasibility in unmeasured intervals elsewhere.
            if selected is not None and (right <= selected if maximize else left >= selected):
                continue
            middle = (left + right) // 2
            measure(middle)
            add_interval(left, middle)
            add_interval(middle, right)

    if selected is not None:
        point = measured[selected]
        result.update(status='feasible', recommended_bid=point['bid'],
                      expected_impressions=point['expected_impressions'],
                      expected_spend=point['expected_spend'],
                      cannibalization=point['cannibalization'], report=point['report'],
                      reason=None, best_effort=None)
        result['search']['optimality'] = 'grid' if proven() else 'unresolved'
    elif len(measured) < total:
        result.update(status='search_exhausted', reason='max_evaluations_reached')
        result['search']['optimality'] = 'unresolved'
    if result['status'] == 'infeasible' and params.get('allow_counter_offer', False):
        # A counter offer relaxes only min_impressions. All other constraints
        # still apply. The midpoint need not belong to the search grid.
        midpoint = float((lo + hi) / 2)
        point = next((p for p in measured.values() if p['bid'] == midpoint), None)
        if point is None:
            point = evaluate_bid(params, midpoint)
            result['search']['evaluations'] += 1
            result['search']['evaluated_bids'].append(midpoint)
        guaranteed = int(Decimal(point['expected_impressions']) * (
            1 - Decimal(str(params.get('counter_offer_margin_percent', 10))) / 100))
        if point['admissible'] and guaranteed > 0:
            result.update(status='counter_offer', recommended_bid=point['bid'],
                          expected_impressions=point['expected_impressions'],
                          expected_spend=point['expected_spend'],
                          cannibalization=point['cannibalization'], report=point['report'],
                          guaranteed_impressions=guaranteed)
    return result
