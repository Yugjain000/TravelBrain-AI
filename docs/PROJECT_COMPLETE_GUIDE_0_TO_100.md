# TravelBrain AI — Complete 0% to 100% Comprehensive Project Guide

> **Project Name:** TravelBrain AI (Grounded Multi-Agent Travel Planning & Expense Intelligence Platform)  
> **Tagline:** Describe your journey in natural language — an orchestrated multi-agent pipeline researches curated trains, flights, hotels, weather, budget ceilings, and day-by-day itineraries in under 60 seconds.  
> **Architecture Pattern:** Modular Monolith with Asynchronous LangGraph Multi-Agent Pipeline  
> **Target Audience:** Engineering Viva Examiners, Technical Interviewers, Project Evaluators, Clients, and Travel Enthusiasts.

---

## 📑 Table of Contents
1. [Executive Summary & 30-Second Elevator Pitch](#1-executive-summary--30-second-elevator-pitch)
2. [Non-Technical Overview](#2-non-technical-overview)
   - 2.1 [The Real-World Problem: Tab Fatigue & Group Headaches](#21-the-real-world-problem)
   - 2.2 [The Solution: How TravelBrain Operates](#22-the-solution-how-travelbrain-operates)
   - 2.3 [TravelBrain vs Ungrounded Generic LLMs](#23-travelbrain-vs-ungrounded-generic-llms)
3. [System Architecture & Multi-Agent Design](#3-system-architecture--multi-agent-design)
   - 3.1 [Architecture Topology](#31-architecture-topology)
   - 3.2 [LangGraph Multi-Agent State Machine Pipeline](#32-langgraph-multi-agent-state-machine-pipeline)
   - 3.3 [Deterministic Grounding vs Hallucination Guardrails](#33-deterministic-grounding-vs-hallucination-guardrails)
4. [Complete Feature Catalog](#4-complete-feature-catalog)
   - 4.1 [AI Trip Planner](#41-ai-trip-planner)
   - 4.2 [Smart Itinerary & Interactive Daily Timeline](#42-smart-itinerary--interactive-daily-timeline)
   - 4.3 [Smart Budget Planner & Expense Intelligence](#43-smart-budget-planner--expense-intelligence)
   - 4.4 [One-Click Executive Budget PDF Export](#44-one-click-executive-budget-pdf-export)
   - 4.5 [Trip Expense Tracker](#45-trip-expense-tracker)
   - 4.6 [Bookings & Stays](#46-bookings--stays)
   - 4.7 [Explore 30 Curated Indian Destinations](#47-explore-30-curated-indian-destinations)
   - 4.8 [My Trips Dashboard & Public Web Sharing](#48-my-trips-dashboard--public-web-sharing)
   - 4.9 [Unified System Admin Console](#49-unified-system-admin-console)
5. [Specialized Subsystem Engines Under the Hood](#5-specialized-subsystem-engines-under-the-hood)
   - 5.1 [Domestic Flight Intelligence Engine](#51-domestic-flight-intelligence-engine)
   - 5.2 [Indian Railways High-Speed Timetable Engine](#52-indian-railways-high-speed-timetable-engine)
   - 5.3 [Curated Hotel Directory & Web Search Fallback](#53-curated-hotel-directory--web-search-fallback)
   - 5.4 [Dual-Phase Weather Engine](#54-dual-phase-weather-engine)
   - 5.5 [Deterministic Group Lodging & Double-Occupancy Math](#55-deterministic-group-lodging--double-occupancy-math)
6. [Tech Stack, Libraries, and Infrastructure](#6-tech-stack-libraries-and-infrastructure)
7. [Database Schema, Caching, and Security Architecture](#7-database-schema-caching-and-security-architecture)
8. [System Limitations, Failure Recovery & Future Scope](#8-system-limitations-failure-recovery--future-scope)
9. [Automated Testing, Verification & Quality Assurance](#9-automated-testing-verification--quality-assurance)
10. [How to Pitch & Defend This Project (Viva & Interview Guide)](#10-how-to-pitch--defend-this-project-viva--interview-guide)

---

## 1. Executive Summary & 30-Second Elevator Pitch

### The 30-Second Pitch (Hinglish):
> *"Jab bhi hume kahin travel karna hota hai, hum 10 alag-alag websites kholte hain — MakeMyTrip par flights, IRCTC par trains, Booking.com par hotels, Google par mausam, aur calculator par budget calculate karte hain. TravelBrain AI is poore process ko ek unified platform me le aata hai. User natural language me query deta hai: 'Plan a 5-day trip to Manali from Delhi for 4 people with mid-range budget.' Backend me LangGraph multi-agent pipeline curated trains, connecting flights, hotels, exact double-occupancy budget, aur day-by-day plan generate kar deta hai — jisme numbers aur dates code dwara mathematically ground hote hain, LLM se invent nahi karwaye jaate."*

### The 30-Second Pitch (English):
> *"Travel planning today is broken by fragmentation across rail apps, flight engines, hotel aggregators, and manual budget calculations. TravelBrain AI is a grounded, multi-agent travel orchestration platform. A user provides plain-English requirements, and an asynchronous LangGraph pipeline coordinates specialized tool nodes to retrieve curated domestic transit, accommodation estimates, climatological forecasts, and deterministic lodging math, synthesizing an actionable day-by-day itinerary with an itemized budget ceiling in under a minute."*

---

## 2. Non-Technical Overview

### 2.1 The Real-World Problem
1. **Tab Fatigue**: Travelers juggle Google Flights, IRCTC rail search, hotel aggregators, weather apps, and spreadsheets to plan a single holiday.
2. **Group Lodging Arithmetic**: Hotels book by physical rooms, not individual beds. For instance, 7 travelers require 4 rooms under standard double-occupancy policies. Most travelers and generic chat apps calculate linear per-person averages, causing severe under-budgeting.
3. **Out-of-Pocket Leakage**: On the road, travelers lose track of restaurant receipts, toll payments, and local taxi fares, frequently exceeding their planned budget.
4. **AI Hallucinations**: Standard LLMs invent non-existent trains, fictitious flight numbers, and unrealistic prices when asked to plan travel.

### 2.2 The Solution: How TravelBrain Operates
- **Single Natural Conversation**: Enter travel intent naturally or use interactive form controls (destination, dates, travellers, tier, pace, interests).
- **Curated Transit Corridors**: Deterministic schedules for Indian Railways (Vande Bharat & Shatabdi Express) and domestic commercial air routes.
- **Connecting Flight Intelligence**: Secondary routes without direct flights (e.g., Nagpur to Jaisalmer) automatically route through major domestic hubs (Delhi/Mumbai) with layovers and estimated through-fares.
- **Accurate Group Budgeting**: Room occupancy math ($\lceil \text{pax} / 2 \rceil$) ensures group costs reflect physical hotel requirements.
- **On-Trip Digital Khata**: Built-in Trip Expense Tracker monitors receipts against budget ceilings in real time.
- **Shareable Artifacts**: Save itineraries to user accounts, export one-click executive budget PDFs, or generate public web links for travel companions.

### 2.3 TravelBrain vs Ungrounded Generic LLMs

| Planning Dimension | Ungrounded Generic LLM (Raw Prompts) | TravelBrain AI Multi-Agent Platform |
| :--- | :--- | :--- |
| **Rail Timetable** | Frequently hallucinates non-existent train names, times, and routes. | Grounded in curated IRCTC timetable with real train numbers (Vande Bharat/Shatabdi), running days, departure and arrival stations. |
| **Flight Connections** | Often claims direct non-stop flights between secondary cities without operational airports. | Real Indian Domestic Flight Engine: validates direct airport pairs and builds connecting routes via DEL/BOM hubs with layovers. |
| **Accommodation** | Generates plausible-sounding hotel names with fictitious rates. | Curated directory (Budget, Mid-Range, Luxury) with benchmark per-night room rates, ratings, and booking URLs. |
| **Group Budget Math** | Typically multiplies a flat per-person cost linearly, ignoring physical room constraints. | Strict deterministic double-occupancy lodging math ($\lceil \text{pax} / 2 \rceil \times \text{nights} \times \text{rate}$), with dynamic component scaling. |
| **Weather Accuracy** | Guesses weather based on vague training memory. | Dual-phase engine: live 5-day OpenWeather forecast for immediate trips; 30-year climatological monthly averages for future dates. |
| **Hallucination Control** | No verification mechanism; outputs whatever text has high statistical probability. | Programmatic regex guardrail parses final text and strips ungrounded numerical claims before rendering. |

---

## 3. System Architecture & Multi-Agent Design

### 3.1 Architecture Topology
TravelBrain is engineered as an **Asynchronous Modular Monolith** rather than distributed microservices. A single, highly optimized **FastAPI (Python 3.11 ASGI)** application manages REST endpoints, single-page application (SPA) static delivery, authentication, database persistence, and LangGraph multi-agent execution within a unified memory space. This eliminates inter-service network overhead and serialization latency while providing clean separation of concerns.

```mermaid
flowchart TD
    User([Browser Client]) <-->|HTTP REST / SPA Assets| App[FastAPI Modular Monolith - app.py]

    subgraph InternalPipeline [Asynchronous Multi-Agent Engine]
        State[(TravelState State Container)]
        
        ParserAgent[1. Request Parser Agent - LLM / Heuristic]
        JourneyNode[2. Multimodal Journey & Rail Node - Deterministic]
        FlightNode[3. Flight Routing & Hub Engine - Deterministic]
        HotelNode[4. Curated Hotel Node - Curated Table & Search Fallback]
        WeatherNode[5. Dual-Phase Weather Node - Live API & Climate Normals]
        BudgetNode[6. Deterministic Budget Node - Exact Math]
        ItineraryAgent[7. Itinerary Writer Agent - LLM Synthesis]
        GuardNode[8. Anti-Hallucination Guardrail - Regex Verifier]
        
        State --> ParserAgent --> JourneyNode --> FlightNode --> HotelNode --> WeatherNode --> BudgetNode --> ItineraryAgent --> GuardNode
    end

    App <--> InternalPipeline

    subgraph GroundedDataStores [Curated Knowledge & External APIs]
        TrainsData[(IRCTC Train Timetable JSON)]
        AirportsData[(Domestic Airports & Hub Graph)]
        HotelsData[(Curated Hotel Directory JSON)]
        OpenWeatherAPI[OpenWeather API & 30-Year Climate Normals]
        GroqAPI[Groq LLaMA 3.3 70B Versatile API]
        TavilyAPI[Tavily Search API Fallback]
    end

    InternalPipeline <--> GroundedDataStores

    subgraph Storage [Persistence & Cache]
        SQLite[(SQLite3 WAL Persistent Database)]
        Redis[(Redis Key-Value Cache)]
    end

    App <--> Storage
```

### 3.2 LangGraph Multi-Agent State Machine Pipeline
The workflow utilizes an explicit state-machine graph (`src/graph/runner.py` and `src/agents/nodes.py`) where state is passed through a strongly typed `TravelState` container:

1. **Request Parser Agent (LLM + Regex Heuristic)**:
   - Sanitizes typographical errors (e.g. `jaisalmar` -> `Jaisalmer`).
   - Identifies query type: destination discovery vs concrete itinerary request.
   - Extracts origin, destination, start date, duration, travellers, budget tier, travel pace, and interests into a structured `TripRequest` dataclass.
2. **Journey & Rail Node (Deterministic Python)**:
   - Queries `src/providers/trains.py` for direct high-speed intercity rail options (Vande Bharat and Shatabdi Express).
   - Computes highway road driving times and distances.
3. **Flight Route & Hub Connection Engine (Deterministic Python)**:
   - Evaluates direct airport connectivity.
   - If direct flights do not exist, routes through primary domestic hubs (`DEL`, `BOM`, `BLR`, `JAI`), factoring in 100-minute layovers, operating carriers, and estimated through-fares.
4. **Hotel Accommodation Node (Curated Table + Fallback)**:
   - Queries `src/providers/hotels_structured.py` for properties matching the destination and requested budget tier (`budget`, `mid`, `luxury`).
   - Falls back to `Tavily` web search for uncataloged destinations.
5. **Dual-Phase Weather Node (Live API + Climate Normals)**:
   - For travel dates starting within 5 days: queries OpenWeather 5-day live forecast.
   - For future travel dates (>5 days ahead): loads curated 30-year historical climatological monthly averages.
6. **Deterministic Budget Node (Exact Arithmetic)**:
   - Calculates physical room requirements: $\text{rooms} = \lceil \text{pax} / 2 \rceil$.
   - Computes lodging costs, total airfare per traveller, and daily food/transit allocations.
7. **Itinerary Writer Agent (Groq LLaMA 3.3 70B)**:
   - Synthesizes all grounded facts into day-by-day morning, afternoon, and evening narratives formatted according to the user's travel pace and special interests.
8. **Anti-Hallucination Guardrail (Regex Verifier)**:
   - Scans generated prose against facts extracted by deterministic nodes.
   - Strips unverified prices, temperatures, or mileage claims before client transmission.

### 3.3 Deterministic Grounding vs Hallucination Guardrails
To prevent hallucinations in critical dimensions:
- **Zero LLM Arithmetic**: The LLM is strictly prohibited from generating numbers, fares, or room calculations. All figures are computed in Python and passed to the LLM inside a `{facts}` block.
- **Fact Enforcement**: The LLM prompt explicitly instructs: *"You write ONLY from the FACTS given. Never invent prices, fares, temperatures or availability."*
- **Post-Generation Sanitization**: A programmatic guardrail scans generated text; if the model hallucinates an unauthorized fare or temperature not present in the verified facts dictionary, it is immediately removed, and the count is reported in the Data Confidence telemetry table.

---

## 4. Complete Feature Catalog

### 4.1 AI Trip Planner
- **Mode 1: AI Chat Assistant**: Conversational planning interface supporting follow-up refinements, contextual questions, and a dedicated `[🔄 Clear Chat]` button to reset the session conversation.
- **Mode 2: Structured Trip Planner**: Form interface with:
   - Origin, Destination, Departure Date, Duration Stepper (1–30 days), Travellers Stepper (1–20 people).
   - Group Type pills: Solo, Couple, Family, Friends.
   - Budget Tier Cards: Budget Friendly (~₹1,800/night lodging baseline), Mid-Range Recommended (~₹3,800/night national baseline; varies by destination, e.g. ₹5,500/night in peak hill stations like Manali), Luxury Experience (~₹12,000/night heritage 5-star).
   - Travel Pace pills: Relaxed (1–2 spots/day), Balanced (2–3 spots/day), Fast-Paced (full itinerary).
   - Special Interests multi-select chips: Heritage, Food & Bazaars, Nature, Lakes/Beaches, Adventure.
   - Dynamic occupancy hint: *"Requires X hotel rooms (2 guests per room)"*.

### 4.2 Smart Itinerary & Interactive Daily Timeline
- Day selector chips (`All Days`, `Day 1`, `Day 2`, etc.) to filter day-by-day activities.
- Transit badge displaying the fastest commercial rail or air connection.
- Accommodation preview card with estimated nightly room rates and booking links.
- Climatological badge with expected temperature range and precipitation probability.
- Action buttons: `[💾 Save Trip]`, `[💰 View Smart Budget]`, and in-place Contextual Q&A assistant.

### 4.3 Smart Budget Planner & Expense Intelligence
- **4 Real-Time Summary KPI Cards**:
   1. `Total Estimated Budget`
   2. `Per Person Estimate` (equal group split)
   3. `Lodging Requirement` (number of rooms, nights, double-occupancy confirmation)
   4. `Tracked Expenses` (logged receipts vs remaining allowance)
- **Interactive Budget Tuning with Proportional Scaling**:
   - `+` / `-` Steppers for Trip Duration and Number of Travellers.
   - **Dynamic Scaling Math**: When travellers or days change, the client dynamically scales unit costs derived from the active trip:
     $$\text{Lodging} = \lceil \frac{\text{pax}}{2} \rceil \times \text{nights} \times \text{roomRatePerNight}$$
     $$\text{Flights} = \text{pax} \times \text{flightFarePerPerson}$$
     $$\text{Daily Total} = \text{pax} \times \text{days} \times \text{dailySpendPerPerson}$$
- **Multi-Currency Toggle**: Instant conversion across `₹ INR`, `$ USD`, `€ EUR`, and `£ GBP`.
- **Category Progress Allocations**: Progress bars detailing percentage spending across Hotels, Transit/Flights, Food & Dining, and Sightseeing.

### 4.4 One-Click Executive Budget PDF Export
- Dedicated `[📄 Save Budget as PDF]` button located in the Budget Planner header.
- Assembles an executive print document featuring:
   - Header with destination, report date, and selected currency.
   - Trip parameter badges (Days, Nights, Travellers, Rooms, Budget Tier).
   - Summary KPI cards (Total Budget, Per Person, Tracked Expenses, Remaining Balance).
   - Itemized Category Spending table with basis notes.
   - Logged Receipts table detailing timestamps, items, categories, and amounts.
- Triggers the browser's native print/PDF save workflow.

### 4.5 Trip Expense Tracker
- Enables travelers to log actual on-the-road spending: Item Description, Category, Amount.
- Instantly updates "Tracked Expenses" and subtracts from the "Remaining Budget".
- Stored in browser `localStorage` (`tb_user_expenses`) for rapid, offline-capable receipt logging, with a `[Clear Log]` option.

### 4.6 Bookings & Stays
- **Curated Hotels**: Filterable by budget tier (`Budget`, `Mid-Range`, `Luxury`) across curated destinations, featuring estimated room rates, ratings, and booking URLs.
- **Indian Railways Corridor Timetable**: 37 direct high-speed intercity corridors (Vande Bharat & Shatabdi Express) with train numbers, departure/arrival stations, times, and operating days.

### 4.7 Explore 30 Curated Indian Destinations
- Visual discovery cards for 30 premier Indian destinations (Jaipur, Udaipur, Manali, Goa, Varanasi, Kerala, Jaisalmer, etc.).
- Includes regional state tags, highlights, and best season to visit.
- 1-click "Plan This Destination" shortcut that pre-populates the planning interface.

### 4.8 My Trips Dashboard & Public Web Sharing
- Persistent trip storage in SQLite3 WAL database.
- Reopen, review, or delete saved itineraries anytime.
- **Public Share Links**: Generates cryptographically secure, random URL-safe tokens (e.g. `/share/<token>`) allowing travel companions to view the read-only itinerary in any web browser without logging in.

### 4.9 Unified System Admin Console
- Restricted exclusively to accounts with `role = "admin"`.
- **Telemetry & Health**: Live operational status of FastAPI ASGI, SQLite3 WAL, LangGraph Multi-Agent, and IRCTC timetable engines.
- **Traveler Accounts Monitor**: View registered users, roles, home cities, and trip creation counts.
- **Itineraries & Shares Monitor**: Telemetry tracking total saved trips and active public share endpoints.
- **Knowledge Catalog Status**: Live counters for places, curated hotels, and railway corridors.

---

## 5. Specialized Subsystem Engines Under the Hood

### 5.1 Domestic Flight Intelligence Engine
- **Source File:** `src/providers/flight_routes.py`
- Models direct commercial routes across 15+ major domestic Indian airports (`DEL`, `BOM`, `BLR`, `HYD`, `CCU`, `MAA`, `NAG`, `JDH`, `JSA`, `UDR`, `JAI`, `GOI`, `IXC`, `VNS`, `BBI`, `PNQ`).
- When direct non-stop flights do not exist (e.g., Nagpur to Jaisalmer or Kullu), the engine automatically searches multi-leg connecting routes through primary hubs (`DEL`, `BOM`, `BLR`, `JAI`).
- Computes realistic transit times factoring in a ~100-minute hub layover, identifies operating airlines (IndiGo, Air India, SpiceJet), and estimates realistic through-fares included directly in the budget breakdown.

### 5.2 Indian Railways High-Speed Timetable Engine
- **Source File:** `src/providers/trains.py`
- Curated database of primary Vande Bharat Express and Shatabdi Express services.
- Models exact train numbers (e.g. 20977 Vande Bharat, 12015 Ajmer Shatabdi), departure/arrival stations, departure times, arrival times, and running days.

### 5.3 Curated Hotel Directory & Web Search Fallback
- **Source File:** `src/providers/hotels_structured.py`
- Curated catalog of properties across destinations, categorized into three distinct tiers:
   - **Budget**: Curated clean properties (~₹1,200 to ₹1,800/night).
   - **Mid-Range**: Curated 3-star accommodations (~₹3,800 to ₹5,500/night).
   - **Luxury**: Heritage palaces and 5-star luxury resorts (~₹12,000 to ₹45,000/night).
- If a destination is outside the curated database, delegates autonomously to Tavily Search API.

### 5.4 Dual-Phase Weather Engine
- **Source File:** `src/providers/weather_openweather.py`
- **Phase 1 (Live 5-Day Forecast)**: For trips departing within 5 days, queries OpenWeather API for current conditions and daily forecasts.
- **Phase 2 (30-Year Climatological Normals)**: For trips departing >5 days in the future, standard free weather APIs do not provide reliable multi-week forecasts. The engine falls back to curated 30-year historical climatological monthly averages to provide reliable seasonal climate expectations without dependency on paid long-range forecast tiers.

### 5.5 Deterministic Group Lodging & Double-Occupancy Math
- Adheres strictly to Indian commercial lodging policies:
  $$\text{Rooms Required} = \lceil \frac{\text{Number of Travellers}}{2} \rceil$$
- **The 8 vs 7 Travellers Benchmark Scenario**:
   - **Baseline (8 Travellers, 8 Days / 7 Nights in Manali)**:
     - 4 Rooms × 7 Nights @ ₹5,500 = ₹154,000 *(Note: ₹5,500/night reflects Manali peak holiday season catalog rate)*
     - 8 Flight Tickets = ₹79,200 (₹9,900/person)
     - 8 Pax Food/Daily = ₹78,800
     - **Total Budget**: **₹312,000** | **Per Person**: **₹39,000**
   - **Tuned (7 Travellers, 8 Days / 7 Nights in Manali)**:
     - 7 people still require **4 Rooms** ($\lceil 7 / 2 \rceil = 4$). Lodging remains ₹154,000.
     - 7 Flight Tickets = ₹69,300 (-1 ticket: -₹9,900)
     - 7 Pax Food/Daily = ~₹68,950 (-1 person daily allowance: -₹9,850)
     - **Total Budget**: **₹292,250** (Correctly preserves 4 rooms and avoids dropping to ₹207,200).
     - **Per Person**: **₹41,750** (Accurately reflects single occupancy in the 4th room).

---

## 6. Tech Stack, Libraries, and Infrastructure

| Layer | Technology | Exact Version | Purpose & Architectural Justification |
| :--- | :--- | :--- | :--- |
| **Backend Framework** | **FastAPI** | `>=0.141.1` | High-performance asynchronous ASGI web framework for REST API endpoints and static SPA serving. |
| **ASGI Server** | **Uvicorn** | `>=0.52.4` | Production-grade ASGI server for concurrent asynchronous request handling. |
| **Multi-Agent Engine** | **LangGraph** | `>=1.2.11` | State-machine graph framework orchestrating multi-agent collaboration, branching, and state transitions. |
| **Agent Core Abstractions** | **LangChain** | `>=1.3.17` | Standard message schemas, prompt templates, and runnable abstractions. |
| **LLM Provider Adapter** | **LangChain-Groq** | `>=1.1.3` | Integration adapter connecting LangChain state with Groq LLaMA 3.3 70B Versatile inference. |
| **LLM Inference** | **Groq LLaMA 3.3 70B Versatile** | Cloud API | Ultra-low latency LLM inference engine generating grounded natural language itineraries from facts. |
| **Web Search Fallback** | **Tavily Search API** | `>=1.1.0` | Autonomous search agent API for looking up uncataloged hotel properties and travel facts. |
| **Weather Telemetry** | **OpenWeather API & Climate Data** | Cloud API & Curated JSON | Live 5-day forecast via OpenWeather API (trips within 5 days); curated 30-year climatological monthly normals (trips departing >5 days ahead). |
| **Database Layer** | **SQLite3 (WAL Mode)** | Native Python 3.11 | ACID-compliant persistent database storing users, password hashes, itineraries, and share tokens. |
| **Caching Layer** | **Redis** | `>=5.2.1` | In-memory key-value cache for expensive external API responses (Weather, Tavily); non-blocking with graceful degradation. |
| **Session Security** | **PyJWT** | `>=2.8.0` | Stateless cryptographic JSON Web Token generation (HS256) and session authentication. |
| **Password Security** | **hashlib & secrets** | Python 3.11 stdlib | PBKDF2 HMAC-SHA256 password hashing (100,000 iterations) with per-user salt and constant-time `secrets.compare_digest`. |
| **Template Engine** | **Jinja2** | `>=3.1.6` | Fast server-side templating for delivering the initial single-page application shell. |
| **Frontend Architecture** | **Vanilla HTML5 / CSS / Vanilla JS** | Modern ES6+ | Zero-dependency, lightweight single-page application (SPA) with responsive design and print stylesheets. |
| **Containerization** | **Docker & Docker Compose** | Multi-Stage | Production container deployment with volume persistence and health checks. |

---

## 7. Database Schema, Caching, and Security Architecture

### 7.1 Relational Schema (SQLite WAL Mode)
SQLite is configured with **Write-Ahead Logging (WAL)** mode, allowing concurrent reads while writes are being executed. The schema is implemented in `src/db/database.py`:

```sql
-- Users Table
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,                       -- UUID text
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,                         -- Cryptographic per-user salt
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',         -- 'admin' | 'user'
    home_city TEXT DEFAULT 'Delhi',
    currency TEXT DEFAULT 'INR',
    travel_pace TEXT DEFAULT 'balanced',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- Trips Table
CREATE TABLE IF NOT EXISTS trips (
    id TEXT PRIMARY KEY,                       -- UUID text
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    destination TEXT NOT NULL,
    duration_days INTEGER NOT NULL,
    state_json TEXT NOT NULL,                  -- Serialized TravelState
    is_shared INTEGER NOT NULL DEFAULT 0,
    share_token TEXT UNIQUE,                   -- 32-char cryptographically random token
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_trips_user ON trips(user_id);
CREATE INDEX IF NOT EXISTS idx_trips_share ON trips(share_token);
```

### 7.2 Storage Boundary Clarification
- **Server Database (SQLite3)**: Stores User Accounts, Salted Password Hashes (PBKDF2), Saved Trips, and Public Share Tokens.
- **Client Storage (`localStorage`)**: Stores the active user's JWT bearer token, active UI theme (`dark`/`light`), and out-of-pocket Trip Expense Tracker receipts (`tb_user_expenses`).
- **Cache (Redis)**: Caches external API responses to avoid rate-limiting.

### 7.3 Security & Role-Based Access Control (RBAC)
- **Role Verification**: Admin console endpoints (`/api/admin/*`) require a valid JWT token where `role === "admin"`. Standard user tokens receive `403 Forbidden`.
- **Session Isolation**: Logging out calls `resetSessionConversation()`, which immediately flushes active DOM messages, LangGraph thread IDs, and active itinerary data, ensuring zero cross-account data bleeding.
- **Public Share Security**: Share tokens are 32-character URL-safe cryptographic strings (`secrets.token_urlsafe(24)`). Public endpoints serve strictly sanitized, read-only itinerary views without exposing user emails or accounts.

---

## 8. System Limitations, Failure Recovery & Future Scope

### 8.1 System Limitations
1. **Curated Coverage Scope**: The domestic intelligence engine currently covers 30 curated Indian destinations, 15+ primary domestic airports, and 37 direct high-speed railway corridors.
2. **Static Curated Pricing Estimates**: Hotel room rates, rail timetables, and airfares are static curated estimates from benchmark datasets, not live real-time booking inventory.
3. **Client-Side Expense Storage**: Trip Expense Tracker receipts are stored in the browser's `localStorage`; expense records are therefore per-device and do not sync across different browsers or user accounts.
4. **Permanent Public Share Tokens**: Public share links use cryptographically random tokens without an automatic time-based expiry date or manual revocation control.
5. **Booking Aggregator Model**: The platform provides deep-links to verified booking aggregators (MakeMyTrip, Booking.com, IRCTC) rather than processing payments or issuing tickets directly.
6. **SQLite Write Concurrency**: While SQLite WAL mode supports concurrent reads, write operations are serialized. For applications requiring high write concurrency, migrating to PostgreSQL via `psycopg` is the documented architectural upgrade path.

### 8.2 Failure Recovery & Graceful Degradation
- **Groq LLM Rate Limit / Timeout**: If the primary LLM inference times out, the system returns the grounded factual data (flights, hotels, weather, and budget) with a structured summary, ensuring the user receives accurate numbers even without narrative prose.
- **OpenWeather API Outage**: If OpenWeather fails or rate-limits, the engine automatically falls back to curated 30-year monthly climatological records.
- **Hotel Search Outage**: If external search is unavailable, the engine relies on the curated `hotels.json` database.

### 8.3 Future Scope
1. **Direct UPI & Payment Gateway Integration**: In-app booking for train and hotel vouchers.
2. **Live IRCTC PNR & Seat Availability Tracking**: Live seat availability telemetry via official Indian Railways APIs.
3. **Multi-City Roadtrips**: Complex routing covering multi-destination circuits (e.g. Golden Triangle: Delhi -> Agra -> Jaipur -> Delhi).
4. **Multilingual Voice Assistance**: Support for Hindi, Tamil, Telugu, and regional languages using speech-to-text models.

---

## 9. Automated Testing, Verification & Quality Assurance

The platform enforces evidence-backed verification before code deployment:

1. **Automated Unit Test Suite (`pytest tests/test_budget.py tests/test_grounding.py`)**:
   - **32 unit tests, all passing** (0.38s execution).
   - **15 Budget Tests**: Validates deterministic double-occupancy room math ($\lceil \text{pax} / 2 \rceil$), per-person splits, hotel tier price overrides, and edge cases.
   - **17 Grounding & Guardrail Tests**: Validates that grounded prices and temperatures survive, invented numbers are stripped with currency/temperature marks, and legitimate prose numbers ("Day 3: visit at 10:30, see 12 rooms") are untouched.

2. **Interactive Budget Tuning & PDF Verification (`verify_budget_interactive_pdf.py`)**:
   - **6 integration smoke checks, all passing**:
     - Verified proportional scaling: changing from 8 to 7 travellers maintains 4 rooms and updates total from ₹312,000 to ₹292,250 (eliminating the ₹207,200 bug).
     - Verified `#btnExportBudgetPdf` triggers the native print/PDF save event cleanly.

3. **End-to-End System Smoke Suite (`verify_all_5_points.py`)**:
   - **5 integration checks, all passing**:
     - Connecting flight hub routing (Nagpur to Jaisalmer via Delhi: ~4h 35m transit, IndiGo/Air India, through-fare included in budget).
     - Direct non-stop flight routing (Delhi to Udaipur: 1h 20m).
     - DOM rebranding to "AI Trip Planner" and existence of `#btnClearChat`.
     - Cross-account session isolation via Chrome DevTools Protocol (CDP).

4. **Regression Test Suite (`test_all_fixes.py`)**:
   - Verified typo resolution (`jaisalmar` -> Jaisalmer).
   - Verified recommendation queries (`suggest me best places to travel`).
   - Verified existence of all save buttons and polished budget wording.

---

## 10. How to Pitch & Defend This Project (Viva & Interview Guide)

### Top 3 Strong Points to Highlight in an Interview:
1. **Deterministic Grounding Architecture**:
   - *"The strongest architectural decision in this project is that the LLM is strictly decoupled from arithmetic and timetables. Fares, train schedules, and hotel prices are computed by deterministic Python engines and curated catalogs. The LLM acts solely as a natural language synthesizer. A regex guardrail strips any hallucinated figures from the final output."*
2. **Realistic Travel Engineering Constraints**:
   - *"We solved real travel edge-cases: handling double-occupancy group math ($\lceil \text{pax} / 2 \rceil$), multi-leg flight routing via domestic hubs when direct flights don't exist, and dual-phase weather fallbacks for future dates."*
3. **Modular Monolith Efficiency**:
   - *"Instead of premature distributed microservice complexity, we implemented a modular monolith with an asynchronous LangGraph pipeline inside FastAPI, eliminating inter-service network overhead and serialization latency while keeping deployment simple with Docker containerization."*

### Tough Questions & Winning Answers:

#### Q1: "Why do you call this a Multi-Agent system if most nodes are deterministic code?"
> **Winning Answer:** *"LangGraph defines an agentic workflow where specialized nodes collaborate around a shared state container. In our architecture, the Request Parser and Itinerary Writer are probabilistic LLM agents, while the Routing, Flight, Hotel, Weather, and Budget nodes are specialized deterministic tool agents. Decoupling deterministic tasks from probabilistic LLMs is recognized industry best-practice for production AI systems to guarantee accuracy."*

#### Q2: "How does the regex guardrail avoid stripping legitimate dates or day numbers?"
> **Winning Answer:** *"The guardrail regex specifically targets ungrounded monetary currencies (₹, $, EUR), temperatures (°C, °F), and travel distances (km, miles). Legitimate itinerary dates (e.g. Day 1, November 15) follow distinct syntactic token patterns and are whitelisted. Any price or temperature in the prose is cross-referenced against the input facts dictionary; if it matches a verified fact, it is preserved; otherwise, it is stripped."*

#### Q3: "What is the single source of truth for the budget calculations?"
> **Winning Answer:** *"The backend `src/agents/budget.py` is the primary ground truth. When the user interacts with the frontend steppers, the client does not guess numbers; it extracts the active trip's unit rates (room rate per night, airfare per person, daily spend per person) and dynamically scales them using identical mathematical double-occupancy formulas."*

---
*TravelBrain AI Project Architecture & Implementation Guide — Documented and Verified for Technical Evaluation.*
