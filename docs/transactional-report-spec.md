# Transactional Billing Report — Specification

> Design spec for a report that validates billing transactions end-to-end across LiteLLM's spend pipeline.
> Status: **Spec only** — not yet implemented.

---

## 1. Purpose

Validate that every API call is correctly billed:
- Margin is applied accurately per provider
- Spend is tracked at both key and team level
- Response headers, spend logs, and team/key aggregates reconcile
- No spend leakage, double-counting, or missing transactions

---

## 2. Report Scope

### Time window
Configurable (default: last hour). Report covers all calls within `[start_time, end_time]`.

### Entities covered
- All teams matching configurable prefix filter (default: all teams)
- All keys belonging to those teams
- All API calls made with those keys

### What it validates
| Layer | Data Source | Validates |
|---|---|---|
| Per-call | `x-litellm-response-cost-*` headers | Margin applied correctly for model's provider |
| Per-call | `/spend/logs` entries | Every call has a matching log entry with correct spend |
| Aggregate | `/team/info` → team spend | Team spend = sum of its keys' log entries |
| Aggregate | `/team/info` → key spends | Key spend = sum of that key's log entries |
| Budget | Team/key `max_budget` vs `spend` | Budget status (healthy / warning / exceeded) |

---

## 3. Data Collection

### Phase 1: Snapshot

Capture state at report start:
```
GET /team/list                                    → team_ids
GET /team/info?team_id=X  (for each team)         → team spend, key list, key spends, budget_duration, budget_reset_at, max_budget
GET /spend/logs?start_date=X&end_date=Y           → all spend log entries in window
```

### Phase 2: Enrichment

For each spend log entry, attach:
- Team alias (from team_id lookup)
- Provider (from model → provider mapping)
- Expected margin rate (from `/config/cost_margin_config` at the time of the call)
- Expected total cost = raw_cost × (1 + margin_rate)

### Phase 3: Reconciliation

Cross-check three sources for every call:
1. **Response header cost**: captured at call time (must be collected during testing, not retroactively)
2. **Spend log cost**: from `/spend/logs` entry
3. **Expected cost**: raw_cost × (1 + margin_rate)

---

## 4. Report Sections

### Section A — Summary

```
┌─────────────────────────────────────────────┐
│ BILLING TRANSACTION REPORT                   │
│ Period: 2026-05-16 10:00 → 11:00 UTC         │
│ Generated: 2026-05-16 11:05 UTC               │
├─────────────────────────────────────────────┤
│ Total calls:              1,247              │
│ Total spend (all teams):  $142.38            │
│ Total margin collected:   $18.72 (15.1%)     │
│ Calls with margin error:  0                  │
│ Calls missing log entry:  3 ⚠                │
│ Spend reconciliation:     PASS               │
│ Budget violations:        2 teams ⚠          │
└─────────────────────────────────────────────┘
```

### Section B — Per-Provider Margin Summary

| Provider | Calls | Raw Cost | Margin $ | Margin % | Effective Rate | Status |
|---|---|---|---|---|---|---|
| deepseek | 892 | $82.40 | $8.24 | 10.0% | 10.0% | ✓ |
| custom_openai | 312 | $38.50 | $5.78 | 15.0% | 15.0% | ✓ |
| global (other) | 43 | $2.76 | $0.14 | 5.0% | 5.1% | ✓ |

### Section C — Per-Team Breakdown

For each team:

| Field | Value |
|---|---|
| Team alias | team-pro |
| Team ID | 8dee8a8f-... |
| Budget | $50.00 / 30d (reset: 2026-06-01) |
| Spend this period | $12.47 |
| Spend this window | $3.82 |
| Budget remaining | $37.53 (75.1%) |
| Status | ✓ Healthy |
| Keys | 2 |
| Key: pro-user-1 | spend=$8.21, budget=$25.00, status=✓ |
| Key: pro-user-2 | spend=$4.26, budget=$25.00, status=✓ |
| Models called | deepseek-v4-flash (100%) |
| Margin collected | $0.38 (10.0%) |
| Reconciliation | PASS (headers → logs → aggregate match) |

### Section D — Reconciliation Details

For each anomaly found:

| Type | Call ID | Issue | Expected | Actual | Delta |
|---|---|---|---|---|---|
| MISSING_LOG | req-abc123 | No spend log entry for this call | $0.00156 | N/A | $0.00156 |
| MARGIN_MISMATCH | req-def456 | Margin 12% instead of 10% | $0.00014 | $0.00017 | $0.00003 |
| AGGREGATE_DRIFT | team-max | Team spend ≠ sum of key spends | $45.20 | $45.17 | $0.03 |

### Section E — Budget Status

| Team | Budget | Spend | Remaining | % Used | Warnings |
|---|---|---|---|---|---|
| team-pro | $50.00 | $12.47 | $37.53 | 24.9% | — |
| team-max | $500.00 | $89.30 | $410.70 | 17.9% | — |
| team-budget-test | $0.00001 | $0.00002 | -$0.00001 | 200% | ⚠ OVER BUDGET |
| team-no-budget | unlimited | $40.61 | ∞ | — | — |

### Section F — Anomaly Log

Full detail for every reconciliation failure:
- Timestamp, team, key, model, request_id
- Header cost, log cost, expected cost
- Root cause classification (MARGIN_MISMATCH, MISSING_LOG, DUPLICATE_LOG, AGGREGATE_DRIFT)

---

## 5. Validation Rules

### R1 — Margin Accuracy
```
For each call:
  expected_total = raw_cost × (1 + provider_margin_rate)
  assert |header_cost - expected_total| < 1e-10
```

### R2 — Log Completeness
```
For each call:
  log_entry = find in /spend/logs by request_id or (user_id, model, timestamp)
  assert log_entry exists
  assert |log_entry.spend - header_cost| < 1e-10
```

### R3 — Team Aggregate
```
For each team:
  team_spend_from_logs = sum(log_entry.spend for log_entry in team's entries in window)
  team_spend_from_api   = /team/info → spend
  assert |team_spend_from_logs - team_spend_from_api| < 1e-10
  (Note: /team/info spend is cumulative, not windowed — compare deltas)
```

### R4 — Key Aggregate
```
For each key:
  key_spend_from_logs = sum(log_entry.spend for log_entry in key's entries in window)
  key_spend_from_api   = /team/info → keys → spend
  assert |key_spend_from_logs - key_spend_from_api| < 1e-10
```

### R5 — Team = Sum of Keys
```
For each team:
  team_spend ≈ sum(key.spend for key in team.keys)
  assert |team_spend - sum(key_spends)| < 1e-8
```

---

## 6. Output Format

### Primary: JSON (machine-readable)

```json
{
  "report_metadata": {
    "generated_at": "2026-05-16T11:05:00Z",
    "window_start": "2026-05-16T10:00:00Z",
    "window_end": "2026-05-16T11:00:00Z",
    "version": "1.0"
  },
  "summary": {
    "total_calls": 1247,
    "total_spend": 142.38,
    "total_margin": 18.72,
    "reconciliation_status": "PASS",
    "anomaly_count": 3
  },
  "providers": [
    {"provider": "deepseek", "calls": 892, "raw_cost": 82.40, "margin_dollars": 8.24, "effective_rate": 0.10, "status": "ok"}
  ],
  "teams": [
    {
      "team_alias": "team-pro",
      "team_id": "8dee8a8f-...",
      "max_budget": 50.0,
      "budget_duration": "30d",
      "spend_cumulative": 12.47,
      "spend_window": 3.82,
      "budget_remaining": 37.53,
      "status": "healthy",
      "keys": [
        {"key_alias": "pro-user-1-key", "user_id": "pro-user-1", "spend": 2.15, "max_budget": 25.0, "status": "healthy"}
      ],
      "reconciliation": {"status": "PASS", "anomalies": []}
    }
  ],
  "anomalies": [
    {
      "type": "MISSING_LOG",
      "severity": "warning",
      "request_id": "req-abc123",
      "team": "team-max",
      "key": "max-user-1-key",
      "expected_spend": 0.00156,
      "actual_spend": null,
      "detail": "No matching entry in /spend/logs"
    }
  ]
}
```

### Secondary: Markdown (human-readable)

The JSON report rendered as a formatted Markdown document with tables and status indicators, matching the section structure in §4.

---

## 7. Implementation Notes

### Data freshness
- Spend logs and team/key aggregates have 5–10s write delay
- Schedule report generation ≥ 30s after the end of the window to allow all writes to flush
- Option: include a `data_freshness` field indicating the latest log timestamp found

### Header capture
- `x-litellm-response-cost*` headers are the **source of truth** for per-call cost
- Must be captured at call time — they are NOT available retroactively
- For testing: store headers alongside the request in a local buffer
- For production: the FastAPI backend (`backend/main.py`) should capture headers during proxying and persist them

### Idempotency
- Report generation must be idempotent: running it twice on the same window produces identical output
- Achieved by using `end_time` as an exclusive boundary and ignoring entries with `timestamp >= end_time`

### Performance
- For windows with >10K calls, paginate `/spend/logs` queries
- Cache team info lookups — team_id → alias mapping doesn't change mid-window
- Run provider margin config fetch once at report start

---

## 8. Report Generation Frequency

| Frequency | Use Case |
|---|---|
| **On-demand** | After each test run (test suite calls `report` command) |
| **Hourly** | Operations monitoring |
| **Daily** | Billing reconciliation, budget alerts |
| **Monthly** | Invoice generation prep, margin revenue reporting |

---

## 9. Dependencies

| Dependency | Endpoint | Purpose |
|---|---|---|
| LiteLLM Admin API | `GET /team/list` | Enumerate teams |
| LiteLLM Admin API | `GET /team/info?team_id=X` | Team spend, key spends, budgets |
| LiteLLM Admin API | `GET /spend/logs?start_date=&end_date=&user_id=&team_id=` | Per-call spend audit trail |
| LiteLLM Admin API | `GET /config/cost_margin_config` | Provider margin rates |
| Test harness | Local buffer of call headers | Per-call `x-litellm-response-cost*` headers |
