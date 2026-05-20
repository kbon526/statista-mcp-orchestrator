"""Consumer Research MCP Server entry point."""

from __future__ import annotations

import json
import logging
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from mcp.server.fastmcp import FastMCP

from statista_consumer_mcp.models import Settings
from statista_consumer_mcp.statista_client import StatistaClient

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)

settings = Settings()


@dataclass
class AppContext:
    statista: StatistaClient


@asynccontextmanager
async def app_lifespan(server: FastMCP):
    client = StatistaClient(
        base_url=settings.statista_base_url,
        api_key=settings.statista_api_key,
        timeout=settings.statista_timeout,
    )
    await client.start()
    logger.info("Statista client connected")
    try:
        yield AppContext(statista=client)
    finally:
        await client.stop()
        logger.info("Statista client disconnected")


mcp = FastMCP(
    "statista-consumer-research",
    instructions="面向消费者调研的 MCP 服务器，基于 Statista 消费者洞察数据。支持画像解析、媒介偏好分析、消费者画像完善、购买链路分析。",
    lifespan=app_lifespan,
)


def _get_statista(ctx) -> StatistaClient:
    """Extract StatistaClient from MCP context."""
    return ctx.request_context.lifespan_context.statista


def _format_result(data: Any) -> str:
    if isinstance(data, str):
        return data
    return json.dumps(data, ensure_ascii=False, indent=2)


# ── Pass-through tools ──


@mcp.tool()
async def search_consumer_questions(ctx, query: str) -> str:
    """搜索 Statista 消费者洞察问卷中的问题和答案。

    返回 question/answer ID，可用于 fetch_consumer_crosstab 工具。

    Args:
        query: 简短精确的搜索词（如 "social media usage", "age groups", "smartphone brands"）
    """
    client = _get_statista(ctx)
    result = await client.search_consumer_insights(query)
    return _format_result(result)


@mcp.tool()
async def fetch_consumer_crosstab(
    ctx,
    rows: str,
    columns: str | None = None,
    filters: list[str] | None = None,
    country: str = "USA",
    year: int | None = None,
) -> str:
    """获取消费者洞察交叉表数据。

    交叉表读法："回答了 columns 为 A 的人中，有 X% 也回答了 rows 为 B"。

    Args:
        rows: 单个 question ID 或 answer ID（从 search_consumer_questions 获取）
        columns: 单个 question ID 或 answer ID（可选）
        filters: answer ID 列表，用于筛选目标人群（如按年龄、性别过滤）
        country: ISO 3166-1 alpha-3 国家代码，默认 USA
        year: 指定调查年份（可选）
    """
    client = _get_statista(ctx)
    result = await client.fetch_consumer_insights(
        rows=rows,
        columns=columns,
        filters=filters,
        country=country,
        year=year,
    )
    return _format_result(result)


# ── Persona and enrichment tools (imported after Phase 2 & 3) ──

def _register_advanced_tools():
    """Register persona and enrichment tools. Called at import time."""
    try:
        from statista_consumer_mcp.persona import parse_persona

        @mcp.tool()
        async def resolve_demographic_filters(
            ctx,
            persona_description: str,
            country: str = "USA",
        ) -> str:
            """解析消费者画像描述，返回对应的 Statista 人口统计 filter ID 映射。

            用于调试和确认画像解析结果。

            Args:
                persona_description: 画像描述（如 "20-35岁男性"、"female millennials"、"Gen Z women"）
                country: ISO 3166-1 alpha-3 国家代码，默认 USA
            """
            persona = parse_persona(persona_description, country)
            return _format_result(persona.model_dump())

    except ImportError:
        logger.debug("persona module not available, skipping resolve_demographic_filters tool")

    try:
        from statista_consumer_mcp.orchestrator import run_enrichment

        @mcp.tool()
        async def enrich_persona(
            ctx,
            persona_description: str,
            country: str = "USA",
            year: int | None = None,
            scenarios: list[str] | None = None,
        ) -> str:
            """消费者画像富化：输入基础画像，自动搜索 Statista 数据库，返回多场景结构化洞察。

            三大场景：
            - media: 媒介偏好（社交媒体、流媒体、新闻消费、广告触点）
            - profile: 画像完善（兴趣爱好、生活方式、价值观、品牌亲和力）
            - purchase: 购买链路（购买频率、渠道偏好、决策因素、价格敏感度）

            Args:
                persona_description: 画像描述（如 "美国20-35岁男性"、"US female millennials"）
                country: ISO 3166-1 alpha-3 国家代码，默认 USA
                year: 指定调查年份（可选）
                scenarios: 要执行的场景列表，可选 ["media", "profile", "purchase"]，默认全部执行
            """
            client = _get_statista(ctx)
            result = await run_enrichment(
                client=client,
                persona_description=persona_description,
                country=country,
                year=year,
                scenario_names=scenarios,
                max_concurrent=settings.statista_max_concurrent,
            )
            return _format_result(result.model_dump())

    except ImportError:
        logger.debug("orchestrator module not available, skipping enrich_persona tool")


_register_advanced_tools()


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
