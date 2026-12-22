"""Plot the LP forecast, plan-capped delivery and seasonal pacing."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.input.read_text())
    rows = [row for row in report['results'] if row['method'] == 'grid' and row['policy'] == 'plan_capped']
    forecast = [row['forecast']['expected_impressions'] for row in rows]
    actual = [row['summary']['mean_impressions'] for row in rows]
    lower = [value - row['summary']['min_impressions'] for value, row in zip(actual, rows)]
    upper = [row['summary']['max_impressions'] - value for value, row in zip(actual, rows)]
    paced = {row['scenario']: row for row in report['results']
             if row['method'] == 'grid' and row['policy'] == 'seasonal_pacing'}
    paced_actual = [paced[row['scenario']]['summary']['mean_impressions'] for row in rows]
    paced_lower = [value - paced[row['scenario']]['summary']['min_impressions']
                   for value, row in zip(paced_actual, rows)]
    paced_upper = [paced[row['scenario']]['summary']['max_impressions'] - value
                   for value, row in zip(paced_actual, rows)]
    positions = list(range(len(rows)))
    fig, axis = plt.subplots(figsize=(13, 9))
    axis.barh([p - 0.25 for p in positions], forecast, height=0.24, label='LP forecast', color='#4c78a8')
    axis.barh(positions, actual, height=0.24, label='LP plan cap, mean',
              xerr=[lower, upper], capsize=3, color='#f28e2b')
    axis.barh([p + 0.25 for p in positions], paced_actual, height=0.24, label='Seasonal pacing, mean',
              xerr=[paced_lower, paced_upper], capsize=3, color='#59a14f')
    for pos, predicted, delivered, paced_value in zip(positions, forecast, actual, paced_actual):
        axis.text(max(predicted, delivered, paced_value) + 60, pos, f'{predicted} / {delivered:.0f} / {paced_value:.0f}', va='center', fontsize=9)
    axis.set_yticks(positions, [row['scenario'] for row in rows])
    axis.invert_yaxis()
    axis.set_xlabel('Selected campaign impressions')
    axis.set_xlim(0, max(forecast) * 1.35)
    axis.set_title(f"Corrected forecast and plan delivery across {len(report['seeds'])} request streams\n"
                   'Lines show the range observed in the simulations')
    axis.legend(loc='lower right')
    axis.grid(axis='x', alpha=0.2)
    fig.tight_layout()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    main()
