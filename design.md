# Design: TravelBrain v2

Companion to `PRD.md`. The PRD says **what** to build and why; this document says **how**. Requirement IDs (FR-x, NFR-x) refer to the PRD.

| | |
|---|---|
| **Status** | Draft v1 |
| **Stack** | Python 3.11, FastAPI, LangGraph, Pydantic v2, PostgreSQL, MCP/HTTP tool adapters, vanilla JS frontend (SSE) |
| **Base** | Fork of `TravelBrain-Multi-Agent-AI-Travel-Planner` (GPL-3.0); existing layout kept where it already works |

---

## 1. Design Principles

1. **LLM reasons and writes; tools supply facts.** No price, fare or forecast reaches the user unless it came from a tool result.
2. **Typed everywhere.** State, tool outputs and API payloads are Pydantic models, not free text.
3. **Adapters at every boundary.** Each external service sits behind an interface with a real implementation and a mock one.
4. **Degrade, don't crash.** A failed agent yields a `partial` plan with a visible explanation.
5. **Deterministic where possible.** Airport lookup, budget maths and grounding checks are plain code, not prompts.
6. **Observable.** Every run produces a trace: node timings, tool calls, token use, errors.

---

## 2. System Overview

```
┌──────────────┐  HTTPS / SSE   ┌───────────────────────────────────────┐
│   Browser    │ ─────────────► │ FastAPI                               │
│ (static JS)  │ ◄───────────── │  auth · trips API · stream endpoint   │
└──────────────┘                └───────────┬───────────────────────────┘
                                            │ invoke / stream
                                ┌───────────▼───────────┐
                                │  LangGraph workflow   │
                                │  (checkpointed)       │
                                └───────────┬───────────┘
                     ┌──────────────────────┼──────────────────────┐
                     │                      │                      │
              ┌──────▼─────┐        ┌───────▼──────┐       ┌───────▼──────┐
              │ Providers  │        │  LLM client  │       │  PostgreSQL  │
              │ (adapters) │        │ (structured) │       │ users/trips/ │
              └──────┬─────┘        └──────────────┘       │ checkpoints  │
        ┌────────────┼──────────────┬───────────┐          └──────────────┘
     Flights      Hotels        Weather     Geocoder
     (real+mock)  (real+mock)   (real+mock) (real+mock)
                  + cache (Redis or in-process) + retry + circuit breaker
```

---

## 3. Module Layout

Evolves the existing `src/` tree. Existing modules are kept; new ones are marked **(new)**.

```
src/
├── api/
│   ├── routes_trips.py        (new) create/list/get/refine/export trips
│   ├── routes_auth.py         (new) register/login/me
│   ├── stream.py              (new) SSE progress events
│   ├── sessions.py            existing, adapted to user ownership
│   └── validation.py          existing
├── domain/                    (new) pure models, no I/O
│   ├── trip_request.py        TripRequest, Budget, Traveller counts
│   ├── results.py             FlightOffer, HotelOption, WeatherDay, AgentResult[T]
│   ├── plan.py                Itinerary, DayPlan, CostBreakdown, TripPlan
│   └── errors.py              ProviderError, ValidationFailure, etc.
├── providers/                 (new) replaces ad-hoc MCP calls in agents
│   ├── base.py                Protocols: FlightProvider, HotelProvider, WeatherProvider, Geocoder
│   ├── flights/               real adapter(s) + mock + airport resolver
│   ├── hotels/                real adapter + mock
│   ├── weather/               OpenWeather adapter + climate-average fallback + mock
│   ├── resilience.py          retry, timeout, circuit breaker decorators
│   └── registry.py            builds providers from settings (real vs mock)
├── agents/
│   ├── parse_request.py       (new) free text → TripRequest (structured output)
│   ├── flight_agent.py        calls FlightProvider, returns AgentResult[list[FlightOffer]]
│   ├── hotel_agent.py         calls HotelProvider
│   ├── weather_agent.py       calls Geocoder + WeatherProvider
│   ├── budget.py              (new) deterministic cost maths + suggestions
│   ├── itinerary_agent.py     LLM; consumes typed data only
│   ├── grounding.py           (new) post-generation fact check
│   ├── final_agent.py         assembles TripPlan + markdown
│   └── prompts.py             existing, rewritten to take structured data
├── graph/
│   ├── graph.py               fan-out/fan-in workflow
│   ├── state.py               TravelState (typed)
│   └── runner.py              existing, adds event emission
├── clients/                   existing: cache.py, llm.py, checkpointer.py
├── config/                    existing settings; adds feature flags + provider selection
├── observability/             (new) logging, tracing, metrics
└── db/                        (new) models + migrations (users, trips, runs)
tests/                         (new) unit, integration, eval
eval/                          (new) 30-request set, scorers, report generator
```

---

## 4. Domain Models (core contracts)

All agents exchange these. Sketch in Pydantic v2.

```python
class Money(BaseModel):
    amount: Decimal
    currency: str                      # ISO 4217

class TripRequest(BaseModel):
    origin: str | None
    destinations: list[str]            # 1-2 in v2
    start_date: date | None
    end_date: date | None
    duration_days: int | None
    travellers: int = 1
    budget_total: Money | None
    budget_tier: Literal["budget", "mid", "luxury"] | None
    interests: list[str] = []
    missing_fields: list[str] = []     # drives clarifying questions

class SourceInfo(BaseModel):
    provider: str                      # "ignav", "openweather", "mock", "llm-estimate"
    fetched_at: datetime
    is_estimate: bool = False          # True only for labelled AI estimates

class FlightOffer(BaseModel):
    airline: str
    flight_numbers: list[str]
    departs_at: datetime
    arrives_at: datetime
    duration_minutes: int
    stops: int
    price: Money
    booking_url: str | None
    source: SourceInfo

class HotelOption(BaseModel):
    name: str
    area: str | None
    nightly_price: Money | None        # None when unknown, never invented
    rating: float | None
    url: str | None
    source: SourceInfo

class WeatherDay(BaseModel):
    date: date
    summary: str
    temp_min_c: float
    temp_max_c: float
    precip_chance: float | None
    kind: Literal["forecast", "climate_average"]

class AgentResult(BaseModel, Generic[T]):
    status: Literal["ok", "partial", "failed"]
    data: T | None
    errors: list[str] = []
    duration_ms: int
```

**Rule:** a field the system cannot source is `None`. The model is never asked to fill it.

---

## 5. Workflow Design (LangGraph)

### 5.1 State

```python
class TravelState(TypedDict):
    run_id: str
    user_query: str
    request: TripRequest | None
    flights: AgentResult[list[FlightOffer]] | None
    hotels: AgentResult[list[HotelOption]] | None
    weather: AgentResult[list[WeatherDay]] | None
    cost: CostBreakdown | None
    itinerary: Itinerary | None
    plan: TripPlan | None
    clarification: str | None          # set when required fields are missing
    events: Annotated[list[Event], operator.add]
```

### 5.2 Graph

```
START → parse_request ──(missing fields)──► ask_clarification → END
              │ (complete)
              ├──► flight_agent ──┐
              ├──► hotel_agent  ──┼──► budget ──► itinerary ──► grounding ──► final ──► END
              └──► weather_agent ─┘
```

- **Fan-out/fan-in:** the three data agents run concurrently; `budget` waits for all (LangGraph join).
- **Timeouts:** each data agent has its own deadline (default 20 s). On timeout it returns `AgentResult(status="failed", errors=["timeout"])`, and the graph continues.
- **Async end to end:** agents become `async def`. The current `run_async()` + `nest_asyncio` workaround (`asyncio.run` inside a running event loop) is removed.
- **Checkpointing:** kept (Postgres checkpointer), keyed by `run_id`, so follow-ups and refinements reload state.

### 5.3 Node responsibilities

| Node | LLM? | Input | Output |
|---|---|---|---|
| `parse_request` | Yes (structured output) | raw text | `TripRequest` (+ `missing_fields`) |
| `flight_agent` | No | `TripRequest` | `AgentResult[list[FlightOffer]]` |
| `hotel_agent` | Only for field extraction from snippets, validated | `TripRequest` | `AgentResult[list[HotelOption]]` |
| `weather_agent` | No | `TripRequest` | `AgentResult[list[WeatherDay]]` |
| `budget` | No (pure code) | flights, hotels, request | `CostBreakdown` + savings suggestions |
| `itinerary_agent` | Yes | typed data only | `Itinerary` (structured days) |
| `grounding` | No | draft plan + tool results | list of violations; auto-fix or flag |
| `final_agent` | Yes (formatting only) | validated plan | `TripPlan` + markdown |

---

## 6. Provider Layer

### 6.1 Interfaces

```python
class FlightProvider(Protocol):
    async def search_offers(self, origin_iata: str, dest_iata: str,
                            depart: date, return_: date | None,
                            travellers: int) -> list[FlightOffer]: ...

class HotelProvider(Protocol):
    async def search(self, destination: str, check_in: date, check_out: date,
                     travellers: int, tier: str | None) -> list[HotelOption]: ...

class WeatherProvider(Protocol):
    async def forecast(self, lat: float, lon: float,
                       start: date, end: date) -> list[WeatherDay]: ...

class Geocoder(Protocol):
    async def resolve(self, place: str) -> Place: ...   # name, lat, lon, country, IATA candidates
```

### 6.2 Selection and fallback

- `registry.py` builds providers from settings: `FLIGHT_PROVIDER=ignav|mock`, `HOTEL_PROVIDER=...`, etc. (provider names are examples; confirm current pricing and terms before committing, since free flight APIs have changed or closed before).
- **Ordered fallback list** per capability, for example `[primary, secondary, mock_if_demo]`. The first success wins; errors are recorded in `AgentResult.errors`.
- **Mock providers** read recorded fixtures (`tests/fixtures/*.json`). Used in unit tests, CI and demo mode (`DEMO_MODE=true`), and labelled "sample data" in the UI.

### 6.3 Airport resolution (fixes the truncation problem)

Deterministic, no LLM:
1. Geocode city → country + coordinates.
2. Look up IATA candidates from a local airports dataset (bundled CSV, cached reference data) by city name, then nearest by distance.
3. Rank by passenger traffic/size; pick the top, keep alternates for "nearby airport" suggestions.

The LLM never sees a truncated airport list.

### 6.4 Resilience (`resilience.py`)

| Mechanism | Behaviour |
|---|---|
| Timeout | Per call (default 10 s) and per agent (20 s) |
| Retry | Exponential backoff + jitter, max 2 retries, only for transient errors (timeouts, 429, 5xx) |
| Circuit breaker | Opens after N consecutive failures; calls skip to fallback for a cool-down |
| Rate limiter | Token bucket per provider to respect free-tier quotas |
| Cache | Reference data: long TTL (days). Live data (fares, forecasts): short TTL (minutes to hours). Keys include all query parameters |

Secrets are sent in **headers or env-based clients**, never in URLs (the current Tavily key-in-URL pattern is removed).

---

## 7. Grounding Guard (FR-9)

Goal: no unsourced numbers in the final output.

**Approach**
1. The itinerary and final agents return **structured JSON** whose price, fare and temperature fields hold **references** (`flight_id`, `hotel_id`, `weather_date`), not free numbers.
2. A renderer fills the numbers from tool results into the markdown. The model cannot change them.
3. For any remaining free text, the guard extracts numbers with currency symbols or units and checks each against the set of values from tool results (with rounding tolerance).
4. Violations are handled by policy: remove the claim, replace with "price unavailable", or regenerate once with the violation list. A second failure ships the plan with a visible warning and logs it for evaluation.

**Estimates:** if a provider fails and an estimate is shown, it carries `is_estimate=True` and the label "AI estimate, not a real price".

---

## 8. Budget Engine (FR-6)

Pure functions, unit-tested.

```
total = flights_cost × travellers
      + nightly_rate × nights × rooms(travellers)
      + daily_spend(tier, destination_cost_index) × days × travellers
```

- `daily_spend` comes from a small configurable table by tier (clearly labelled "estimate"), kept in config, not in a prompt.
- If `total > budget_total`, generate ranked suggestions: shift dates ±3 days (re-query flights), drop hotel tier, shorten the stay. Each suggestion shows the **delta** in cost.
- Output: `CostBreakdown` with per-person and total, currency, and a `confidence` field (real/estimated per line).

---

## 9. API Design

Base path `/api/v1`. JSON, bearer-token auth (except register/login).

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register`, `/auth/login` | Create account / get token |
| GET | `/auth/me` | Current user |
| POST | `/trips` | Start a plan from `{query}` → `{trip_id, run_id}` or a clarification question |
| GET | `/trips/{id}/stream` | SSE: per-agent events and the final plan |
| GET | `/trips` | List current user's trips |
| GET | `/trips/{id}` | Full saved plan |
| POST | `/trips/{id}/refine` | `{instruction}` → updated itinerary (FR-7) |
| GET | `/trips/{id}/export?format=pdf|md` | Download (FR-11) |
| POST | `/trips/{id}/share` | Create read-only share link |
| DELETE | `/trips/{id}` | Delete a trip |
| GET | `/health` | Liveness + provider status (existing "API connected" dot) |

**SSE events:** `agent_started`, `agent_finished {status, ms}`, `clarification_needed`, `plan_ready`, `error`.

**Error format:** `{ "error": { "code": "...", "message": "...", "details": {...} } }` with correct HTTP codes (400 validation, 401/403 auth, 404, 429 rate limit, 502 provider failure with partial plan if available).

---

## 10. Data Model (PostgreSQL)

```
users(id, email unique, password_hash, created_at)
trips(id, user_id → users, title, query, request_json, plan_json,
      status, created_at, updated_at, deleted_at null)
runs(id, trip_id → trips, started_at, finished_at, status,
     total_ms, llm_tokens_in, llm_tokens_out, cost_estimate)
run_events(id, run_id → runs, node, status, duration_ms, error, created_at)
shares(id, trip_id → trips, token unique, expires_at)
-- LangGraph checkpoint tables are created by the checkpointer
```

- Index on `trips(user_id, updated_at desc)` and `run_events(run_id)`.
- Every trip query is filtered by `user_id` (ownership check in one shared dependency, not repeated by hand).
- Migrations through Alembic.

---

## 11. Frontend Design

Keeps the existing static frontend (`frontend/`), extended rather than rewritten.

- **Progress view:** one row per agent (queued / running / done / failed) driven by SSE.
- **Result tabs:** Plan · Itinerary · Flights · Hotels · Weather · **Cost** · **Data confidence** (new).
- **Data confidence panel:** per section shows the source, fetched-at time, and anything missing, with "sample data" and "AI estimate" badges.
- **Clarification:** when fields are missing, the assistant asks one short question in the chat.
- **Refine box:** free-text edits on an open trip with a diff-style highlight of changed days.
- **Export:** PDF/Markdown buttons; share-link dialog.
- Retain light/dark mode, responsive layout and keyboard navigation (NFR-8).

---

## 12. Observability (NFR-6)

- **Structured JSON logs** with `run_id`, `user_id` (hashed), `node`, `provider`, `duration_ms`. The `print` calls in agents are removed.
- **Per-run trace** persisted in `run_events` and shown in a simple admin/debug view.
- **Metrics** to track: p50/p95 latency, failure rate by provider, cache hit rate, tokens and estimated cost per run, grounding violations per run.
- **Redaction:** a log filter strips API keys, tokens and emails.

---

## 13. Security (NFR-4)

| Area | Design |
|---|---|
| Secrets | Env vars only; sent in headers; `.env.example` has placeholders; secret scanning in CI |
| Auth | Password hashing (argon2 or bcrypt), short-lived access tokens, rate-limited login |
| Authorisation | Ownership check on every trip/run/share endpoint |
| Input | Pydantic validation, max query length, sanitised markdown on render |
| LLM abuse | Prompt-injection hygiene: tool output is placed in clearly delimited data sections, and the model is told that it is data, not instructions; output is schema-validated |
| Rate limiting | Per user and per IP on plan creation (protects free-tier quotas) |
| Transport | HTTPS in deployment; CORS restricted to the frontend origin |

---

## 14. Testing Strategy

| Level | What | Tools |
|---|---|---|
| Unit | Budget maths, airport resolver, schema validation, grounding checker, retry/circuit breaker, prompt builders | pytest |
| Provider contract | Each real adapter against recorded responses (VCR-style); mock and real satisfy the same Protocol | pytest + recorded fixtures |
| Graph integration | Full workflow on mock providers; assert parallel execution, partial results, clarification path | pytest-asyncio |
| Fault injection | Disable or slow each provider; assert plan still produced with `partial` status | custom fixtures |
| API | Auth, ownership, SSE stream, error format | FastAPI TestClient |
| Evaluation | 30-request set scored on grounded-fact rate, budget adherence, feasibility, latency (PRD section 7) | `eval/` scripts, report to Markdown |

**CI (GitHub Actions):** lint (ruff), type-check (mypy), unit + integration tests, coverage gate (≥ 80% on core), secret scan, Docker build. The live-API tests run on a schedule, not on every PR.

---

## 15. Deployment

- **Local:** `docker compose up` starts the app and Postgres (existing `docker-compose.yml` extended). `DEMO_MODE=true` runs with mocks and no keys.
- **Hosted:** container deploy with managed Postgres. The existing Dockerfile is reused; the existing Vercel config only suits the static frontend, so the API runs as a container service (long-running SSE does not fit short serverless time limits).
- **Config:** all provider choices, timeouts and TTLs are environment settings; no code change to swap a provider.
- **Release:** tagged builds, migrations run on start, health check gates traffic.

---

## 16. Key Decisions & Trade-offs

| Decision | Alternative | Reason |
|---|---|---|
| Typed Pydantic state | Free-text strings between agents | Enables validation, tests and grounding checks |
| Deterministic airport lookup | Give the LLM an airport list | The old list was truncated; code is cheaper and exact |
| Adapter + fallback per capability | Hard-wire one provider | Free flight APIs have disappeared before; the demo must survive |
| References in LLM output, numbers filled by code | Let the LLM write numbers, then check | Prevents the error instead of detecting it |
| Parallel fan-out | Keep sequential chain | Independent calls; major latency win |
| SSE for progress | WebSockets / polling | One-way updates; simpler and proxy-friendly |
| Keep LangGraph + checkpointer | Rewrite orchestration | Already working; supports follow-ups and refinement |
| Container deploy for API | Serverless | SSE and 20-40 s runs |

---

## 17. Implementation Order

1. `domain/` models and `TripRequest` parsing (everything depends on them).
2. Provider interfaces + mocks + registry; port the weather and hotel code first (smallest change).
3. Real flight adapter and the airport resolver.
4. Async parallel graph with `AgentResult` and timeouts.
5. Budget engine, then the itinerary on typed data, then the grounding guard.
6. Tests and CI alongside each step, not at the end.
7. Auth, trips API, SSE, UI changes.
8. Refinement, export, evaluation harness, deployment.

---

## 18. Open Design Questions

1. Which flight and hotel providers will be used after a current check of free quotas and terms?
2. Cache backend: in-process (simple) or Redis (shared across instances)?
3. PDF generation: server-side (HTML to PDF) or browser print only?
4. Should refinement re-run data agents, or only the itinerary step? (Default: itinerary only, unless dates or destination change.)
5. How much per-destination cost data is needed for the daily-spend table, and where does it come from?
