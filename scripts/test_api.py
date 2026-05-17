import socket
import json
import sys
import os
import time

#LITELLM_HOST = 'litellm-proxy'
LITELLM_HOST = 'localhost'

TEST_RESULTS = []

LONG_PROMPT = (
    "Summarize the following passage in 2-3 concise sentences. "
    "The development of large language models has accelerated "
    "dramatically since 2020, with models growing from millions "
    "to hundreds of billions of parameters. This scaling has "
    "enabled breakthrough capabilities in reasoning, coding, and "
    "creative tasks across multiple industries."
)


def api_call(method, path, body=None):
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
            chunk = sock.recv(4096)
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


def call_model(api_key, model, content=None, max_tokens=20):
    if content is None:
        content = LONG_PROMPT
    data = json.dumps({
        'model': model,
        'messages': [{'role': 'user', 'content': content}],
        'max_tokens': max_tokens
    }).encode()

    request = (
        f"POST /chat/completions HTTP/1.1\r\n"
        f"Host: {LITELLM_HOST}:4000\r\n"
        f"Authorization: Bearer {api_key}\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(data)}\r\n"
        f"Connection: close\r\n\r\n"
    ).encode() + data

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(30)
    sock.connect((LITELLM_HOST, 4000))
    sock.sendall(request)

    response = b''
    try:
        while True:
            chunk = sock.recv(4096)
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


def record_result(test_id, description, status, model, margin_pct, margin_amt, cost, passed, notes=''):
    TEST_RESULTS.append({
        'test_id': test_id,
        'description': description,
        'status_code': status,
        'model': model,
        'margin_percent': margin_pct,
        'margin_amount': margin_amt,
        'cost': cost,
        'passed': passed,
        'notes': notes
    })


def generate_report(label):
    """Generate transactional billing report from LiteLLM API data (JSON)"""
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    os.makedirs('/app/reports', exist_ok=True)

    report = {
        'report_meta': {
            'generated_at': timestamp,
            'label': label,
            'version': '1.0'
        },
        'summary': {},
        'per_provider_margin': {},
        'per_team': [],
        'reconciliation': {},
        'budget_status': [],
        'anomaly_log': [],
        'test_results': TEST_RESULTS
    }

    _, _, body = api_call('GET', '/config/cost_margin_config')
    margin_config = json.loads(body).get('values', {})
    report['per_provider_margin'] = margin_config

    _, _, body = api_call('GET', '/team/list')
    teams = json.loads(body)
    if not isinstance(teams, list):
        teams = []

    test_teams = [t for t in teams if t.get('team_alias', '').startswith('team-')]

    for t in test_teams:
        alias = t.get('team_alias', '')
        tid = t['team_id']
        _, _, tbody = api_call('GET', f'/team/info?team_id={tid}')
        info = json.loads(tbody)

        team_spend = info.get('team_info', {}).get('spend', 0)
        max_budget = t.get('max_budget', 0)

        keys_data = []
        for k in info.get('keys', []):
            keys_data.append({
                'key_alias': k.get('key_alias'),
                'user_id': k.get('user_id'),
                'spend': k.get('spend', 0),
                'max_budget': k.get('max_budget', 0)
            })

        report['per_team'].append({
            'team_alias': alias,
            'team_id': tid,
            'max_budget': max_budget,
            'team_spend': team_spend,
            'keys': keys_data,
            'key_spend_sum': sum(k['spend'] for k in keys_data)
        })

        budget_remaining = max_budget - team_spend if max_budget > 0 else None
        report['budget_status'].append({
            'team_alias': alias,
            'max_budget': max_budget,
            'current_spend': team_spend,
            'remaining': budget_remaining,
            'percent_used': (team_spend / max_budget * 100) if max_budget > 0 else 0
        })

        key_sum = sum(k['spend'] for k in keys_data)
        diff = abs(team_spend - key_sum)
        report['reconciliation'][alias] = {
            'team_spend': team_spend,
            'key_spend_sum': key_sum,
            'difference': diff,
            'matches': diff < 0.000001
        }

    report['summary'] = {
        'total_teams': len(test_teams),
        'total_team_spend': sum(t['team_spend'] for t in report['per_team']),
        'total_key_spend': sum(
            k['spend'] for t in report['per_team'] for k in t['keys']
        ),
        'teams_over_budget': sum(
            1 for t in report['budget_status']
            if t['max_budget'] > 0 and t['current_spend'] > t['max_budget']
        ),
        'total_tests': len(TEST_RESULTS),
        'tests_passed': sum(1 for r in TEST_RESULTS if r['passed']),
        'tests_failed': sum(1 for r in TEST_RESULTS if not r['passed'])
    }

    for team in report['per_team']:
        alias = team['team_alias']
        if team['key_spend_sum'] < 0.000001 and abs(team['team_spend']) < 0.000001:
            report['anomaly_log'].append({
                'team': alias,
                'type': 'zero_spend_all',
                'detail': 'No spend recorded on team or any key'
            })
        rec = report['reconciliation'].get(alias, {})
        if rec and not rec.get('matches', True):
            report['anomaly_log'].append({
                'team': alias,
                'type': 'spend_mismatch',
                'team_spend': rec['team_spend'],
                'key_spend_sum': rec['key_spend_sum'],
                'difference': rec['difference']
            })

    filepath = f'/app/reports/{label}_{timestamp}.json'
    with open(filepath, 'w') as f:
        json.dump(report, f, indent=2)
    return filepath


def write_markdown_report(label, json_path):
    """Write human-readable Markdown report with test case IDs"""
    with open(json_path, 'r') as f:
        report = json.load(f)

    md_path = json_path.replace('.json', '.md')
    ts = report['report_meta']['generated_at']
    summary = report['summary']

    lines = []
    lines.append(f"# LLM Router Billing Test Report")
    lines.append(f"")
    lines.append(f"**Label**: `{label}` | **Generated**: `{ts}` | **Version**: 1.0")
    lines.append(f"")

    # ---- Margin Configuration ----
    lines.append(f"## Margin Configuration")
    lines.append(f"")
    lines.append(f"| Provider | Margin |")
    lines.append(f"|----------|--------|")
    for prov, pct in report['per_provider_margin'].items():
        lines.append(f"| `{prov}` | {float(pct)*100:.0f}% |")
    lines.append(f"")

    # ---- Test Results ----
    lines.append(f"## Test Results ({summary['total_tests']} total, {summary['tests_passed']} passed, {summary['tests_failed']} failed)")
    lines.append(f"")
    lines.append(f"| ID | Description | Status | Model | Margin% | Margin$ | Cost$ | Result |")
    lines.append(f"|----|-------------|--------|-------|---------|---------|-------|--------|")

    for r in report['test_results']:
        status_icon = "✅" if r['passed'] else "❌"
        lines.append(
            f"| `{r['test_id']}` | {r['description']} | {r['status_code']} | "
            f"{r['model']} | {r['margin_percent']} | {r['margin_amount']} | "
            f"{r['cost']} | {status_icon} {r['notes']} |"
        )
    lines.append(f"")

    # ---- Per-Team Spend Summary ----
    lines.append(f"## Per-Team Spend Summary")
    lines.append(f"")
    lines.append(f"| Team | Budget | Spend | Remaining | % Used | Status |")
    lines.append(f"|------|--------|-------|-----------|--------|--------|")
    for b in report['budget_status']:
        remaining_str = f"${b['remaining']:.6f}" if b['remaining'] is not None else "unlimited"
        pct_str = f"{b['percent_used']:.4f}%" if b['max_budget'] > 0 else "N/A"
        over = "⚠️ OVER" if (b['remaining'] is not None and b['remaining'] < 0) else "OK"
        lines.append(
            f"| `{b['team_alias']}` | ${b['max_budget']:.2f} | "
            f"${b['current_spend']:.8f} | {remaining_str} | {pct_str} | {over} |"
        )
    lines.append(f"")

    # ---- Per-Key Spend Breakdown ----
    lines.append(f"## Per-Key Spend Breakdown")
    lines.append(f"")
    lines.append(f"| Team | Key Alias | User ID | Spend | Key Budget |")
    lines.append(f"|------|-----------|---------|-------|------------|")
    for team in report['per_team']:
        for k in team['keys']:
            alias = k.get('key_alias') or 'internal'
            team_name = team.get('team_alias') or 'unknown'
            user_id = k.get('user_id') or 'unknown'
            spend = k.get('spend') or 0
            max_budget = k.get('max_budget') or 0
            lines.append(
                f"| `{team_name}` | `{alias}` | "
                f"`{user_id}` | ${spend:.10f} | ${max_budget:.2f} |"
            )
    lines.append(f"")

    # ---- Reconciliation ----
    lines.append(f"## Reconciliation")
    lines.append(f"")
    lines.append(f"| Team | Team Spend | Key Sum | Difference | Match |")
    lines.append(f"|------|-----------|---------|------------|-------|")
    for alias, rec in report['reconciliation'].items():
        match_icon = "✅" if rec['matches'] else "❌"
        lines.append(
            f"| `{alias}` | ${rec['team_spend']:.10f} | "
            f"${rec['key_spend_sum']:.10f} | ${rec['difference']:.10f} | {match_icon} |"
        )
    lines.append(f"")

    # ---- Anomalies ----
    if report['anomaly_log']:
        lines.append(f"## Anomalies")
        lines.append(f"")
        for a in report['anomaly_log']:
            lines.append(f"- **{a.get('team', a.get('type'))}** ({a['type']}): {a.get('detail', str(a))}")
        lines.append(f"")

    # ---- Summary Footer ----
    lines.append(f"---")
    lines.append(f"")
    lines.append(f"**Summary**: {summary['total_teams']} teams, "
                 f"${summary['total_team_spend']:.8f} total team spend, "
                 f"{summary['teams_over_budget']} team(s) over budget")
    lines.append(f"")

    content = '\n'.join(lines)
    with open(md_path, 'w') as f:
        f.write(content)
    print(f"  Markdown report: {md_path}")
    return md_path


# ---- Commands ----

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'test'

    if cmd == 'cleanup':
        print("=== Full Cleanup: Teams + Internal Users + Keys ===")

        # Delete all test teams
        code, _, body = api_call('GET', '/team/list', None)
        teams = json.loads(body)
        deleted_teams = 0
        if isinstance(teams, list):
            for t in teams:
                alias = t.get('team_alias', '')
                if any(alias.startswith(p) for p in ['team-', 'test-', 'edge-']) or alias == 'A-Team':
                    code, _, _ = api_call('POST', '/team/delete', {'team_ids': [t['team_id']]})
                    print(f"  Deleted team: {alias} ({code})")
                    deleted_teams += 1
        print(f"  Teams deleted: {deleted_teams}")

        # Delete internal test users
        code, _, body = api_call('GET', '/user/list', None)
        users_data = json.loads(body)
        deleted_users = 0
        if isinstance(users_data, dict) and 'users' in users_data:
            for u in users_data['users']:
                uid = u.get('user_id', '')
                if uid.startswith('internal-') or uid.startswith('pro-') or uid.startswith('max-') or uid.startswith('budget-') or uid.startswith('nobudget-'):
                    code, _, _ = api_call('POST', '/user/delete', {'user_ids': [uid]})
                    print(f"  Deleted user: {uid} ({code})")
                    deleted_users += 1
        print(f"  Users deleted: {deleted_users}")

        if os.path.exists('/tmp/team_keys.json'):
            os.remove('/tmp/team_keys.json')
            print("  Removed: /tmp/team_keys.json")

        print("=== Cleanup complete ===")

    elif cmd == 'create_teams':
        # ---- CREATE TEAMS, INTERNAL USERS, AND KEYS ----

        # First run cleanup
        code, _, body = api_call('GET', '/team/list', None)
        teams = json.loads(body)
        if isinstance(teams, list):
            for t in teams:
                alias = t.get('team_alias', '')
                if any(alias.startswith(p) for p in ['team-', 'test-', 'edge-']) or alias == 'A-Team':
                    code, _, _ = api_call('POST', '/team/delete', {'team_ids': [t['team_id']]})
                    print(f"Deleted old team: {alias} ({code})")

        # ---- Create Teams ----
        code, h, body = api_call('POST', '/team/new', {
            'team_alias': 'team-pro',
            'max_budget': 50.0,
            'budget_duration': '30d',
            'models': ['deepseek-v4-flash']
        })
        pro = json.loads(body)
        print(f"Team: team-pro  id={pro.get('team_id')}  budget=50.0")

        code, h, body = api_call('POST', '/team/new', {
            'team_alias': 'team-max',
            'max_budget': 500.0,
            'budget_duration': '30d',
            'models': ['deepseek-v4-flash', 'GLM-4.5-Air', 'deepseek-chat', 'qwen3.5-plus']
        })
        max_team = json.loads(body)
        print(f"Team: team-max  id={max_team.get('team_id')}  budget=500.0")

        code, h, body = api_call('POST', '/team/new', {
            'team_alias': 'team-budget-test',
            'max_budget': 0.00001,
            'budget_duration': '30d',
            'models': ['deepseek-v4-flash', 'qwen3.5-plus']
        })
        bt = json.loads(body)
        print(f"Team: team-budget-test  id={bt.get('team_id')}  budget=0.00001")

        code, h, body = api_call('POST', '/team/new', {
            'team_alias': 'team-no-budget',
            'max_budget': 0.0,
            'budget_duration': '30d',
            'models': ['deepseek-v4-flash', 'GLM-4.5-Air', 'qwen3.5-plus']
        })
        nb = json.loads(body)
        print(f"Team: team-no-budget  id={nb.get('team_id')}  budget=0.0 (unlimited)")

        generated_keys = {}

        # ---- Internal Users (one per team) ----
        # team-pro: internal-alice
        code, h, body = api_call('POST', '/user/new', {
            'user_id': 'internal-alice',
            'user_alias': 'Alice (Internal)',
            'team_id': pro['team_id'],
            'max_budget': 25.0
        })
        u = json.loads(body)
        key = u.get('key', '')
        print(f"  Internal user: internal-alice -> team-pro  key={key[:25]}...")
        generated_keys['internal-alice-key'] = {'api_key': key, 'user_id': 'internal-alice', 'team': 'team-pro', 'internal': True}

        # team-max: internal-bob
        code, h, body = api_call('POST', '/user/new', {
            'user_id': 'internal-bob',
            'user_alias': 'Bob (Internal)',
            'team_id': max_team['team_id'],
            'max_budget': 250.0
        })
        u = json.loads(body)
        key = u.get('key', '')
        print(f"  Internal user: internal-bob -> team-max  key={key[:25]}...")
        generated_keys['internal-bob-key'] = {'api_key': key, 'user_id': 'internal-bob', 'team': 'team-max', 'internal': True}

        # team-budget-test: internal-charlie
        code, h, body = api_call('POST', '/user/new', {
            'user_id': 'internal-charlie',
            'user_alias': 'Charlie (Internal)',
            'team_id': bt['team_id'],
            'max_budget': 0.00001
        })
        u = json.loads(body)
        key = u.get('key', '')
        print(f"  Internal user: internal-charlie -> team-budget-test  key={key[:25]}...")
        generated_keys['internal-charlie-key'] = {'api_key': key, 'user_id': 'internal-charlie', 'team': 'team-budget-test', 'internal': True}

        # team-no-budget: internal-diana
        code, h, body = api_call('POST', '/user/new', {
            'user_id': 'internal-diana',
            'user_alias': 'Diana (Internal)',
            'team_id': nb['team_id'],
            'max_budget': 999.0
        })
        u = json.loads(body)
        key = u.get('key', '')
        print(f"  Internal user: internal-diana -> team-no-budget  key={key[:25]}...")
        generated_keys['internal-diana-key'] = {'api_key': key, 'user_id': 'internal-diana', 'team': 'team-no-budget', 'internal': True}

        # ---- Additional regular keys (2nd member per team) ----
        # team-pro: pro-user-2
        code, h, body = api_call('POST', '/key/generate', {
            'team_id': pro['team_id'],
            'key_alias': 'pro-user-2-key',
            'user_id': 'pro-user-2',
            'max_budget': 25.0,
            'budget_duration': '30d'
        })
        key = json.loads(body).get('key', '')
        print(f"  Regular key: pro-user-2 -> team-pro  key={key[:25]}...")
        generated_keys['pro-user-2-key'] = {'api_key': key, 'user_id': 'pro-user-2', 'team': 'team-pro', 'internal': False}

        # team-max: max-user-2
        code, h, body = api_call('POST', '/key/generate', {
            'team_id': max_team['team_id'],
            'key_alias': 'max-user-2-key',
            'user_id': 'max-user-2',
            'max_budget': 250.0,
            'budget_duration': '30d'
        })
        key = json.loads(body).get('key', '')
        print(f"  Regular key: max-user-2 -> team-max  key={key[:25]}...")
        generated_keys['max-user-2-key'] = {'api_key': key, 'user_id': 'max-user-2', 'team': 'team-max', 'internal': False}

        # team-budget-test: budget-user-2
        code, h, body = api_call('POST', '/key/generate', {
            'team_id': bt['team_id'],
            'key_alias': 'budget-user-2-key',
            'user_id': 'budget-user-2',
            'max_budget': 0.00001,
            'budget_duration': '30d'
        })
        key = json.loads(body).get('key', '')
        print(f"  Regular key: budget-user-2 -> team-budget-test  key={key[:25]}...")
        generated_keys['budget-user-2-key'] = {'api_key': key, 'user_id': 'budget-user-2', 'team': 'team-budget-test', 'internal': False}

        # team-no-budget: nobudget-user-2
        code, h, body = api_call('POST', '/key/generate', {
            'team_id': nb['team_id'],
            'key_alias': 'nobudget-user-2-key',
            'user_id': 'nobudget-user-2',
            'max_budget': 999.0,
            'budget_duration': '30d'
        })
        key = json.loads(body).get('key', '')
        print(f"  Regular key: nobudget-user-2 -> team-no-budget  key={key[:25]}...")
        generated_keys['nobudget-user-2-key'] = {'api_key': key, 'user_id': 'nobudget-user-2', 'team': 'team-no-budget', 'internal': False}

        with open('/tmp/team_keys.json', 'w') as f:
            json.dump(generated_keys, f, indent=2)
        print(f"\nSaved {len(generated_keys)} keys (4 internal + 4 regular) to /tmp/team_keys.json")

    elif cmd == 'run_tests':
        TEST_RESULTS = []

        def get_teams():
            _, _, body = api_call('GET', '/team/list', None)
            teams_data = json.loads(body)
            teams = {}
            for t in teams_data if isinstance(teams_data, list) else []:
                alias = t.get('team_alias', '')
                if alias not in teams:
                    teams[alias] = t
            return teams

        def get_team_keys(team_alias):
            with open('/tmp/team_keys.json', 'r') as f:
                all_keys = json.load(f)
            return [v for v in all_keys.values() if v['team'] == team_alias]

        def get_team_spend(team_id):
            _, _, body = api_call('GET', f'/team/info?team_id={team_id}', None)
            info = json.loads(body)
            return info.get('team_info', {}).get('spend', 0)

        def get_user_spend(team_id, user_id):
            _, _, body = api_call('GET', f'/team/info?team_id={team_id}', None)
            info = json.loads(body)
            for k in info.get('keys', []):
                if k.get('user_id') == user_id:
                    return k.get('spend', 0)
            return 0

        print("=" * 60)
        print("TEST SUITE: Margins, Spend Tracking, Budget Monitoring")
        print("=" * 60)

        api_call('PATCH', '/config/cost_margin_config', {
            'deepseek': 0.10,
            'custom_openai': 0.20,
            'global': 0.05
        })

        teams = get_teams()
        if not teams:
            print("ERROR: No teams found. Run create_teams first.")
            sys.exit(1)

        # ---- T1: team-pro (DeepSeek only, 10% margin) ----
        print("\n--- T1: team-pro - DeepSeek 10% margin ---")
        pro_keys = get_team_keys('team-pro')
        if pro_keys:
            key = pro_keys[0]['api_key']
            for i in range(3):
                tid = f"T1.{i+1}"
                code, headers, body = call_model(key, 'deepseek-v4-flash')
                m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
                m_amt = headers.get('x-litellm-response-cost-margin-amount', 'N/A')
                cost = headers.get('x-litellm-response-cost', 'N/A')
                try:
                    tpass = code == 200 and abs(float(m_pct) - 0.1) < 0.001
                except:
                    tpass = False
                record_result(tid, 'team-pro DeepSeek call', code, 'deepseek-v4-flash', m_pct, m_amt, cost, tpass)
                print(f"  [{tid}] status={code} margin%={m_pct} margin$={m_amt} cost={cost} {'PASS' if tpass else 'FAIL'}")
            print(f"  team-pro total spend: ${get_team_spend(teams['team-pro']['team_id']):.8f}")

        # ---- T2: team-max (mixed models) ----
        print("\n--- T2: team-max - Mixed margins ---")
        max_keys = get_team_keys('team-max')
        if max_keys:
            key = max_keys[0]['api_key']
            call_idx = 0

            # T2.1-T2.3: DeepSeek 10%
            print("  DeepSeek calls (expect 10%):")
            for i in range(3):
                call_idx += 1
                tid = f"T2.{call_idx}"
                code, headers, body = call_model(key, 'deepseek-v4-flash')
                m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
                m_amt = headers.get('x-litellm-response-cost-margin-amount', 'N/A')
                cost = headers.get('x-litellm-response-cost', 'N/A')
                try:
                    tpass = code == 200 and abs(float(m_pct) - 0.1) < 0.001
                except:
                    tpass = False
                record_result(tid, 'team-max DeepSeek call', code, 'deepseek-v4-flash', m_pct, m_amt, cost, tpass)
                print(f"    [{tid}] status={code} margin%={m_pct} margin$={m_amt} cost={cost} {'PASS' if tpass else 'FAIL'}")

            # T2.4-T2.6: GLM 20%
            print("  GLM calls (expect 20%):")
            for i in range(3):
                call_idx += 1
                tid = f"T2.{call_idx}"
                code, headers, body = call_model(key, 'GLM-4.5-Air')
                m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
                m_amt = headers.get('x-litellm-response-cost-margin-amount', 'N/A')
                cost = headers.get('x-litellm-response-cost', 'N/A')
                try:
                    tpass = code == 200 and abs(float(m_pct) - 0.20) < 0.001
                except:
                    tpass = False
                record_result(tid, 'team-max GLM call', code, 'GLM-4.5-Air', m_pct, m_amt, cost, tpass)
                print(f"    [{tid}] status={code} margin%={m_pct} margin$={m_amt} cost={cost} {'PASS' if tpass else 'FAIL'}")

            print(f"  team-max total spend: ${get_team_spend(teams['team-max']['team_id']):.8f}")
            for k in max_keys:
                spend = get_user_spend(teams['team-max']['team_id'], k['user_id'])
                print(f"  {k['user_id']} spend: ${spend:.8f}")

        # ---- T3: qwen3.5-plus (20% margin) ----
        print("\n--- T3: team-max - qwen3.5-plus 20% margin ---")
        if max_keys:
            for i in range(3):
                tid = f"T3.{i+1}"
                code, headers, body = call_model(max_keys[0]['api_key'], 'qwen3.5-plus')
                m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
                m_amt = headers.get('x-litellm-response-cost-margin-amount', 'N/A')
                cost = headers.get('x-litellm-response-cost', 'N/A')
                try:
                    tpass = code == 200 and abs(float(m_pct) - 0.20) < 0.001
                except:
                    tpass = False
                record_result(tid, 'team-max qwen3.5-plus call', code, 'qwen3.5-plus', m_pct, m_amt, cost, tpass)
                print(f"  [{tid}] status={code} margin%={m_pct} margin$={m_amt} cost={cost} {'PASS' if tpass else 'FAIL'}")

        # ---- T4: team-budget-test (spend accumulation) ----
        print("\n--- T4: team-budget-test - Spend accumulation ---")
        print("  Note: LiteLLM spend is async/batched. Budget enforcement is NOT per-request.")
        bt_keys = get_team_keys('team-budget-test')
        if bt_keys:
            key = bt_keys[0]['api_key']
            for i in range(12):
                tid = f"T4.{i+1}"
                code, headers, body = call_model(key, 'deepseek-v4-flash')
                cost = headers.get('x-litellm-response-cost', 'N/A')
                record_result(tid, 'team-budget-test accumulation call', code, 'deepseek-v4-flash', 'N/A', 'N/A', cost, code == 200)
                print(f"  [{tid}] status={code} cost={cost}")
                time.sleep(0.3)
                spend_now = get_team_spend(teams['team-budget-test']['team_id'])
                if spend_now > teams['team-budget-test']['max_budget']:
                    print(f"  Spend ${spend_now:.8f} exceeds budget ${teams['team-budget-test']['max_budget']} but LiteLLM still accepts")
                    break

        # Post-test spend sync
        print("\nWaiting 5s for spend tracking to sync...")
        time.sleep(5)

        print("\n--- Post-test spend verification ---")
        for alias in ['team-pro', 'team-max', 'team-budget-test', 'team-no-budget']:
            if alias in teams:
                spend = get_team_spend(teams[alias]['team_id'])
                print(f"  {alias}: ${spend:.8f}")
                _, _, body = api_call('GET', f'/team/info?team_id={teams[alias]["team_id"]}', None)
                info = json.loads(body)
                for k in info.get('keys', []):
                    print(f"    Key {k.get('key_alias')}: user={k.get('user_id')} spend=${k.get('spend', 0):.10f}")

        # Generate reports
        print("\n--- Generating reports ---")
        json_path = generate_report('run_tests')
        write_markdown_report('run_tests', json_path)

        print("\n" + "=" * 60)
        print("TEST SUITE COMPLETE")
        print("=" * 60)

    elif cmd == 'edge_cases':
        TEST_RESULTS = []

        def get_teams():
            _, _, body = api_call('GET', '/team/list', None)
            teams_data = json.loads(body)
            teams = {}
            for t in teams_data if isinstance(teams_data, list) else []:
                if t.get('team_alias', '') not in teams:
                    teams[t.get('team_alias', '')] = t
            return teams

        def get_team_keys(team_alias):
            with open('/tmp/team_keys.json', 'r') as f:
                all_keys = json.load(f)
            return [v for v in all_keys.values() if v['team'] == team_alias]

        print("=" * 60)
        print("EDGE CASE TESTS")
        print("=" * 60)

        teams = get_teams()
        pro_keys = get_team_keys('team-pro')
        max_keys = get_team_keys('team-max')
        nb_keys = get_team_keys('team-no-budget')

        # ---- E1: Invalid API key → 401 ----
        print("\n--- E1: Invalid API key ---")
        code, headers, body = call_model('sk-invalid-key-xxxxx', 'deepseek-v4-flash')
        err = json.loads(body) if body else {}
        tpass = code == 401
        record_result('E1', 'Invalid API key rejected', code, 'deepseek-v4-flash', 'N/A', 'N/A', 'N/A', tpass,
                      err.get('error', {}).get('message', '')[:60])
        print(f"  Status: {code} (expect 401) {'PASS' if tpass else 'FAIL'}")

        # ---- E2: Model not in team's allowed list ----
        print("\n--- E2: Model access control (team-pro DeepSeek only, try GLM) ---")
        if pro_keys:
            code, headers, body = call_model(pro_keys[0]['api_key'], 'GLM-4.5-Air')
            err = json.loads(body) if body else {}
            tpass = code in (400, 401, 403)
            record_result('E2', 'Model access denied (not in team allowlist)', code, 'GLM-4.5-Air', 'N/A', 'N/A', 'N/A', tpass,
                          err.get('error', {}).get('message', '')[:60])
            print(f"  Status: {code} {'PASS' if tpass else 'FAIL'}")
        else:
            record_result('E2', 'Model access denied (not in team allowlist)', 'SKIP', 'GLM-4.5-Air', 'N/A', 'N/A', 'N/A', False, 'No pro keys')
            print("  SKIP: No team-pro keys")

        # ---- E3: Nonexistent model ----
        print("\n--- E3: Nonexistent model ---")
        if pro_keys:
            code, headers, body = call_model(pro_keys[0]['api_key'], 'nonexistent-model-xyz')
            err = json.loads(body) if body else {}
            tpass = code >= 400
            record_result('E3', 'Nonexistent model rejected', code, 'nonexistent-model-xyz', 'N/A', 'N/A', 'N/A', tpass)
            print(f"  Status: {code} (expect 4xx/5xx) {'PASS' if tpass else 'FAIL'}")

        # ---- E4: Unlimited budget team ----
        print("\n--- E4: Unlimited budget team (team-no-budget, max_budget=0) ---")
        if nb_keys:
            code, headers, body = call_model(nb_keys[0]['api_key'], 'deepseek-v4-flash')
            cost = headers.get('x-litellm-response-cost', 'N/A')
            m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
            tpass = code == 200
            record_result('E4', 'Unlimited budget team call succeeds', code, 'deepseek-v4-flash', m_pct, 'N/A', cost, tpass)
            print(f"  Status: {code} cost={cost} margin%={m_pct} {'PASS' if tpass else 'FAIL'}")

        # ---- E5: Runtime margin update via PATCH ----
        print("\n--- E5: Runtime margin update (PATCH /config/cost_margin_config) ---")
        code, _, body = api_call('GET', '/config/cost_margin_config')
        original = json.loads(body)
        print(f"  Original: {json.dumps(original.get('values', {}))}")

        code, _, body = api_call('PATCH', '/config/cost_margin_config', {'deepseek': 0.25})
        updated = json.loads(body)
        patch_ok = code == 200 and updated.get('values', {}).get('deepseek') == 0.25

        if nb_keys:
            code, headers, body = call_model(nb_keys[0]['api_key'], 'deepseek-v4-flash')
            m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
            m_amt = headers.get('x-litellm-response-cost-margin-amount', 'N/A')
            cost = headers.get('x-litellm-response-cost', 'N/A')
            margin_ok = m_pct == '0.25'
            record_result('E5', 'Runtime margin PATCH applied to deepseek=25%', code, 'deepseek-v4-flash', m_pct, m_amt, cost,
                          patch_ok and margin_ok)
            print(f"  PATCH={patch_ok} margin_ok={margin_ok} margin%={m_pct} {'PASS' if patch_ok and margin_ok else 'FAIL'}")

        # Restore original margins
        code, _, _ = api_call('PATCH', '/config/cost_margin_config', {
            'deepseek': 0.10,
            'custom_openai': 0.20,
            'global': 0.05
        })
        print(f"  Restored margins: {code}")

        # ---- E6: Cross-team margin isolation ----
        print("\n--- E6: Cross-team margin isolation ---")
        if nb_keys and max_keys:
            code1, h1, b1 = call_model(nb_keys[0]['api_key'], 'deepseek-v4-flash')
            m1 = h1.get('x-litellm-response-cost-margin-percent', 'N/A')
            code2, h2, b2 = call_model(max_keys[0]['api_key'], 'GLM-4.5-Air')
            m2 = h2.get('x-litellm-response-cost-margin-percent', 'N/A')
            try:
                tpass = abs(float(m1) - 0.1) < 0.001 and abs(float(m2) - 0.20) < 0.001
            except:
                tpass = False
            record_result('E6', 'DeepSeek=10% (nb-team) & GLM=20% (max-team) isolated', code1, 'deepseek/GLM', m1, 'N/A', 'N/A', tpass)
            print(f"  deepseek={m1} GLM={m2} {'PASS' if tpass else 'FAIL'}")

        # ---- E7: Spend/logs per user ----
        print("\n--- E7: Spend/logs per user ---")
        if max_keys:
            k = max_keys[0]
            _, _, body = api_call('GET', f'/spend/logs?user_id={k["user_id"]}', None)
            logs = json.loads(body)
            tpass = isinstance(logs, list) and len(logs) > 0
            log_count = len(logs) if isinstance(logs, list) else 0
            record_result('E7', f'Spend logs for {k["user_id"]}', 200, 'N/A', 'N/A', 'N/A', 'N/A', tpass,
                          f'{log_count} entries')
            print(f"  {k['user_id']}: {log_count} log entries {'PASS' if tpass else 'FAIL'}")

        # ---- E8: Margin math verification ----
        print("\n--- E8: Margin math (original + margin = total) ---")
        if pro_keys:
            code, headers, body = call_model(pro_keys[0]['api_key'], 'deepseek-v4-flash')
            orig = headers.get('x-litellm-response-cost-original', 'N/A')
            total = headers.get('x-litellm-response-cost', 'N/A')
            m_amt = headers.get('x-litellm-response-cost-margin-amount', 'N/A')
            m_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')
            try:
                math_ok = abs(float(total) - (float(orig) + float(m_amt))) < 0.00000001
            except:
                math_ok = False
            record_result('E8', 'original + margin_amount = total cost', code, 'deepseek-v4-flash', m_pct, m_amt, total, math_ok)
            print(f"  original={orig} margin={m_amt} total={total} {'PASS' if math_ok else 'FAIL'}")

        # ---- E9: Budget reset via direct DB (T4 simulate) ----
        print("\n--- E9: Budget reset via PostgreSQL (T4 simulate) ---")
        import psycopg2
        bt_keys = get_team_keys('team-budget-test')
        if bt_keys:
            conn = psycopg2.connect(
                host='postgres', port=5432, dbname='litellm',
                user='postgres', password='postgres'
            )
            cur = conn.cursor()
            bt_team_id = teams['team-budget-test']['team_id']

            cur.execute(
                'SELECT COALESCE(SUM(spend), 0) FROM "LiteLLM_DailyTeamSpend" WHERE team_id = %s',
                (bt_team_id,)
            )
            before = cur.fetchone()[0]

            cur.execute('DELETE FROM "LiteLLM_DailyTeamSpend" WHERE team_id = %s', (bt_team_id,))
            tdel = cur.rowcount
            udel = 0
            for k in bt_keys:
                cur.execute('DELETE FROM "LiteLLM_DailyUserSpend" WHERE user_id = %s', (k['user_id'],))
                udel += cur.rowcount
            cur.execute('DELETE FROM "LiteLLM_SpendLogs" WHERE team_id = %s', (bt_team_id,))
            ldel = cur.rowcount
            conn.commit()

            cur.execute(
                'SELECT COALESCE(SUM(spend), 0) FROM "LiteLLM_DailyTeamSpend" WHERE team_id = %s',
                (bt_team_id,)
            )
            after = cur.fetchone()[0]
            reset_ok = after == 0

            calls_ok = True
            for i in range(3):
                code, headers, body = call_model(bt_keys[0]['api_key'], 'deepseek-v4-flash')
                if code != 200:
                    calls_ok = False
            cur.close()
            conn.close()

            tpass = reset_ok and calls_ok
            record_result('E9', f'Budget reset (deleted {tdel}+{udel}+{ldel} rows), calls still work', 200,
                          'deepseek-v4-flash', 'N/A', 'N/A', 'N/A', tpass,
                          f'before=${before:.10f} after=${after:.10f}')
            print(f"  Deleted: {tdel}T+{udel}U+{ldel}L rows  before=${before:.10f} after=${after:.10f} {'PASS' if tpass else 'FAIL'}")

        # ---- E10: SpendLogs after reset ----
        print("\n--- E10: SpendLogs entries after reset ---")
        if bt_keys:
            print("  Waiting 10s for async SpendLogs flush...")
            time.sleep(10)
            conn = psycopg2.connect(
                host='postgres', port=5432, dbname='litellm',
                user='postgres', password='postgres'
            )
            cur = conn.cursor()
            cur.execute(
                'SELECT COUNT(*), COALESCE(SUM(spend), 0) FROM "LiteLLM_SpendLogs" WHERE team_id = %s',
                (teams['team-budget-test']['team_id'],)
            )
            count, total = cur.fetchone()
            cur.close()
            conn.close()
            tpass = count >= 1
            record_result('E10', 'SpendLogs populated after reset + new calls', 200, 'N/A', 'N/A', 'N/A', 'N/A', tpass,
                          f'{count} entries, ${total:.10f}')
            print(f"  SpendLogs: {count} entries, ${total:.10f} {'PASS' if tpass else 'FAIL'}")

        # Generate reports
        print("\n--- Generating reports ---")
        json_path = generate_report('edge_cases')
        write_markdown_report('edge_cases', json_path)

        print("\n" + "=" * 60)
        print("EDGE CASE TESTS COMPLETE")
        print("=" * 60)

    else:
        print(f"Unknown command: {cmd}")
        print("Commands: test, test_glm, margins, cleanup, create_teams, run_tests, edge_cases")
