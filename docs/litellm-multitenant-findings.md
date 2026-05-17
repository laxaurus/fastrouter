# LiteLLM Multi-Tenant: Budgets, Margins & Spend Tracking

> Findings from testing LiteLLM proxy with teams, per-provider margins, spend tracking, and budget enforcement.
> Test models: `deepseek-v4-flash` (DeepSeek provider), `GLM-4.5-Air` (custom_openai provider).

---

## 1. Margin / Provider Markup

### Where it lives

| Location | Method |
|---|---|
| `litellm-proxy/config.yaml` → `litellm_settings.cost_margin_config` | Set on startup |
| `GET /config/cost_margin_config` | Read runtime values |
| `PATCH /config/cost_margin_config` | Update at runtime (no restart) |
| LiteLLM Admin UI | **Not available** — API or config file only |

### How it works

```
raw_cost = prompt_tokens × input_price + completion_tokens × output_price
margin_amount = raw_cost × margin_rate
total_cost    = raw_cost + margin_amount
```

The total is what gets tracked as spend against budgets. The margin is a **per-provider** percentage; models map to their LiteLLM provider (e.g., `deepseek-v4-flash` → provider `deepseek`, `GLM-4.5-Air` → provider `custom_openai`).

### Response headers (per call)

| Header | Meaning | Example |
|---|---|---|
| `x-litellm-response-cost-original` | Raw provider cost | $1.4224e-06 |
| `x-litellm-response-cost-margin-percent` | Markup rate | 0.10 (10%) |
| `x-litellm-response-cost-margin-amount` | Dollar markup | $1.4224e-07 |
| `x-litellm-response-cost` | **Billed total** | $1.56464e-06 |

Math verified: `total = original + margin_amount` within floating-point precision.

### Runtime PATCH behavior

**PATCH replaces the entire config**, not just the keys you send. Sending `{"deepseek": 0.25}` drops `custom_openai` and `global` entries.

```bash
# Correct: send all keys
PATCH /config/cost_margin_config
{"deepseek": 0.10, "custom_openai": 0.15, "global": 0.05}
```

Margins take effect immediately — next API call uses updated rates.

---

## 2. Budget Hierarchy

Two independent but nested layers:

```
Team budget (max_budget, budget_duration)
  ├── Key "user-A"  (max_budget, budget_duration)  →  spend tracked per-key
  ├── Key "user-B"  (max_budget, budget_duration)
  └── Key "user-C"  (unlimited: max_budget=0)
```

### Budget fields

| Field | Description |
|---|---|
| `max_budget` | Dollar cap. `0` = unlimited. |
| `budget_duration` | Reset period: `1d`, `7d`, `30d`, `1mo`, `1y` |
| `budget_reset_at` | ISO timestamp when counter resets |
| `spend` | Cumulative spend in current period (async, batched) |

### Deduction flow

Both team and key budgets are deducted from the **same `x-litellm-response-cost`** (total with markup per call):

```
Call → total_cost = raw × (1 + margin%)
       ├── deducted from Key spend
       └── deducted from Team spend
```

- If key has $25 budget and team has $50, a $10 spend leaves: key $15, team $40
- Key budgets can be tighter than team (per-user cap) or looser (effectively team-capped)
- `models` field on the team restricts which models members may call

---

## 3. Spend Tracking

### Async / batched writes

Spend is **not written synchronously** per request. Observed delay: 5–10 seconds.

| Source | Latency | Use case |
|---|---|---|
| `x-litellm-response-cost` header | Instant | Per-call cost confirmation |
| `/team/info?team_id=X` → `spend` | 5–10s | Cumulative budget tracking |
| `/spend/logs?user_id=X` | 5–10s | Per-call audit trail with model & spend |

### /spend/logs per user

Returns array of spend entries with `model`, `spend`, `user_id`, `api_key`, `request_id`. Useful for per-user per-model cost breakdown.

---

## 4. Budget Enforcement Gap

**In trial mode, budget enforcement is NOT per-request.**

- Team with `max_budget=0.00001` ($0.00001) accepted 12 consecutive calls, accumulating $0.00001877 (1.87× over budget)
- Team with `max_budget=0` (unlimited) works normally
- Spend is tracked accurately but written asynchronously — enforcement cannot be real-time

For production: real-time enforcement requires a **pre-flight spend check** in the backend (`backend/main.py`) before proxying to LiteLLM. Query `/team/info` or maintain a local spend counter.

---

## 5. Model Access Control

Set via `models` field on team creation:

```json
{"team_alias": "team-pro", "models": ["deepseek-v4-flash"]}
```

- Calls to models outside the allowed list return **HTTP 401** (not 400/403) with message: `"team not allowed to access model"`
- Model list is per-**team**; individual keys inherit team restrictions
- Nonexistent model names are caught by the same mechanism (not in allowlist → 401)

---

## 6. API Quirks

| Quirk | Detail |
|---|---|
| `/key/list` response shape | Returns token hash **strings** when ≤5 keys, **dicts** when >5 keys |
| `/team/list` response shape | Always returns list of team dicts |
| Key cascade-delete | Deleting a team deletes all its keys — no need to delete keys individually |
| PATCH margin semantics | Full replace, not merge. Always send complete config. |

---

## 7. Test Suite

Located at `scripts/test_api.py`. Re-runnable via:

```bash
docker cp scripts/test_api.py llm-router-backend-1:/app/test_api.py
docker exec llm-router-backend-1 python3 /app/test_api.py cleanup
docker exec llm-router-backend-1 python3 /app/test_api.py create_teams
docker exec llm-router-backend-1 python3 /app/test_api.py run_tests
docker exec llm-router-backend-1 python3 /app/test_api.py edge_cases
```

Creates 4 teams (team-pro, team-max, team-budget-test, team-no-budget) with 6 keys total. Tests margin headers, spend accumulation, cross-team isolation, runtime margin PATCH, model access control, and spend log queries.

---

## 8. Provider Mapping (for margin config keys)

| Margin config key | Models mapped to it |
|---|---|
| `deepseek` | `deepseek-v4-flash`, `deepseek-chat`, `deepseek-reasoner`, `deepseek/deepseek-r1`, `deepseek/deepseek-coder` |
| `custom_openai` | `GLM-4.5-Air`, `GLM-4.6V-FlashX` |
| `global` | All other models (fallback) |

Provider is determined by the `litellm_provider` field on the model registration or inferred from the model name prefix.
