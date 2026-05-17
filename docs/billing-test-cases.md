# Multi-Tenant Billing Test Cases

> Comprehensive test plan for LiteLLM budgets, margins, and spend tracking.
> Status: **Design only** — not yet implemented.

---

## T1 — Margin Accuracy

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T1.1 | DeepSeek 10% margin | 1 call to `deepseek-v4-flash` | `x-litellm-response-cost-margin-percent` = 0.1, `cost` = `original` × 1.10 |
| T1.2 | GLM 15% margin | 1 call to `GLM-4.5-Air` | margin-percent = 0.15, `cost` = `original` × 1.15 |
| T1.3 | Global fallback margin | Call a model not matching any named provider | margin-percent = 0.05 (global) |
| T1.4 | Zero margin provider | Set provider margin to 0, call it | `margin-amount` = 0, `cost` = `original` |
| T1.5 | Margin math across N calls | 50 calls, sum header `cost` vs sum `original` + sum `margin-amount` | Match within 1e-10 per call, cumulative within 1e-8 |
| T1.6 | Negative margin (discount) | PATCH `deepseek: -0.05` | `cost` = `original` × 0.95, `margin-percent` = -0.05 |
| T1.7 | Margin > 100% | PATCH `deepseek: 2.0` | `cost` = `original` × 3.0, system accepts |
| T1.8 | Margin on streaming response | Stream a call, collect final headers | Same margin headers present as non-streaming |

---

## T2 — Budget Calculation

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T2.1 | Spend = total cost with margin | 5 calls, sum header costs, wait, query team spend | Team spend ≈ sum of `x-litellm-response-cost` headers |
| T2.2 | Key spend = team spend for single-key team | 5 calls on team with 1 key | Key spend = team spend |
| T2.3 | Key spend independent, team spend cumulative | Team with 2 keys, each makes 5 calls | key1.spend + key2.spend = team.spend |
| T2.4 | Spend tracks different models separately | Key calls deepseek-v4-flash then GLM-4.5-Air | `/spend/logs?user_id=X` shows both models with correct spends |
| T2.5 | Spend on team with no prior activity | Fresh team, query spend | spend = 0, no errors |
| T2.6 | Spend after long idle period | 10 calls, wait 30s, query spend | All spend persisted (no loss) |

---

## T3 — Budget Enforcement

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T3.1 | Key budget exceeded (production) | Key with $0.00001 budget, exceed it | Call returns 429/402 |
| T3.2 | Team budget exceeded (production) | Team with $0.001 budget, key with $999 budget, exceed team budget | Call blocked despite key having budget |
| T3.3 | Both budgets exceeded | Both at limit, call | Blocked on first hit |
| T3.4 | Unlimited key, limited team | Key max_budget=0, team $10, spend $11 | Blocked when team exceeds |
| T3.5 | Limited key, unlimited team | Key $5, team max_budget=0, spend $6 on key | Blocked when key exceeds |
| T3.6 | Budget edge: exactly at limit | Spend until exactly at budget | Call at exactly limit — verify behavior (accept or reject) |
| T3.7 | Budget edge: $0.0001 from limit | Spend to within 1 call of limit, make 1 more call | Last call accepted, next call blocked |

---

## T4 — Budget Reset (duration)

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T4.1 | Daily reset | Set budget_duration=1d, make calls, simulate day boundary | Spend resets to 0 at reset time |
| T4.2 | Monthly reset | budget_duration=30d, calls, cross month boundary | Spend resets at `budget_reset_at` |
| T4.3 | budget_reset_at is correct | Create team with 30d duration | reset_at = start of next month (or now + 30d, depending on implementation) |
| T4.4 | Reset doesn't affect other teams | Reset team A's budget, check team B | Team B spend unchanged |

---

## T5 — Team & Key Lifecycle

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T5.1 | Create team → keys inherit budget_duration | Create team with 30d, create keys without specifying duration | Keys default to team's budget_duration |
| T5.2 | Delete team → keys cascade-deleted | Delete team, try to use its key | Key returns 401 |
| T5.3 | Delete team → spend history retained | Delete team, query `/spend/logs` for its users | Historical spend still queryable |
| T5.4 | Update team models → existing keys restricted | Change team models from [A,B] to [A], call B with existing key | Returns 401 |
| T5.5 | Update team budget → existing keys affected | Raise team budget from $10 to $100, key that was blocked now works | Calls succeed |
| T5.6 | Create key with budget > team budget | Team $10, key $999 | Key effective cap is team $10 |
| T5.7 | Duplicate key_alias | Create two keys with same alias in different teams | Both succeed (aliases scoped to team) |

---

## T6 — Model Access Control

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T6.1 | Team restricted to single model | Team models=[deepseek-v4-flash], call deepseek-v4-flash | 200 |
| T6.2 | Team restricted — call disallowed model | Team models=[deepseek-v4-flash], call GLM-4.5-Air | 401 "team not allowed to access model" |
| T6.3 | Team with no model restriction | Team without models field, call any model | 200 |
| T6.4 | Team with empty models list | Team models=[], call any model | 401 |
| T6.5 | Team models=[*] or wildcard | Test if wildcard exists | Document behavior |
| T6.6 | Model removed from provider but still in team list | Delete model from LiteLLM, call it with team that allows it | Appropriate error (4xx) |

---

## T7 — Runtime Configuration Changes

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T7.1 | PATCH margin → immediate effect | Change deepseek from 10% to 25%, call immediately | Next call shows 25% |
| T7.2 | PATCH margin → affects all teams | Change margin, call from 2 different teams | Both get new margin |
| T7.3 | PATCH margin → partial payload overwrites | Send `{"deepseek": 0.3}` only | `custom_openai` and `global` are removed |
| T7.4 | PATCH margin → restore from saved config | After T7.3, restore full config | All providers back to correct margins |
| T7.5 | PATCH margin → POST not allowed | Try POST to `/config/cost_margin_config` | 405 Method Not Allowed |
| T7.6 | PATCH margin → invalid value | PATCH `{"deepseek": "abc"}` or `{"deepseek": 5}` (out of range) | Error (4xx) or clamping behavior |

---

## T8 — Multi-Tenant Isolation

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T8.1 | Team A spend doesn't affect Team B | Both teams make calls, query each | Spends are independent |
| T8.2 | Team A key cannot access Team B models | team-pro key (deepseek only) tries GLM on team-max | 401 |
| T8.3 | Team A budget exhausted, Team B unaffected | Exhaust team A budget, make call with Team B key | Team B call succeeds |
| T8.4 | Concurrent calls from multiple teams | 3 teams, 10 concurrent calls each | No cross-team spend leakage, no errors |
| T8.5 | Same user_id in different teams | Create key with user_id="same-user" in team-pro and team-max | Each key tracked independently |

---

## T9 — Spend Logs & Audit Trail

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T9.1 | Log entry contains all fields | Query `/spend/logs?user_id=X` | Fields: model, spend, user_id, api_key, request_id, timestamp |
| T9.2 | Logs filterable by user | 2 users, query each | Only that user's entries returned |
| T9.3 | Logs filterable by team | Query `/spend/logs?team_id=X` | Only team entries returned |
| T9.4 | Logs filterable by model | Query with model filter | Only entries for that model |
| T9.5 | Logs filterable by date range | Query with start/end dates | Only entries in range |
| T9.6 | Logs pagination | Query with limit/offset | Respects pagination |
| T9.7 | Log entry spend = `x-litellm-response-cost` | Compare log entry spend to response header | Match |

---

## T10 — Edge Cases & Error Handling

| ID | Test Case | Input | Expected |
|---|---|---|---|
| T10.1 | API call with invalid key format | `sk-!!!invalid!!!` | 401 with clear message |
| T10.2 | API call with empty key | `""` or missing Authorization header | 401 |
| T10.3 | API call with master key | Use `sk-litellm-master` | 200, no budget tracking |
| T10.4 | Nonexistent model | Call `completely-fake-model-999` | 4xx error |
| T10.5 | Model exists but provider down | Call model whose provider API key is invalid | 5xx from provider, spend not deducted |
| T10.6 | Extremely large prompt | 100K token prompt | Cost calculated correctly, no overflow |
| T10.7 | Zero-token response | max_tokens=0 or model returns 0 tokens | Handled gracefully, spend = $0 |
| T10.8 | Rapid-fire identical requests | 100 calls with same content in 5 seconds | No duplicate spend, no errors |
| T10.9 | Team with 100+ keys | Create team with many keys, query team info | All keys returned, no truncation |
| T10.10 | Spend accumulation across restart | Make calls, restart LiteLLM, query spend | Spend persisted |

---

## Test Environment

| Component | Value |
|---|---|
| LiteLLM version | `ghcr.io/berriai/litellm:main-latest` |
| License | Trial (embedded in config.yaml) |
| Models | deepseek-v4-flash, GLM-4.5-Air |
| Margins | deepseek: 10%, custom_openai: 15%, global: 5% |
| Database | PostgreSQL 15 (database: `litellm`) |

---

## Priority Tiers

**P0 (must validate before production):** T1.1–T1.5, T2.1–T2.3, T3.1–T3.5, T8.1–T8.3

**P1 (important for billing integrity):** T1.6–T1.8, T2.4–T2.6, T3.6–T3.7, T5.1–T5.4, T9.1–T9.7

**P2 (nice to have / edge cases):** T4.1–T4.4, T5.5–T5.7, T6.1–T6.6, T7.1–T7.6, T10.1–T10.10
