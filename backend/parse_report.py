#!/usr/bin/env python3
"""Parse transactional report JSON to CSV"""
import json
import sys
import csv
from pathlib import Path


def main():
    if len(sys.argv) < 2:
        reports_dir = Path(__file__).parent.parent / 'reports'
        json_files = sorted(reports_dir.glob('*.json'), reverse=True)
        if not json_files:
            print("No reports found in reports/")
            sys.exit(1)
        report_path = json_files[0]
    else:
        report_path = Path(sys.argv[1])

    with open(report_path) as f:
        report = json.load(f)

    writer = csv.writer(sys.stdout)
    writer.writerow([
        'team', 'key_alias', 'user_id', 'key_spend', 'key_max_budget',
        'team_spend', 'team_max_budget', 'budget_remaining', 'budget_status',
        'report_label', 'generated_at'
    ])

    label = report.get('report_meta', {}).get('label', '')
    generated = report.get('report_meta', {}).get('generated_at', '')

    for team in report.get('per_team', []):
        budget_info = next(
            (b for b in report.get('budget_status', [])
             if b['team_alias'] == team['team_alias']),
            {}
        )
        remaining = budget_info.get('remaining')
        if remaining is not None:
            status = 'OVER_BUDGET' if remaining < 0 else 'OK'
            remaining_str = f"{remaining:.10f}"
        else:
            status = 'UNLIMITED'
            remaining_str = 'unlimited'

        for key in team.get('keys', []):
            writer.writerow([
                team['team_alias'],
                key['key_alias'],
                key['user_id'],
                f"{key['spend']:.10f}",
                f"{key['max_budget']:.2f}",
                f"{team['team_spend']:.10f}",
                f"{team['max_budget']:.2f}",
                remaining_str,
                status,
                label,
                generated
            ])


if __name__ == '__main__':
    main()
