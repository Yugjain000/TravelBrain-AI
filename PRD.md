# PRD: TravelBrain v2: Grounded Multi-Agent Travel Planner

| | |
|---|---|
| **Status** | Draft v2 (revised after code audit of v1) |
| **Project type** | Internship project (assumed ~24 weeks; scale scope if shorter) |
| **Base** | Open-source `TravelBrain-Multi-Agent-AI-Travel-Planner` (GPL-3.0), forked and extended |
| **One-line goal** | Turn a plain-English trip request into a plan where **every price, flight and forecast is traceable to real data**, and anything missing is clearly labelled. |

---

## 1. Background & Audit of v1

TravelBrain v1 takes a free-text request and runs five LangGraph nodes (flight → hotel → weather → itinerary → final) to produce a trip plan. It is a working prototype with FastAPI, Postgres checkpointing, MCP tool servers, caching and a web UI. An audit of the code found the following gaps, which this PRD exists to fix.

| # | Finding in v1 | Why it matters | Fix (section) |
|---|---|---|---|
| A1 | **Flight agent does not search flights.** It lists airports and airlines, then asks the LLM for "airlines on this route" and "estimated airfare range". Fares are model-generated. | Users may trust invented prices. Core promise is unmet. | FR-1 |
| A2 | **Airport/airline lists are cut by character limit** (`truncate(...)`) before reaching the LLM, so the model sees an arbitrary slice of the data. | Silent data loss; wrong airport suggestions. | FR-1, FR-9 |
| A3 | **Hotel agent returns raw search snippets**, with no structured price, rating, availability or link. It also increments the LLM-call counter although it makes no LLM call. | Not actionable; metrics are wrong. | FR-2 |
| A4 | **Weather is "now" only**, for one LLM-extracted city. The forecast is not tied to the travel dates. | A trip in April gets today's weather advice. | FR-3 |
| A5 | **Agents run strictly in sequence**, although flight, hotel and weather are independent. | Latency is 30-90 s; not really multi-agent. | FR-5 |
| A6 | **Inconsistent error handling.** The flight agent swallows errors into a text string; the hotel and weather agents have none, so one failure can abort the whole run. | Unreliable; failures are invisible to the user. | FR-8 |
| A7 | **Free-text state between agents** (`str` fields). No schema for dates, budget, travellers, origin or destination. | Can't validate, test or compare outputs. | FR-4 |
| A8 | **No automated tests, no CI**, debug `print` statements in agents, and the Tavily API key is passed in a URL query string. | Not internship- or production-grade; key leakage risk in logs. | FR-8, NFR-4 |
| A9 | **No user accounts** or per-user data separation (sessions only). | Can't be a real multi-user product. | FR-10 |
| A10 | **No evaluation.** There is no way to say whether the output is "good". | Can't prove improvement. | Section 7 |

> **Note on the data sources:** The Amadeus Self-Service API, a common free source of flight fares, was scheduled to shut down on 17 July 2026, with only Enterprise contracts remaining. v2 therefore must **not depend on a single flight provider** (see FR-1 and Risks).

---

## 2. Problem Statement

Planning a trip means combining flights, hotels, weather and a day-by-day schedule across many sites. Existing AI planners produce fluent plans, but the numbers in them (fares, prices, forecasts) are often guessed. Users cannot tell what is real.

**TravelBrain v2** produces a complete plan in which each factual claim carries its source and freshness, and unknowns are stated openly instead of filled in by the model.

## 3. Target Users

| Persona | Need |
|---|---|
| **Independent traveller** (primary) | A fast, budget-aware plan for a 3-14 day trip with believable costs. |
| **Group organiser** | Same plan for N travellers, with a per-person and total cost. |
| **Reviewer / evaluator** (internship context) | Evidence that the system is correct, tested and measurable. |

## 4. Goals & Non-Goals

### Goals
1. **Grounded outputs:** all prices, flights and weather come from tool results; the model only explains and arranges them.
2. **Faster:** run independent agents in parallel.
3. **Reliable:** typed state, retries, graceful degradation and visible failures.
4. **Measurable:** an evaluation harness with tracked quality, latency and cost.
5. **Shippable:** accounts, saved trips, export, CI/CD and a live deployment.

### Non-Goals (v2)
- Booking or payment (links out to providers only).
- Visa, insurance or legal advice.
- Multi-city trip optimisation beyond 2 cities (stretch goal only).
- Mobile native apps.

---

## 5. Functional Requirements

Priority: **P0** must-have, **P1** should-have, **P2** stretch.

### 5.1 Data & Agents

**FR-1 Real flight search (P0)**
- Introduce a `FlightProvider` interface (`search_offers(origin, destination, depart_date, return_date, travellers) -> list[FlightOffer]`) with a pluggable implementation. Candidates include a self-serve fare API such as Ignav (free starter quota, then pay per request) and AirLabs for airport/airline reference data. Verify current terms before choosing.
- Provide a **fixture/mock provider** so the demo and tests work with no paid key.
- `FlightOffer` includes: airline, flight number(s), departure/arrival times, duration, stops, price + currency, fetched-at timestamp, source name.
- If no provider returns data, the output says **"Live fares unavailable"**, and an LLM estimate may be shown **only if clearly labelled "AI estimate, not a real fare"**.
- Resolve airports with a deterministic lookup (city/IATA match), not by truncating a list into a prompt (fixes A2).

**FR-2 Structured hotel results (P0)**
- Return a list of `HotelOption`: name, area, nightly price (if available), rating, link, source, fetched-at.
- Use a search or hotel API; the LLM may extract fields from snippets, but must emit validated JSON, and fields it cannot find are `null`, never invented.
- Filter by the user's budget tier and number of nights.

**FR-3 Date-aware weather (P0)**
- Geocode the destination once, and fetch a forecast covering the **trip dates**.
- If the dates are beyond forecast range, fall back to **climate averages** for that month, labelled as "typical conditions".
- Produce packing/activity advice per day, linked to the forecast.

**FR-4 Structured request parsing (P0)**
- A `TripRequest` schema (Pydantic): origin, destination(s), start date, end date or duration, travellers, budget level/amount, currency, interests.
- Parse with an LLM using structured output. If a required field is missing, **ask a clarifying question** instead of guessing.
- All agents consume `TripRequest` and return typed results (replaces free-text state, fixes A7).

**FR-5 Parallel orchestration (P0)**
- Run flight, hotel and weather agents **in parallel** in LangGraph (fan-out/fan-in), then itinerary, then final assembly.
- Per-node timeouts; a slow agent must not block the others past its limit.

**FR-6 Budget optimiser (P1)**
- Compute total cost = flights + hotel (nights × rate) + estimated daily spend, per traveller and in total, with the currency stated.
- If over budget, propose concrete changes (alternative dates, cheaper hotel tier, fewer days) and show the cost difference.

**FR-7 Itinerary refinement (P1)**
- Natural-language edits on an existing plan ("make day 3 more relaxed", "swap museum for beach") that change only the affected parts and keep the saved data intact.

### 5.2 Reliability & Trust

**FR-8 Error handling & transparency (P0)**
- Every agent returns `{status: ok | partial | failed, data, errors[]}`.
- Retries with backoff for transient errors; fallbacks between providers; a circuit breaker for repeated failures.
- The final plan shows a **"Data confidence" panel**: for each section, which source was used, when it was fetched, and what is missing.
- Remove debug `print` statements; use structured logging.

**FR-9 Grounding guard (P0)**
- After the final answer is generated, run a check that every number tagged as price/fare/temperature matches a value from tool results. Unmatched figures are flagged or removed.
- The itinerary prompt receives only structured, validated data, never raw truncated dumps.

### 5.3 Product

**FR-10 Accounts & saved trips (P1)**
- Sign-up/login (email + password or OAuth), per-user trip history, ownership checks on every trip endpoint.

**FR-11 Export & sharing (P1)**
- Export to PDF and Markdown; a read-only share link for a trip.

**FR-12 Map & links (P2)**
- Show hotels and itinerary stops on a map; give outbound booking links.

**FR-13 Streaming progress (P1)**
- Show live per-agent progress (queued / running / done / failed) in the UI using server-sent events.

---

## 6. Non-Functional Requirements

| ID | Requirement | Target (validate against baseline) |
|---|---|---|
| NFR-1 | **Latency**: end-to-end plan time | p50 ≤ 25 s, p95 ≤ 45 s (v1 baseline: 30-90 s) |
| NFR-2 | **Cost**: LLM + API cost per plan | Tracked per run; goal ≤ a fixed budget set after baseline |
| NFR-3 | **Availability** of core flow when one provider fails | Plan still produced (status `partial`) ≥ 95% of runs in fault-injection tests |
| NFR-4 | **Security**: secrets only in headers/env, never in URLs or logs; input validation; rate limiting; per-user data isolation | No secrets in logs (automated scan); OWASP basics reviewed |
| NFR-5 | **Test coverage** on core logic (parsing, providers, budget, grounding) | ≥ 80% |
| NFR-6 | **Observability** | Per-run trace: node timings, tool calls, token usage, errors |
| NFR-7 | **Portability** | One-command local run via Docker Compose; `.env.example` complete |
| NFR-8 | **Accessibility & UX** | Keyboard navigable; mobile-responsive; light/dark mode retained |

---

## 7. Evaluation Plan (what proves it is "better")

Build an **evaluation set of 30 trip requests** (varied origins, budgets, durations, ambiguity, edge cases such as past dates, unknown cities, and one-way trips). Run v1 (baseline) and v2 on the same set.

| Metric | Definition | Target |
|---|---|---|
| **Grounded-fact rate** | % of prices/fares/temps in the output traceable to a tool result | ≥ 95% (v1 expected to be low, to be measured) |
| **Hallucinated-number rate** | % of numbers with no source | ≤ 2% |
| **Budget adherence** | % of plans whose total ≤ the user's stated budget | ≥ 90% |
| **Constraint satisfaction** | Dates, traveller count, destination respected | ≥ 95% |
| **Itinerary feasibility** | Manual or LLM-judge rubric: sensible order, travel times, no overlapping activities | ≥ 4/5 average |
| **Latency** | p50 / p95 | See NFR-1 |
| **Graceful degradation** | Plan produced when one provider is disabled | ≥ 95% |
| **Cost per plan** | Mean tokens + API calls | Reported |

Report results as a before/after table in the final report. Be honest about limitations.

---

## 8. Architecture (target)

```
 Browser (SSE progress)
        │
   FastAPI  ── Auth ── Postgres (users, trips, checkpoints)
        │
   LangGraph
   ┌────────────────────────────────────────────┐
   │ parse_request (structured TripRequest)     │
   │        │ (ask clarifying question if needed)│
   │   ┌────┼───────────┐   ← parallel fan-out  │
   │ flights  hotels   weather                  │
   │   └────┼───────────┘   ← fan-in            │
   │   budget_optimiser                         │
   │   itinerary_agent                          │
   │   grounding_guard                          │
   │   final_assembler                          │
   └────────────────────────────────────────────┘
        │
 Providers (adapters + cache + retry + fallback):
 FlightProvider · HotelProvider · WeatherProvider · Geocoder
 (each has a real implementation and a mock for tests/demo)
```

**Design principles**
1. The LLM **reasons and writes**; tools **supply facts**.
2. Every external call goes through an adapter with a cache, timeout, retry and typed output.
3. Failures degrade the plan; they do not crash it.
4. The same pipeline runs against mock providers for deterministic tests.

---

## 9. Milestones (24-week plan)

| Phase | Weeks | Deliverables |
|---|---|---|
| **M0: Foundation** | 1 | Fork with attribution, repo cleanup, run v1, record baseline on the eval set (even a rough 10-request one) |
| **M1: Truthful data** | 2-6 | `TripRequest` schema (FR-4), flight provider + mock (FR-1), structured hotels (FR-2), date-aware weather (FR-3) |
| **M2: Orchestration** | 7-9 | Parallel graph (FR-5), timeouts, typed agent results, clarifying questions |
| **M3: Reliability** | 10-13 | Error model, retries/fallbacks (FR-8), grounding guard (FR-9), unit + integration tests, CI, structured logging |
| **M4: Product features** | 14-18 | Accounts (FR-10), budget optimiser (FR-6), itinerary refinement (FR-7), streaming progress (FR-13), PDF export (FR-11) |
| **M5: Evaluation & hardening** | 19-21 | Full 30-request eval, fault-injection, load test, security review, cost report |
| **M6: Launch & documentation** | 22-24 | Deployment with live demo, architecture docs, final report with before/after results, demo video |

**Cut line if time is short:** keep M0-M3 plus a small part of M4. FR-12 (map) and multi-city are the first to drop.

---

## 10. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Flight provider changes or shuts down (as happened with Amadeus Self-Service) | Core feature breaks | Adapter interface, two providers where possible, mock provider for demo, labelled AI-estimate fallback |
| Free-tier quotas exhausted | Demo fails | Aggressive caching of reference data, per-user rate limits, recorded fixtures |
| LLM invents numbers anyway | Trust loss | Structured outputs, grounding guard (FR-9), eval metric tracked every release |
| LLM provider model retired | Runtime errors | Model name in config; startup check; fallback model |
| Scope creep | Unfinished project | Priorities (P0/P1/P2), cut line, weekly review |
| Licensing | Legal/academic issues | v1 is GPL-3.0: keep the licence, credit the original author, document what is original work |
| Latency from many tool calls | Poor UX | Parallelism, caching, streaming progress |

---

## 11. Success Criteria (definition of done)

- [ ] All **P0** requirements implemented and demonstrated.
- [ ] Evaluation shows measurable improvement over the v1 baseline on grounded-fact rate and latency.
- [ ] ≥ 80% test coverage on core logic; CI is green.
- [ ] A live deployment and a one-command local setup both work.
- [ ] No secrets in code, URLs or logs.
- [ ] Documentation: README, architecture diagram, API docs, evaluation report, known limitations.
- [ ] Final presentation or demo clearly separates **inherited** work from **new** work.

---

## 12. Open Questions

1. Which flight provider fits the budget and quota (needs a current check of pricing and terms)?
2. Is a hotel API with free access available, or will search + structured extraction be used?
3. What is the internship length and are there mandatory deliverables (report format, presentation date)? Scope above assumes ~24 weeks.
4. Should the target currency/region default to INR and India-origin trips?

---

## 13. Attribution & Licence

Based on *TravelBrain-Multi-Agent-AI-Travel-Planner* by KalyanM45, licensed under GPL-3.0. Derivative work must remain GPL-3.0, and the README must credit the original project and list the changes made in v2.
