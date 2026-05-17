#!/usr/bin/env python3
"""Verify team budget status and test DeepSeek calls"""
import socket
import json
import time

LITELLM_HOST = 'litellm-proxy'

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


def get_teams():
    """Get all teams"""
    _, _, body = api_call('GET', '/team/list')
    if not body or not body.strip():
        return []
    teams = json.loads(body)
    return teams if isinstance(teams, list) else []


def get_team_info(team_id):
    """Get detailed team info including spend"""
    _, _, body = api_call('GET', f'/team/info?team_id={team_id}')
    if not body or not body.strip():
        return {}
    return json.loads(body)


def call_model(api_key, model, max_tokens=20):
    """Make a model call"""
    payload = {
        'model': model,
        'messages': [{'role': 'user', 'content': 'Say hello'}],
        'max_tokens': max_tokens
    }
    data = json.dumps(payload).encode()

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

    return status_code, resp_headers, json.loads(body_raw) if body_raw else {}


def load_team_keys():
    """Load saved team keys"""
    try:
        with open('/tmp/team_keys.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def main():
    print("=" * 70)
    print("BUDGET VERIFICATION - Team Status Check")
    print("=" * 70)

    # Get current teams
    teams = get_teams()
    test_teams = [t for t in teams if t.get('team_alias', '').startswith(('team-', 'test-'))]

    print(f"\n{'Team':<20} {'Budget':>12} {'Spend':>15} {'Keys':>6}")
    print("-" * 60)

    for team in test_teams:
        alias = team.get('team_alias', 'unknown')
        team_id = team.get('team_id')
        max_budget = team.get('max_budget', 0) or 0

        # Get team info for spend
        info = get_team_info(team_id)
        team_spend = info.get('team_info', {}).get('spend', 0) or 0
        num_keys = len(info.get('keys', []))

        print(f"{alias:<20} ${max_budget:>10.2f} ${team_spend:>13.8f} {num_keys:>6}")

    # Load keys for testing
    keys = load_team_keys()
    pro_key = keys.get('pro-user-1', {}).get('api_key')
    max_key = keys.get('max-user-1', {}).get('api_key')

    if not pro_key or not max_key:
        print("\n⚠️  No keys found. Run: python test_api.py setup")
        return

    print("\n" + "=" * 70)
    print("TESTING: Make DeepSeek calls and verify budget tracking")
    print("=" * 70)

    # Test 1: Call with team-pro key
    print("\n[Test 1] team-pro - DeepSeek call (500% margin active)")
    code, headers, body = call_model(pro_key, 'deepseek-v4-flash')

    cost = headers.get('x-litellm-response-cost', 'N/A')
    orig = headers.get('x-litellm-response-cost-original', 'N/A')
    margin_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')

    print(f"  Status: {code}")
    print(f"  Cost (with margin): {cost}")
    print(f"  Original cost: {orig}")
    print(f"  Margin %: {margin_pct}")

    time.sleep(2)

    # Get updated team info
    pro_team = [t for t in test_teams if t.get('team_alias') == 'team-pro']
    if pro_team:
        info = get_team_info(pro_team[0]['team_id'])
        spend = info.get('team_info', {}).get('spend', 0)
        print(f"  Updated team spend: ${spend:.8f}")

    # Test 2: Call with team-max key
    print("\n[Test 2] team-max - DeepSeek call (500% margin active)")
    code, headers, body = call_model(max_key, 'deepseek-v4-flash')

    cost = headers.get('x-litellm-response-cost', 'N/A')
    orig = headers.get('x-litellm-response-cost-original', 'N/A')
    margin_pct = headers.get('x-litellm-response-cost-margin-percent', 'N/A')

    print(f"  Status: {code}")
    print(f"  Cost (with margin): {cost}")
    print(f"  Original cost: {orig}")
    print(f"  Margin %: {margin_pct}")

    time.sleep(2)

    # Get updated team info
    max_team = [t for t in test_teams if t.get('team_alias') == 'team-max']
    if max_team:
        info = get_team_info(max_team[0]['team_id'])
        spend = info.get('team_info', {}).get('spend', 0)
        print(f"  Updated team spend: ${spend:.8f}")

    # Test 3: Multiple calls to accumulate spend
    print("\n[Test 3] team-max - 5 more DeepSeek calls")
    max_team_id = max_team[0]['team_id'] if max_team else None

    for i in range(5):
        code, headers, _ = call_model(max_key, 'deepseek-v4-flash', max_tokens=50)
        cost = headers.get('x-litellm-response-cost', '0')
        print(f"  Call {i+1}: status={code}, cost={cost}")
        time.sleep(0.5)

    time.sleep(3)

    if max_team_id:
        info = get_team_info(max_team_id)
        spend = info.get('team_info', {}).get('spend', 0)
        print(f"  Final team-max spend: ${spend:.8f}")

    # Final status
    print("\n" + "=" * 70)
    print("FINAL TEAM STATUS")
    print("=" * 70)

    teams = get_teams()
    test_teams = [t for t in teams if t.get('team_alias', '').startswith(('team-', 'test-'))]

    print(f"\n{'Team':<20} {'Budget':>12} {'Spend':>15} {'Remaining':>15}")
    print("-" * 70)

    for team in test_teams:
        alias = team.get('team_alias', 'unknown')
        team_id = team.get('team_id')
        max_budget = team.get('max_budget', 0) or 0

        info = get_team_info(team_id)
        team_spend = info.get('team_info', {}).get('spend', 0) or 0
        remaining = max_budget - team_spend if max_budget > 0 else float('inf')

        remaining_str = f"${remaining:.8f}" if remaining != float('inf') else "Unlimited"
        print(f"{alias:<20} ${max_budget:>10.2f} ${team_spend:>13.8f} {remaining_str:>15}")


if __name__ == '__main__':
    main()
