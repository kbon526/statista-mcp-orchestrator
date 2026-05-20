"""Orchestrator: search → select → fetch → structure pipeline."""

from __future__ import annotations

import logging
from typing import Any

import anyio

from statista_consumer_mcp.models import (
    EnrichmentResult,
    InsightItem,
    ParsedPersona,
    ScenarioResult,
)
from statista_consumer_mcp.persona import parse_persona
from statista_consumer_mcp.scenarios import (
    ScenarioConfig,
    SearchStrategy,
    get_all_scenarios,
    get_scenario,
)
from statista_consumer_mcp.statista_client import StatistaClient, StatistaClientError

logger = logging.getLogger(__name__)


async def run_enrichment(
    client: StatistaClient,
    persona_description: str,
    country: str = "USA",
    year: int | None = None,
    scenario_names: list[str] | None = None,
    max_concurrent: int = 4,
) -> EnrichmentResult:
    """Run the full enrichment pipeline for a persona across scenarios."""

    persona = parse_persona(persona_description, country)

    # Resolve which scenarios to run
    if scenario_names:
        configs = [get_scenario(n) for n in scenario_names]
        configs = [c for c in configs if c is not None]
    else:
        configs = get_all_scenarios()

    if not configs:
        return EnrichmentResult(
            persona_description=persona_description,
            country=persona.country,
            filters_used=persona.all_filters,
            approximations=persona.approximations,
            status="error",
            warnings=["No valid scenarios specified"],
        )

    # Run all scenarios concurrently
    semaphore = anyio.Semaphore(max_concurrent)
    scenario_results: list[ScenarioResult] = []
    all_warnings: list[str] = []

    async with anyio.create_task_group() as tg:
        for config in configs:
            tg.start_soon(
                _run_scenario,
                client, config, persona, year, semaphore,
                scenario_results, all_warnings,
            )

    status = "complete"
    if all_warnings:
        status = "partial"
    if not any(sr.categories for sr in scenario_results):
        status = "error"
        all_warnings.append("No data retrieved for any scenario")

    return EnrichmentResult(
        persona_description=persona_description,
        country=persona.country,
        filters_used=persona.all_filters,
        approximations=persona.approximations,
        status=status,
        scenarios=scenario_results,
        warnings=all_warnings,
    )


async def _run_scenario(
    client: StatistaClient,
    config: ScenarioConfig,
    persona: ParsedPersona,
    year: int | None,
    semaphore: anyio.Semaphore,
    results_out: list[ScenarioResult],
    warnings_out: list[str],
) -> None:
    """Run a single scenario: search for questions, then fetch crosstabs."""
    scenario_result = ScenarioResult(
        scenario=config.name,
        display_name=config.display_name,
    )

    # Phase 1: Search for relevant questions across all strategies
    question_candidates: list[tuple[str, dict]] = []  # (category, question_info)

    for strategy in config.strategies:
        questions = await _search_with_fallback(client, strategy, semaphore)
        if not questions:
            scenario_result.warnings.append(f"No results for category: {strategy.category}")
            continue
        for q in questions[:3]:  # Take top 3 per strategy
            question_candidates.append((strategy.category, q))

    if not question_candidates:
        scenario_result.warnings.append(f"No questions found for scenario: {config.display_name}")
        results_out.append(scenario_result)
        warnings_out.extend(scenario_result.warnings)
        return

    # Phase 2: Score and select top questions
    selected = _select_questions(question_candidates, config.max_questions)

    # Phase 3: Fetch crosstabs for selected questions
    for category, question_info in selected:
        question_id = question_info.get("question_id") or question_info.get("id", "")
        if not question_id:
            continue

        async with semaphore:
            insights = await _fetch_and_parse(
                client, question_id, persona, year
            )

        if insights:
            label = question_info.get("label", question_info.get("question", category))
            key = f"{category}: {label}"
            scenario_result.categories[key] = insights
        else:
            scenario_result.warnings.append(
                f"No crosstab data for: {question_info.get('label', question_id)}"
            )

    results_out.append(scenario_result)
    warnings_out.extend(scenario_result.warnings)


async def _search_with_fallback(
    client: StatistaClient,
    strategy: SearchStrategy,
    semaphore: anyio.Semaphore,
) -> list[dict]:
    """Search for questions, trying fallback queries if primary fails."""
    queries = [strategy.query] + strategy.fallback_queries

    for query in queries:
        async with semaphore:
            try:
                result = await client.search_consumer_insights(query)
            except StatistaClientError as e:
                logger.warning("Search failed for %r: %s", query, e)
                continue
            except Exception as e:
                logger.warning("Unexpected error searching %r: %s", query, e)
                continue

        questions = _extract_questions(result)
        if questions:
            # Score by preferred indicators
            scored = _score_questions(questions, strategy.preferred_indicators)
            return scored

    return []


def _extract_questions(search_result: Any) -> list[dict]:
    """Extract question entries from a Statista search result."""
    if isinstance(search_result, list):
        return search_result
    if isinstance(search_result, dict):
        # Try common response shapes
        for key in ("questions", "results", "data", "items"):
            if key in search_result and isinstance(search_result[key], list):
                return search_result[key]
        # If the dict itself looks like a single question
        if "question_id" in search_result or "id" in search_result:
            return [search_result]
    if isinstance(search_result, str):
        # Try parsing as formatted text — extract question IDs
        import json as _json
        try:
            parsed = _json.loads(search_result)
            return _extract_questions(parsed)
        except (ValueError, TypeError):
            pass
    return []


def _score_questions(
    questions: list[dict],
    preferred_indicators: list[str],
) -> list[dict]:
    """Score and sort questions by relevance."""

    def score(q: dict) -> float:
        s = 0.0
        indicator = q.get("indicator", q.get("label", "")).lower()
        for pref in preferred_indicators:
            if pref.lower() in indicator:
                s += 10.0
                break
        # Prefer questions with more answers (richer data)
        answers = q.get("answers", [])
        if isinstance(answers, list):
            s += min(len(answers), 10) * 0.5
        return s

    return sorted(questions, key=score, reverse=True)


def _select_questions(
    candidates: list[tuple[str, dict]],
    max_questions: int,
) -> list[tuple[str, dict]]:
    """Select top questions, ensuring category diversity."""
    # Take at most 2 per category, then fill up to max_questions
    by_category: dict[str, list[tuple[str, dict]]] = {}
    for cat, q in candidates:
        by_category.setdefault(cat, []).append((cat, q))

    selected: list[tuple[str, dict]] = []
    # First pass: 1 per category
    for cat, items in by_category.items():
        if items and len(selected) < max_questions:
            selected.append(items[0])
    # Second pass: fill remaining
    for cat, items in by_category.items():
        for item in items[1:]:
            if len(selected) >= max_questions:
                break
            selected.append(item)

    return selected[:max_questions]


async def _fetch_and_parse(
    client: StatistaClient,
    question_id: str,
    persona: ParsedPersona,
    year: int | None,
) -> list[InsightItem]:
    """Fetch a crosstab and parse into InsightItem list."""
    filters = persona.all_filters
    try:
        result = await client.fetch_consumer_insights(
            rows=question_id,
            filters=filters if filters else None,
            country=persona.country,
            year=year,
        )
    except StatistaClientError as e:
        logger.warning("Fetch failed for %s: %s", question_id, e)
        # Retry without filters if filter-related error
        if filters and ("split" in str(e).lower() or "filter" in str(e).lower()):
            try:
                result = await client.fetch_consumer_insights(
                    rows=question_id,
                    country=persona.country,
                    year=year,
                )
            except Exception:
                return []
        else:
            return []
    except Exception as e:
        logger.warning("Unexpected error fetching %s: %s", question_id, e)
        return []

    return _parse_crosstab(result)


def _parse_crosstab(result: Any) -> list[InsightItem]:
    """Parse a crosstab result into a sorted list of InsightItems."""
    items: list[InsightItem] = []

    if isinstance(result, dict):
        # Try chart.data structure
        chart = result.get("chart", result)
        data = chart.get("data", chart)

        if isinstance(data, dict):
            # data is column-keyed: {"Total": [{name, percentage, respondents}, ...]}
            for col_name, col_items in data.items():
                if isinstance(col_items, list):
                    for entry in col_items:
                        if isinstance(entry, dict) and "percentage" in entry:
                            items.append(InsightItem(
                                name=entry.get("name", "Unknown"),
                                percentage=float(entry["percentage"]),
                                respondents=entry.get("respondents"),
                            ))
                    break  # Use first column (usually "Total" or the filtered group)
        elif isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and "percentage" in entry:
                    items.append(InsightItem(
                        name=entry.get("name", "Unknown"),
                        percentage=float(entry["percentage"]),
                        respondents=entry.get("respondents"),
                    ))

        # Also try "tables" structure
        if not items and "tables" in result:
            for table in result["tables"]:
                if isinstance(table, dict):
                    rows = table.get("rows", [])
                    for row in rows:
                        if isinstance(row, dict):
                            name = row.get("label", row.get("name", "Unknown"))
                            for cell in row.get("cells", []):
                                if isinstance(cell, dict) and "percentage" in cell:
                                    items.append(InsightItem(
                                        name=name,
                                        percentage=float(cell["percentage"]),
                                        respondents=cell.get("respondents"),
                                    ))

    elif isinstance(result, str):
        # Try to parse formatted text — look for percentage patterns
        import re
        for line in result.split("\n"):
            m = re.search(r"(.+?)\s+(\d+\.?\d*)%", line)
            if m:
                items.append(InsightItem(
                    name=m.group(1).strip(),
                    percentage=float(m.group(2)),
                ))

    # Sort by percentage descending, take top 10
    items.sort(key=lambda x: x.percentage, reverse=True)
    return items[:10]
