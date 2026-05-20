# statista-mcp-orchestrator

An opinionated orchestration layer on top of [Statista's official MCP API](https://www.statista.com/), built for consumer-research workflows.

It wraps Statista's `search-consumer-insights` and `fetch-consumer-insights` endpoints with three things they don't ship out of the box:

1. **Persona parsing** — turn natural language like `"US female millennials"` or `"美国20-35岁男性"` into the right Statista demographic answer-IDs (gender, age brackets, generation).
2. **Pre-baked research scenarios** — three curated scenarios (`media`, `profile`, `purchase`), each with a hand-tuned set of search queries, preferred indicators, and fallback queries.
3. **A search → score → fetch → parse pipeline** — runs all scenarios concurrently, picks the best questions per category, fetches crosstabs filtered by the parsed persona, and returns a structured `EnrichmentResult`.

The result is a single MCP tool call that takes a persona description and returns a multi-scenario consumer-insight report, instead of dozens of manual Statista searches.

> **You need a Statista API key.** This is a thin, opinionated layer — Statista's data, search, and crosstab endpoints do the heavy lifting. Without an API key the server boots but every tool call will fail.

## Tools exposed

| Tool | Purpose |
|---|---|
| `search_consumer_questions(query)` | Pass-through to Statista's question search. Returns question/answer IDs. |
| `fetch_consumer_crosstab(rows, columns?, filters?, country, year?)` | Pass-through to Statista's crosstab fetch. |
| `resolve_demographic_filters(persona_description, country)` | Debug helper — parse a persona string and show which Statista filter IDs it maps to. |
| `enrich_persona(persona_description, country, year?, scenarios?)` | The main entry point. Runs all scenarios for the persona, returns a structured `EnrichmentResult`. |

## Scenarios

| Scenario | Coverage |
|---|---|
| `media` | Social media usage, streaming, news consumption, podcasts, advertising touchpoints |
| `profile` | Hobbies, personal interests, sports & fitness, technology attitudes, sustainability values |
| `purchase` | Shopping frequency, decision factors, brand-vs-price typology, purchase intention, channel preferences |

Each scenario has 5 search strategies; each strategy has a primary query, a list of preferred indicator names (used for scoring), and fallback queries. See `src/statista_consumer_mcp/scenarios.py` to extend or modify.

## Persona parsing

The persona parser recognises:

- **Country** (`USA`, `GBR`, `DEU`, `FRA`, `CHN`, `JPN`, `KOR`, `IND`, `BRA`, `AUS`, `CAN`, `MEX`, `ESP`, `ITA`) — accepts ISO codes, English names, and Chinese names.
- **Gender** — `male`/`female`/`men`/`women`/`男性`/`女性`.
- **Age** — numeric ranges like `20-35`, `aged 25 to 34`, `20到35岁`, mapped to Statista's quota brackets (18-24, 25-34, 35-44, 45-54, 55-64) or 10-year brackets.
- **Generation** — `Gen Z`, `Millennials`, `Gen X`, `Baby Boomers`, plus Chinese variants.

When the requested age range doesn't line up exactly with a Statista bracket, the result includes an `approximations` list so callers can flag the imprecision.

## Quickstart

### 1. Install

Requires Python 3.11+. Recommended install with [`uv`](https://github.com/astral-sh/uv):

```bash
git clone https://github.com/kbon526/statista-mcp-orchestrator.git
cd statista-mcp-orchestrator
uv sync
```

Or with plain `pip`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Configure

```bash
cp .env.example .env
# edit .env and put in your Statista API key
```

Required:

```
STATISTA_API_KEY=your-statista-api-key
```

Optional (defaults shown):

```
STATISTA_BASE_URL=https://api.statista.ai/v1/mcp
STATISTA_TIMEOUT=30
STATISTA_MAX_CONCURRENT=4
```

### 3. Run as an MCP server

```bash
uv run statista-consumer-mcp
# or
python -m statista_consumer_mcp
```

The server speaks MCP over stdio. Wire it into Claude Desktop / any MCP client by pointing the client at the command above.

### Claude Desktop config example

```json
{
  "mcpServers": {
    "statista-consumer": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/statista-mcp-orchestrator", "run", "statista-consumer-mcp"],
      "env": {
        "STATISTA_API_KEY": "your-key"
      }
    }
  }
}
```

## Example flow

```
User: "Build me a media + purchase profile for US female millennials."

→ Claude calls enrich_persona(
    persona_description="US female millennials",
    scenarios=["media", "purchase"]
  )

→ Server:
    1. Parses persona → country=USA, filters=[v0014_demo_gender#1, v0013g_demo_generation#3]
    2. For each scenario, runs ~5 searches in parallel against Statista
    3. Scores returned questions, picks top N per category
    4. Fetches crosstabs for each, filtered by the persona
    5. Returns EnrichmentResult with sorted percentage breakdowns
```

## Project layout

```
src/statista_consumer_mcp/
├── server.py            # FastMCP entrypoint, exposes the 4 tools
├── statista_client.py   # JSON-RPC 2.0 client for the Statista MCP endpoint
├── persona.py           # Natural language → demographic filter IDs
├── scenarios.py         # Scenario definitions (media / profile / purchase)
├── orchestrator.py      # search → score → fetch → parse pipeline
└── models.py            # Pydantic models
```

## Customising scenarios

Add a new scenario by appending to `SCENARIOS` in `scenarios.py`:

```python
"automotive": ScenarioConfig(
    name="automotive",
    display_name="Automotive Buying",
    description="Vehicle ownership, EV intent, dealer preferences",
    strategies=[
        SearchStrategy(
            query="electric vehicle purchase intention",
            category="EV Intent",
            preferred_indicators=["EV intention", "Electric vehicle"],
            fallback_queries=["electric car interest"],
        ),
        # ...
    ],
),
```

The orchestrator picks scenarios up automatically — no other code change needed.

## Disclaimer

- This project is **not affiliated with or endorsed by Statista**. It is a third-party client that calls the official Statista MCP API. You are responsible for complying with Statista's terms of service and your own license agreement when using this tool.
- The persona parser uses heuristics; verify `approximations` in the result before drawing conclusions from age-bracketed data.

## License

[MIT](LICENSE).
