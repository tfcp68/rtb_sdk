"""Shared benchmark notation and scenario descriptions."""

SCENARIOS = {
    'control_free': 'Free reallocation. The LP can change every campaign volume (mode 1).',
    'control_fixed': 'Fixed competitor commitments. The LP preserves exactly 3,000 competitor impressions (mode 2).',
    'control_min_volume': 'Mode 3 smoke test with a contractual minimum volume of zero.',
    'equal_bounds': 'Single allowed price of 10 CPM with zero competitors. Tests evaluation at coincident bounds.',
    'maximize_competitor_60': 'Maximize CPM against a competitor at 60 CPM with a 10,000-impression quota.',
    'cannibalization_disconnected': 'Mode 4 with a zero-loss limit. Feasible bids can form disconnected regions.',
    'impossible_target': 'An impression minimum of 9,000 against 6,000 expected Moscow requests.',
    'tolerance_needed': 'A budget of 10 with 10% tolerance gives an effective budget of 11. CPM ranges from 10.5 to 10.9.',
    'traffic_shortage': 'The replay has 6,000 requests against 10,000 forecast. The CPM is fixed at 10.',
    'targeting_shift': 'The Moscow share drops from 60% in the forecast to 30% in replay. The CPM is fixed at 10.',
    'overlapping_targeting': 'The new campaign targets Moscow and young users. Its competitor targets young users in any city.',
    'adaptive_threshold': 'Minimize CPM against a competitor at 60 CPM with a 10,000-impression quota.',
    'seasonal_peak': 'The forecast and replay distribute requests 10% in the first hour and 90% in the second.',
    'single_campaign': 'A single buyer can bid anywhere from 1 to 100 CPM without competition.',
    'many_competitors': 'Five Moscow competitors bid at 5, 15, 30, 60 and 90 CPM, each with a 2,000-impression quota.',
    'broad_targeting': 'The new campaign accepts all cities. The competitor accepts only Moscow.',
    'narrow_targeting': 'The new campaign targets young users in Saint Petersburg, an expected 20% of traffic. The competitor accepts both cities and age groups.',
}


def target_text(campaign):
    targets = campaign.get('targets', {}).get('value', {})
    return ' and '.join(f"{key} ∈ {{{', '.join(values)}}}" for key, values in targets.items()) or 'any tags'


def scenario_description(scenario):
    p = scenario['params']
    competitors = '; '.join(
        f"{key}: {target_text(value)}, CPM {value['cpm']:g}, quota {value['volume']}, "
        f"current_report={p['current_report'].get(key, 0)}"
        for key, value in p['ads'].items()) or 'none'
    age = ' Young and older users each account for 50% of forecast and replay traffic, independently of geography.' if 'age' in p['vocabs'] else ''
    return (
        f"**{scenario.get('description') or SCENARIOS[scenario['name']]}** "
        f"Period: 2024-01-01 00:00–02:00 UTC. The forecast has {p['total_traffic_volume']} requests "
        f"and the replay has {round(p['total_traffic_volume'] * scenario['traffic_ratio'])}. "
        f"Moscow accounts for {p['tag_probabilities']['geo:msk']:.0%} of the forecast and "
        f"{scenario['actual_msk_share']:.0%} of replay traffic. The rest is from Saint Petersburg."
        f"{age} Each request selects uniformly from {scenario['user_count']} possible user IDs. "
        f"New campaign ad_new: {target_text(p['ad'])}, budget {p['max_budget']:g}, "
        f"tolerance {p['budget_tolerance']:g}%, minimum {p['min_impressions']} impressions, "
        f"range {p['min_bid']:g}–{p['max_bid']:g} CPM and objective to {p['bid_direction']} CPM in LP mode {p['mode']}. "
        f"Competitors: {competitors}. "
        f"Hourly forecast and replay split: {'10%/90%' if scenario.get('actual_first_hour_share') == 0.1 else '50%/50%'}. "
        "All campaigns are active throughout the period and have a contractual minimum of zero. "
        "Each campaign is capped at 99,999 impressions per day, with unrestricted per-user frequency and spacing."
    )


def legend(scenarios, bid_tick=0.5) -> list[str]:
    lines = [
        '<a id="guide"></a>', '', '## Algorithms, delivery constraints and scenarios', '',
        '### How the algorithms choose a price', '',
        'Seasonal linear programming (LP) divides traffic into hourly slots and targeting segments. '
        'The allocation maximizes revenue for the given prices, traffic and quotas. At each candidate CPM '
        'the new campaign has an impression cap of `floor(effective budget × 1000 / CPM)`. The effective '
        'budget includes allowed overspend. The LP estimates impressions, spend and competitor losses '
        'relative to `current_report`.', '',
        '| Algorithm | Procedure and guarantees |', '| --- | --- |',
        '| `legacy` | Bisects from `min_bid` to an upper bound limited by `max_bid` and the CPM affordable at the minimum impression goal. Stops at 0.01 CPM. It assumes feasibility changes monotonically, checks impressions and spending, and checks competitor losses in mode 4. It does not evaluate endpoints separately and can return a starting endpoint with an empty report. It checks spending with the budget tolerance but calculates the impression cap without it. |',
        f'| `grid` | Checks prices from `min_bid` at {bid_tick:g} CPM intervals, including `max_bid`. It checks the minimum, effective budget, fixed volumes, `min_vol` and allowable losses. Evaluating in objective order makes the first feasible price optimal on the grid. A proof of infeasibility requires covering the grid, subject to the 10,000-evaluation cap. |',
        f'| `adaptive` | Uses the same {bid_tick:g} CPM grid and constraints. Samples bounds, seven interior points and ticks near competitors’ prices, then bisects remaining intervals, prioritizing feasibility transitions. It skips intervals that cannot improve the best price. The 32-evaluation cap can leave better prices untested (`optimality=unresolved`) or return `search_exhausted` when no feasible price was found. |', '',
        'The CPM remains fixed throughout replay. The search uses the supplied forecast and does not train a model.', '',
        '### Delivery constraints', '',
        '| Policy | Simulation limits |', '| --- | --- |',
        '| `budget_only` | The new campaign has a budget-based impression cap and competitors retain their original quotas. Winner weights come from the LP plan and targeting probabilities. Campaigns may deliver beyond their LP allocations within these caps. |',
        '| `plan_capped` | All campaigns are also capped by their LP allocations. Winner weights remain fixed. Unused impressions cannot increase another campaign beyond its allocation. |',
        '| `seasonal_pacing` | Plan and budget caps still apply. The new campaign also has a cumulative seasonal cap and its weight is updated every 100 requests using deviations from the planned impressions and spend. CPM remains fixed. |', '',
        'SDK filters enforce campaign status, dates, targeting, frequency caps and minimum spacing. These scenarios set no per-user caps.', '',
        'LP modes govern the forecast allocation. Mode 1 allows free reallocation, mode 2 preserves the competitors’ '
        '`current_report` volumes, mode 3 checks `min_vol` and mode 4 caps total competitor impression losses.', '',
        '<a id="scenarios"></a>', '', '### Scenario details', '',
    ]
    scenarios = list(scenarios)
    lines += [f"- [`{scenario['name']}`](#scenario-{scenario['name']})" for scenario in scenarios]
    lines += ['']
    for scenario in scenarios:
        name = scenario['name']
        lines += [f'<a id="scenario-{name}"></a>', '', f'#### `{name}`', '', scenario_description(scenario), '', '[↑ Back to contents](#top)', '']
    lines += [
        '### Metrics and notation', '',
        '**Forecast** is the algorithm’s expected impression count. **Simulation** is the delivered count '
        'after filters. **Min–max** is the observed range across seeds. **Minimum met** is the fraction '
        'of seeds that deliver at least `min_impressions`. **Losses** sum positive shortfalls by competitor '
        'relative to `current_report`. A dash indicates a missing recommendation or measurable LP plan.', '',
        'Compare algorithms under a fixed delivery policy, and compare policies under a fixed algorithm. '
        'The optimization objective is CPM. Payment is impressions × campaign CPM / 1000.', '',
        '[↑ Back to contents](#top)', '',
    ]
    return lines
