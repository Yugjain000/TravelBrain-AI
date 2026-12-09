# Phase 1 notes

## What changed
| Area | Change |
|---|---|
| `src/domain/` | Typed dataclasses + JSON (de)serialisation for LangGraph state |
| `src/providers/` | Interfaces, airport resolver, retry/timeout/circuit breaker, OpenWeather + Tavily adapters, sample-data mocks, registry |
| `src/agents/` | Rewritten: request parser, flight/hotel/weather agents, budget engine, grounding guard, renderers, itinerary writer, graph nodes |
| `src/graph/` | Parallel fan-out/fan-in graph, typed state |
| `app.py` | Graph runs in a worker thread; `plan_status` and `warnings` added to the response |
| `tests/` | 100+ offline tests |

## Not verified in the build environment (run these yourself)
1. LangGraph wiring (`src/graph/graph.py`): written to the documented API but never executed, because LangGraph could not be installed offline. The node logic it calls is tested.
2. Live OpenWeather calls: parser tested on sample payloads only.
3. Live Tavily calls: the response parser is tolerant but unverified against the real MCP output.
4. The full `airportsdata` dataset: tests use the bundled 40-airport list.
5. Postgres checkpointing with the new dict-only state.

## Known gaps
- No live fares (no provider chosen). Hotels are web-search leads without prices.
- Tavily's key is still passed in the MCP URL (pre-existing, in `src/mcp_servers/config.py`).
- `daily_spend.json` values are rough placeholders: review them.
- No FX conversion: amounts in different currencies are not added.
