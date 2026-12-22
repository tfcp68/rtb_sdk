"""Compare the SDK bid search with an exhaustive finite-grid reference.

Run from the repository root with PYTHONPATH=src. This is a synthetic audit,
not a production replacement for forecast_bid or a market-price model.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import math
from pathlib import Path
import platform
from time import perf_counter

from rtb_sdk.balancer.seasonal.balance import (
    seasonal_add_new_balanced_campaign,
    seasonal_balance_traffic,
)
from legacy_forecast import forecast_bid
from rtb_sdk.errors.balancer import BalancerError, ErrorCodes


def ad(ad_id: str, *, volume: int = 5000, cpm: float = 10.0) -> dict:
    return {
        "id": ad_id,
        "targets": {"value": {"geo": ["msk"]}},
        "volume": volume,
        "cpm": cpm,
        "min_vol": 0,
        "ad_frequency_limit": {"value": {"d": 99999}},
    }


def base_params(**overrides) -> dict:
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    params = {
        "period": {"period_start": start, "period_end": start + timedelta(hours=2)},
        "seasonal_context": {
            "mode": "hour_of_day",
            "context": {
                hour: {"weight": 0.5, "user_activity_ratio": {}, "tags_probability": None}
                for hour in range(2)
            },
        },
        "total_traffic_volume": 10000,
        "tag_probabilities": {"geo:msk": 0.6, "geo:spb": 0.4},
        "vocabs": {"geo": ["geo:msk", "geo:spb"]},
        "ad": ad("ad_new"),
        "ads": {"ad_comp": ad("ad_comp")},
        "current_report": {"ad_comp": 3000},
        "max_budget": 100.0,
        "min_impressions": 1000,
        "budget_tolerance": 0.0,
        "bid_direction": "minimize",
        "min_bid": 1.0,
        "max_bid": 100.0,
        "search_accuracy": 0.01,
        "mode": 1,
    }
    params.update(overrides)
    return params


def evaluate(params: dict, bid: float) -> dict:
    """One LP measurement, using effective budget consistently.

    Like the current SDK, the budget-derived quota replaces ad.volume.
    The input ad.min_vol is preserved in all modes, also like the SDK.
    """
    budget = params["max_budget"] * (1 + params.get("budget_tolerance", 0) / 100)
    campaign = {**params["ad"], "cpm": bid, "volume": math.floor(budget * 1000 / bid)}
    ads = {**params.get("ads", {}), campaign["id"]: campaign}
    seasonal = {key: params[key] for key in (
        "period", "seasonal_context", "total_traffic_volume", "tag_probabilities", "vocabs"
    )}
    try:
        if params["mode"] == 2:
            report = seasonal_add_new_balanced_campaign(
                ads, params.get("current_report", {}), seasonal
            )["report"]
        else:
            report = seasonal_balance_traffic(ads, seasonal)
    except BalancerError as exc:
        if exc.error_code != ErrorCodes.NO_SOLUTION:
            raise
        return {"bid": bid, "feasible": False, "reason": "lp_infeasible"}
    impressions = report.get(campaign["id"], 0)
    spend = impressions * bid / 1000
    loss = sum(
        max(0, volume - report.get(ad_id, 0))
        for ad_id, volume in params.get("current_report", {}).items()
        if ad_id != campaign["id"]
    )
    feasible = (
        impressions >= params["min_impressions"]
        and spend <= budget + 1e-9
        and (params["mode"] != 4 or loss <= params["max_cannibalization"])
    )
    return {
        "bid": bid, "impressions": impressions, "spend": spend,
        "total_cannibalization": loss, "feasible": feasible, "report": report,
    }


def grid_search(params: dict, step: float = 0.5) -> dict:
    """Find the optimum on a finite grid, with both bounds included.

    A negative result only rules out this grid, not all real-valued bids.
    Zero-price campaigns are outside this prototype's contract.
    """
    lo, hi = params["min_bid"], params["max_bid"]
    if not all(math.isfinite(v) for v in (lo, hi, step)) or lo <= 0 or hi < lo or step <= 0:
        return {"status": "invalid_input", "selected": None, "evaluations": 0}
    if params["bid_direction"] not in ("minimize", "maximize"):
        return {"status": "invalid_input", "selected": None, "evaluations": 0}
    lower, upper, delta = (Decimal(str(v)) for v in (lo, hi, step))
    count = int((upper - lower) // delta)
    if count > 10000:
        raise ValueError("Reference grid is limited to 10001 regular points")
    bids = [float(lower + index * delta) for index in range(count + 1)]
    if bids[-1] != hi:
        bids.append(hi)
    points = [evaluate(params, bid) for bid in bids]
    feasible = [point for point in points if point["feasible"]]
    selected = None
    if feasible:
        selected = feasible[0] if params["bid_direction"] == "minimize" else feasible[-1]
    return {
        "status": "feasible_on_grid" if selected else "no_feasible_on_grid",
        "selected": selected, "evaluations": len(points),
        "feasible_points": len(feasible),
    }


def cases() -> list[tuple[str, dict, float | None]]:
    return [
        ("control_free", base_params(), 1.0),
        ("control_fixed", base_params(mode=2), 1.0),
        ("control_min_volume", base_params(mode=3), 1.0),
        ("equal_bounds", base_params(ads={}, current_report={}, min_bid=10.0, max_bid=10.0), 10.0),
        ("maximize_competitor_60", base_params(
            ads={"ad_comp": ad("ad_comp", volume=10000, cpm=60)},
            bid_direction="maximize",
        ), 100.0),
        ("cannibalization_disconnected", base_params(mode=4, max_cannibalization=0), 1.0),
        ("impossible_target", base_params(min_impressions=9000, max_bid=50.0), None),
        ("reversed_bounds", base_params(min_bid=20.0, max_bid=10.0), None),
        ("tolerance_needed", base_params(
            ads={}, current_report={}, max_budget=10.0, budget_tolerance=10.0,
            min_bid=10.5, max_bid=10.9,
        ), 10.5),
    ]


def run() -> dict:
    rows = []
    for name, params, expected_bid in cases():
        start = perf_counter()
        try:
            legacy = {"result": forecast_bid(params)}
        except BalancerError as exc:
            legacy = {"error_code": exc.error_code, "message": exc.message}
        grid = grid_search(params)
        selected = grid["selected"]
        assert (selected["bid"] if selected else None) == expected_bid, (name, grid)
        if selected:
            assert selected["feasible"]
            assert params["min_bid"] <= selected["bid"] <= params["max_bid"]
        rows.append({
            "name": name, "params": params, "legacy": legacy, "grid": grid,
            "elapsed_seconds": round(perf_counter() - start, 6),
        })
    return {
        "python": platform.python_version(),
        "scope": "synthetic LP audit; grid step 0.5 CPM plus upper endpoint",
        "cases": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n")
    for row in report["cases"]:
        legacy = row["legacy"].get("result", {})
        selected = row["grid"]["selected"]
        print(f"{row['name']}: SDK={legacy.get('recommended_bid')} / "
              f"{legacy.get('expected_impressions')} impressions; "
              f"grid={selected['bid'] if selected else None} "
              f"({row['grid']['status']})")


if __name__ == "__main__":
    main()
