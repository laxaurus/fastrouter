#!/usr/bin/env python3
"""
Gateway Operations Report Generator

Generates comprehensive utilization reports for managing LLM gateway operations.
Tracks team budgets, spend patterns, model usage, and provides operational insights.
"""
import socket
import json
import sys
import os
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict, List, Any, Optional

LITELLM_HOST = 'litellm-proxy'
REPORTS_DIR = '/app/reports'

# Model pricing for cost analysis (per 1K tokens)
MODEL_PRICING = {
    'deepseek-v4-flash': {'input': 0.0001, 'output': 0.0002},
    'deepseek-chat': {'input': 0.0005, 'output': 0.0015},
    'deepseek-reasoner': {'input': 0.001, 'output': 0.005},
    'GLM-4.5-Air': {'input': 0.0002, 'output': 0.0004},
    'GLM-4.6V-FlashX': {'input': 0.0003, 'output': 0.0006},
    'qwen3.5-plus': {'input': 0.0008, 'output': 0.002},
}


def api_call(method: str, path: str, body: Any = None) -> tuple:
    """Raw socket-based API call to LiteLLM"""
    data = json.dumps(body).encode() if body else None
    request_line = f"{method} {path} HTTP/1.1\r\n"
    headers = f"Host: {LITELLM_HOST}:4000\r\nAuthorization: Bearer sk-litellm-master\r\nContent-Type: application/json\r\n"
    if data:
        headers += f"Content-Length: {len(data)}\r\n"
        payload = request_line.encode() + headers.encode() + b"Connection: close\r\n\r\n" + data
    else:
        payload = request_line.encode() + headers.encode() + b"Connection: close\r\n\r\n"

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(30)
    sock.connect((LITELLM_HOST, 4000))
    sock.sendall(payload)

    response = b''
    try:
        while True:
            chunk = sock.recv(8192)
            if not chunk:
                break
            response += chunk
    except socket.timeout:
        pass
    sock.close()

    parts = response.split(b'\r\n\r\n', 1)
    headers_raw = parts[0].decode()
    body_raw = parts[1].decode() if len(parts) > 1 else ''

    status_line = headers_raw.split('\r\n')[0]
    status_code = int(status_line.split(' ')[1])

    resp_headers = {}
    for line in headers_raw.split('\r\n')[1:]:
        if ': ' in line:
            k, v = line.split(': ', 1)
            resp_headers[k.lower()] = v

    return status_code, resp_headers, body_raw


def get_all_teams() -> List[Dict]:
    """Get all teams from LiteLLM"""
    _, _, body = api_call('GET', '/team/list')
    if not body:
        return []
    teams = json.loads(body)
    return teams if isinstance(teams, list) else []


def get_team_details(team_id: str) -> Dict:
    """Get detailed team info including keys and spend"""
    _, _, body = api_call('GET', f'/team/info?team_id={team_id}')
    if not body:
        return {}
    return json.loads(body)


def get_spend_logs(
    start_date: str,
    end_date: str,
    team_id: Optional[str] = None,
    user_id: Optional[str] = None
) -> List[Dict]:
    """Get spend logs for a date range"""
    params = f'?start_date={start_date}&end_date={end_date}'
    if team_id:
        params += f'&team_id={team_id}'
    if user_id:
        params += f'&user_id={user_id}'

    _, _, body = api_call('GET', f'/spend/logs{params}')
    if not body:
        return []

    try:
        logs = json.loads(body)
        return logs if isinstance(logs, list) else []
    except:
        return []


def get_margin_config() -> Dict:
    """Get current margin configuration"""
    _, _, body = api_call('GET', '/config/cost_margin_config')
    if not body:
        return {'global': 0.05}
    try:
        return json.loads(body).get('values', {'global': 0.05})
    except:
        return {'global': 0.05}


class GatewayReport:
    """Generates comprehensive gateway utilization reports"""

    def __init__(self, days: int = 7):
        self.days = days
        self.end_date = datetime.now()
        self.start_date = self.end_date - timedelta(days=days)
        self.teams_data = []
        self.spend_logs = []
        self.margin_config = {}

    def collect_data(self):
        """Collect all necessary data for the report"""
        print(f"Collecting data for period: {self.start_date.date()} to {self.end_date.date()}")

        # Get margin config
        self.margin_config = get_margin_config()

        # Get all teams
        teams = get_all_teams()

        # Collect detailed data for each team
        for team in teams:
            team_id = team.get('team_id')
            alias = team.get('team_alias', 'unknown')

            # Skip system teams if needed
            if alias in ['system', 'default']:
                continue

            details = get_team_details(team_id)

            # Get spend logs for this team
            logs = get_spend_logs(
                start_date=self.start_date.strftime('%Y-%m-%d'),
                end_date=self.end_date.strftime('%Y-%m-%d'),
                team_id=team_id
            )

            team_data = {
                'team_id': team_id,
                'alias': alias,
                'max_budget': team.get('max_budget', 0) or 0,
                'budget_duration': team.get('budget_duration', '30d'),
                'budget_reset_at': team.get('budget_reset_at', ''),
                'models': team.get('models', []),
                'total_spend': details.get('team_info', {}).get('spend', 0) or 0,
                'keys': details.get('keys', []),
                'logs': logs,
                'metadata': team.get('metadata', {}),
            }

            self.teams_data.append(team_data)

        print(f"Collected data for {len(self.teams_data)} teams")

    def analyze_team(self, team: Dict) -> Dict:
        """Analyze a single team's utilization"""
        logs = team.get('logs', [])
        max_budget = team.get('max_budget', 0)
        total_spend = team.get('total_spend', 0)

        # Calculate metrics
        total_calls = len(logs)
        total_tokens = sum(log.get('total_tokens', 0) for log in logs)
        prompt_tokens = sum(log.get('prompt_tokens', 0) for log in logs)
        completion_tokens = sum(log.get('completion_tokens', 0) for log in logs)

        # Spend in period
        period_spend = sum(log.get('spend', 0) for log in logs)

        # Model breakdown
        model_usage = defaultdict(lambda: {'calls': 0, 'spend': 0, 'tokens': 0})
        for log in logs:
            model = log.get('model', 'unknown')
            model_usage[model]['calls'] += 1
            model_usage[model]['spend'] += log.get('spend', 0)
            model_usage[model]['tokens'] += log.get('total_tokens', 0)

        # Daily breakdown
        daily_usage = defaultdict(lambda: {'calls': 0, 'spend': 0})
        for log in logs:
            day = log.get('startTime', '')[:10]  # YYYY-MM-DD
            if day:
                daily_usage[day]['calls'] += 1
                daily_usage[day]['spend'] += log.get('spend', 0)

        # Calculate utilization
        if max_budget > 0:
            utilization_pct = (total_spend / max_budget) * 100
            days_into_period = (datetime.now() - datetime.fromisoformat(
                team.get('budget_reset_at', datetime.now().isoformat()).replace('Z', '+00:00')
            ).replace(tzinfo=None)).days if team.get('budget_reset_at') else self.days

            # Projected spend
            if days_into_period > 0:
                daily_avg = total_spend / days_into_period
                days_in_budget_period = self._parse_budget_duration(team.get('budget_duration', '30d'))
                projected_spend = daily_avg * days_in_budget_period
            else:
                projected_spend = total_spend

            budget_status = self._get_budget_status(utilization_pct, projected_spend, max_budget)
        else:
            utilization_pct = 0
            projected_spend = total_spend
            budget_status = 'unlimited'

        # Key analysis
        key_count = len(team.get('keys', []))
        active_keys = len([k for k in team.get('keys', []) if k.get('spend', 0) > 0])

        return {
            'team_id': team.get('team_id'),
            'alias': team.get('alias'),
            'max_budget': max_budget,
            'total_spend': total_spend,
            'period_spend': period_spend,
            'utilization_pct': utilization_pct,
            'projected_spend': projected_spend,
            'budget_status': budget_status,
            'total_calls': total_calls,
            'total_tokens': total_tokens,
            'prompt_tokens': prompt_tokens,
            'completion_tokens': completion_tokens,
            'avg_cost_per_call': period_spend / total_calls if total_calls > 0 else 0,
            'avg_tokens_per_call': total_tokens / total_calls if total_calls > 0 else 0,
            'model_breakdown': dict(model_usage),
            'daily_usage': dict(daily_usage),
            'key_count': key_count,
            'active_keys': active_keys,
            'models_allowed': team.get('models', []),
        }

    def _parse_budget_duration(self, duration: str) -> int:
        """Parse budget duration string to days"""
        if not duration:
            return 30
        unit = duration[-1].lower()
        value = int(duration[:-1]) if duration[:-1].isdigit() else 30
        if unit == 'd':
            return value
        elif unit == 'h':
            return value / 24
        elif unit == 'w':
            return value * 7
        elif unit == 'm':
            return value * 30
        return 30

    def _get_budget_status(self, utilization_pct: float, projected: float, budget: float) -> str:
        """Determine budget health status"""
        if budget <= 0:
            return 'unlimited'
        if utilization_pct >= 100:
            return 'exhausted'
        if utilization_pct >= 90:
            return 'critical'
        if utilization_pct >= 75:
            return 'warning'
        if projected > budget:
            return 'projected_overrun'
        if utilization_pct < 10 and projected < budget * 0.5:
            return 'underutilized'
        return 'healthy'

    def generate_report(self) -> Dict:
        """Generate comprehensive gateway report"""
        self.collect_data()

        # Analyze each team
        team_analyses = [self.analyze_team(team) for team in self.teams_data]

        # Overall statistics
        total_budget = sum(t['max_budget'] for t in team_analyses if t['max_budget'] > 0)
        total_spend = sum(t['total_spend'] for t in team_analyses)
        total_calls = sum(t['total_calls'] for t in team_analyses)
        total_tokens = sum(t['total_tokens'] for t in team_analyses)

        # Team status distribution
        status_counts = defaultdict(int)
        for t in team_analyses:
            status_counts[t['budget_status']] += 1

        # Top spenders
        top_spenders = sorted(team_analyses, key=lambda x: x['total_spend'], reverse=True)[:10]

        # Underutilized teams (budget > $100, utilization < 10%)
        underutilized = [
            t for t in team_analyses
            if t['max_budget'] > 100 and t['utilization_pct'] < 10
        ]

        # Critical teams (utilization > 75%)
        critical_teams = [t for t in team_analyses if t['budget_status'] in ['critical', 'exhausted']]

        # Model usage across all teams
        global_model_usage = defaultdict(lambda: {'calls': 0, 'spend': 0, 'tokens': 0})
        for team in team_analyses:
            for model, stats in team.get('model_breakdown', {}).items():
                global_model_usage[model]['calls'] += stats['calls']
                global_model_usage[model]['spend'] += stats['spend']
                global_model_usage[model]['tokens'] += stats['tokens']

        # Recommendations
        recommendations = self._generate_recommendations(team_analyses)

        report = {
            'metadata': {
                'generated_at': datetime.now().isoformat(),
                'period_days': self.days,
                'start_date': self.start_date.isoformat(),
                'end_date': self.end_date.isoformat(),
                'margin_config': self.margin_config,
            },
            'summary': {
                'total_teams': len(team_analyses),
                'total_budget': total_budget,
                'total_spend': total_spend,
                'total_calls': total_calls,
                'total_tokens': total_tokens,
                'overall_utilization_pct': (total_spend / total_budget * 100) if total_budget > 0 else 0,
                'avg_cost_per_call': total_spend / total_calls if total_calls > 0 else 0,
                'status_distribution': dict(status_counts),
            },
            'team_details': team_analyses,
            'top_spenders': top_spenders,
            'critical_teams': critical_teams,
            'underutilized_teams': underutilized,
            'global_model_usage': dict(global_model_usage),
            'recommendations': recommendations,
        }

        return report

    def _generate_recommendations(self, team_analyses: List[Dict]) -> List[Dict]:
        """Generate operational recommendations"""
        recommendations = []

        for team in team_analyses:
            alias = team.get('alias')

            # Critical budget
            if team['budget_status'] == 'critical':
                recommendations.append({
                    'priority': 'high',
                    'team': alias,
                    'type': 'budget',
                    'message': f"Team '{alias}' at {team['utilization_pct']:.1f}% budget utilization",
                    'action': f"Increase budget or request usage reduction",
                    'current_spend': team['total_spend'],
                    'max_budget': team['max_budget'],
                })

            # Projected overrun
            if team['budget_status'] == 'projected_overrun':
                recommendations.append({
                    'priority': 'high',
                    'team': alias,
                    'type': 'projection',
                    'message': f"Team '{alias}' projected to exceed budget",
                    'action': f"Review usage patterns or increase budget",
                    'projected_spend': team['projected_spend'],
                    'max_budget': team['max_budget'],
                })

            # Underutilized
            if team['budget_status'] == 'underutilized':
                recommendations.append({
                    'priority': 'medium',
                    'team': alias,
                    'type': 'optimization',
                    'message': f"Team '{alias}' underutilizing budget ({team['utilization_pct']:.1f}%)",
                    'action': f"Consider reducing allocated budget",
                    'current_spend': team['total_spend'],
                    'max_budget': team['max_budget'],
                })

            # No recent activity
            if team['total_calls'] == 0 and team['max_budget'] > 0:
                recommendations.append({
                    'priority': 'low',
                    'team': alias,
                    'type': 'inactive',
                    'message': f"Team '{alias}' has no activity in reporting period",
                    'action': f"Check if team is still needed",
                })

            # High cost per call
            avg_cost = team.get('avg_cost_per_call', 0)
            if avg_cost > 0.01:  # More than 1 cent per call
                recommendations.append({
                    'priority': 'medium',
                    'team': alias,
                    'type': 'cost',
                    'message': f"Team '{alias}' has high avg cost per call (${avg_cost:.4f})",
                    'action': f"Review model selection (may be using expensive models)",
                    'avg_cost': avg_cost,
                })

        # Sort by priority
        priority_order = {'high': 0, 'medium': 1, 'low': 2}
        recommendations.sort(key=lambda x: priority_order.get(x['priority'], 3))

        return recommendations


def format_currency(value: float) -> str:
    """Format value as currency"""
    if value >= 1000:
        return f"${value:,.2f}"
    elif value >= 1:
        return f"${value:.2f}"
    elif value >= 0.01:
        return f"${value:.4f}"
    else:
        return f"${value:.8f}"


def generate_markdown_report(report: Dict, output_path: str):
    """Generate human-readable Markdown report"""
    meta = report['metadata']
    summary = report['summary']

    lines = []
    lines.append("# Gateway Operations Report")
    lines.append("")
    lines.append(f"**Period**: {meta['start_date'][:10]} to {meta['end_date'][:10]} ({meta['period_days']} days)")
    lines.append(f"**Generated**: {meta['generated_at'][:19]}")
    lines.append("")

    # Executive Summary
    lines.append("## Executive Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Total Teams | {summary['total_teams']} |")
    lines.append(f"| Total Budget | {format_currency(summary['total_budget'])} |")
    lines.append(f"| Total Spend | {format_currency(summary['total_spend'])} |")
    lines.append(f"| Overall Utilization | {summary['overall_utilization_pct']:.1f}% |")
    lines.append(f"| Total API Calls | {summary['total_calls']:,} |")
    lines.append(f"| Total Tokens | {summary['total_tokens']:,} |")
    lines.append(f"| Avg Cost/Call | {format_currency(summary['avg_cost_per_call'])} |")
    lines.append("")

    # Status Distribution
    lines.append("## Budget Status Distribution")
    lines.append("")
    lines.append("| Status | Count | Icon |")
    lines.append("|--------|-------|------|")
    status_icons = {
        'healthy': '✅',
        'warning': '⚠️',
        'critical': '🚨',
        'exhausted': '❌',
        'projected_overrun': '🔮',
        'underutilized': '💤',
        'unlimited': '♾️',
    }
    for status, count in summary['status_distribution'].items():
        icon = status_icons.get(status, '❓')
        lines.append(f"| {status} | {count} | {icon} |")
    lines.append("")

    # Critical Teams
    if report['critical_teams']:
        lines.append("## 🚨 Critical Teams (Action Required)")
        lines.append("")
        lines.append("| Team | Budget | Spend | Utilization | Status |")
        lines.append("|------|--------|-------|-------------|--------|")
        for team in report['critical_teams']:
            lines.append(
                f"| {team['alias']} | {format_currency(team['max_budget'])} | "
                f"{format_currency(team['total_spend'])} | {team['utilization_pct']:.1f}% | "
                f"{team['budget_status']} |"
            )
        lines.append("")

    # Top Spenders
    lines.append("## Top 10 Spenders")
    lines.append("")
    lines.append("| Rank | Team | Spend | Budget | Utilization | Calls | Avg Cost |")
    lines.append("|------|------|-------|--------|-------------|-------|----------|")
    for i, team in enumerate(report['top_spenders'], 1):
        lines.append(
            f"| {i} | {team['alias']} | {format_currency(team['total_spend'])} | "
            f"{format_currency(team['max_budget'])} | {team['utilization_pct']:.1f}% | "
            f"{team['total_calls']:,} | {format_currency(team['avg_cost_per_call'])} |"
        )
    lines.append("")

    # Model Usage
    if report['global_model_usage']:
        lines.append("## Global Model Usage")
        lines.append("")
        lines.append("| Model | Calls | Spend | Tokens | Avg Cost/Call |")
        lines.append("|-------|-------|-------|--------|---------------|")
        sorted_models = sorted(
            report['global_model_usage'].items(),
            key=lambda x: x[1]['spend'],
            reverse=True
        )
        for model, stats in sorted_models:
            avg = stats['spend'] / stats['calls'] if stats['calls'] > 0 else 0
            lines.append(
                f"| {model} | {stats['calls']:,} | {format_currency(stats['spend'])} | "
                f"{stats['tokens']:,} | {format_currency(avg)} |"
            )
        lines.append("")

    # Team Details
    lines.append("## Team Details")
    lines.append("")

    for team in sorted(report['team_details'], key=lambda x: x['total_spend'], reverse=True):
        lines.append(f"### {team['alias']}")
        lines.append("")

        # Basic info
        lines.append("**Budget Status**:")
        lines.append(f"- Max Budget: {format_currency(team['max_budget'])}")
        lines.append(f"- Total Spend: {format_currency(team['total_spend'])}")
        lines.append(f"- Utilization: {team['utilization_pct']:.1f}%")
        lines.append(f"- Status: {team['budget_status']}")
        lines.append("")

        # Usage stats
        lines.append("**Usage Statistics**:")
        lines.append(f"- Total Calls: {team['total_calls']:,}")
        lines.append(f"- Total Tokens: {team['total_tokens']:,}")
        lines.append(f"- Avg Cost/Call: {format_currency(team['avg_cost_per_call'])}")
        lines.append(f"- Avg Tokens/Call: {team['avg_tokens_per_call']:.0f}")
        lines.append(f"- Active Keys: {team['active_keys']}/{team['key_count']}")
        lines.append("")

        # Model breakdown
        if team['model_breakdown']:
            lines.append("**Model Usage**:")
            lines.append("")
            lines.append("| Model | Calls | Spend | Tokens |")
            lines.append("|-------|-------|-------|--------|")
            for model, stats in sorted(team['model_breakdown'].items(), key=lambda x: x[1]['spend'], reverse=True):
                lines.append(f"| {model} | {stats['calls']:,} | {format_currency(stats['spend'])} | {stats['tokens']:,} |")
            lines.append("")

    # Recommendations
    if report['recommendations']:
        lines.append("## Recommendations")
        lines.append("")

        for rec in report['recommendations']:
            priority_emoji = {'high': '🚨', 'medium': '⚠️', 'low': '💡'}.get(rec['priority'], '❓')
            lines.append(f"### {priority_emoji} {rec['team']} - {rec['type'].title()}")
            lines.append("")
            lines.append(f"**Priority**: {rec['priority'].upper()}")
            lines.append("")
            lines.append(f"{rec['message']}")
            lines.append("")
            lines.append(f"**Recommended Action**: {rec['action']}")
            lines.append("")

    # Write file
    content = '\n'.join(lines)
    with open(output_path, 'w') as f:
        f.write(content)

    return output_path


def generate_csv_report(report: Dict, output_path: str):
    """Generate CSV report for spreadsheet analysis"""
    import csv

    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)

        # Header
        writer.writerow([
            'Team', 'Budget', 'Total Spend', 'Utilization %', 'Status',
            'Total Calls', 'Total Tokens', 'Avg Cost/Call', 'Active Keys',
            'Projected Spend', 'Models Used'
        ])

        # Data
        for team in report['team_details']:
            models_used = ', '.join(team.get('model_breakdown', {}).keys())
            writer.writerow([
                team['alias'],
                team['max_budget'],
                team['total_spend'],
                f"{team['utilization_pct']:.2f}",
                team['budget_status'],
                team['total_calls'],
                team['total_tokens'],
                team['avg_cost_per_call'],
                f"{team['active_keys']}/{team['key_count']}",
                team['projected_spend'],
                models_used,
            ])

    return output_path


def main():
    """Main entry point"""
    import argparse

    parser = argparse.ArgumentParser(description='Generate gateway utilization reports')
    parser.add_argument('--days', type=int, default=7, help='Reporting period in days')
    parser.add_argument('--format', choices=['json', 'markdown', 'csv', 'all'], default='all',
                        help='Output format')
    parser.add_argument('--output-dir', default=REPORTS_DIR, help='Output directory')

    args = parser.parse_args()

    # Ensure output directory exists
    os.makedirs(args.output_dir, exist_ok=True)

    # Generate report
    print(f"Generating {args.days}-day gateway operations report...")
    reporter = GatewayReport(days=args.days)
    report = reporter.generate_report()

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    generated_files = []

    # JSON output
    if args.format in ['json', 'all']:
        json_path = os.path.join(args.output_dir, f'gateway_report_{timestamp}.json')
        with open(json_path, 'w') as f:
            json.dump(report, f, indent=2)
        generated_files.append(json_path)
        print(f"  JSON: {json_path}")

    # Markdown output
    if args.format in ['markdown', 'all']:
        md_path = os.path.join(args.output_dir, f'gateway_report_{timestamp}.md')
        generate_markdown_report(report, md_path)
        generated_files.append(md_path)
        print(f"  Markdown: {md_path}")

    # CSV output
    if args.format in ['csv', 'all']:
        csv_path = os.path.join(args.output_dir, f'gateway_report_{timestamp}.csv')
        generate_csv_report(report, csv_path)
        generated_files.append(csv_path)
        print(f"  CSV: {csv_path}")

    # Print summary
    print("\n" + "=" * 70)
    print("REPORT SUMMARY")
    print("=" * 70)
    summary = report['summary']
    print(f"Teams: {summary['total_teams']}")
    print(f"Total Budget: {format_currency(summary['total_budget'])}")
    print(f"Total Spend: {format_currency(summary['total_spend'])}")
    print(f"Utilization: {summary['overall_utilization_pct']:.1f}%")
    print(f"API Calls: {summary['total_calls']:,}")
    print(f"\nStatus Distribution:")
    for status, count in summary['status_distribution'].items():
        print(f"  - {status}: {count}")

    if report['recommendations']:
        print(f"\nRecommendations: {len(report['recommendations'])}")
        high_priority = [r for r in report['recommendations'] if r['priority'] == 'high']
        if high_priority:
            print(f"  🚨 High Priority: {len(high_priority)}")

    print(f"\nFiles generated in: {args.output_dir}")


if __name__ == '__main__':
    main()
