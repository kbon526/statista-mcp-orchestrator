"""Pydantic models for consumer research MCP."""

from __future__ import annotations

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    statista_api_key: str
    statista_base_url: str = "https://api.statista.ai/v1/mcp"
    statista_timeout: float = 30.0
    statista_max_concurrent: int = 4

    model_config = {"env_prefix": "", "env_file": ".env"}


class ParsedPersona(BaseModel):
    """Parsed consumer persona with demographic filter IDs."""

    country: str = Field(description="ISO 3166-1 alpha-3 country code")
    gender_filter: str | None = Field(default=None, description="Statista answer ID for gender")
    age_filters: list[str] = Field(default_factory=list, description="Statista answer IDs for age brackets")
    income_filters: list[str] = Field(default_factory=list, description="Statista answer IDs for income brackets")
    other_filters: list[str] = Field(default_factory=list, description="Additional filter IDs")
    approximations: list[str] = Field(default_factory=list, description="Warnings about imprecise mappings")

    @property
    def all_filters(self) -> list[str]:
        filters = []
        if self.gender_filter:
            filters.append(self.gender_filter)
        filters.extend(self.age_filters)
        filters.extend(self.income_filters)
        filters.extend(self.other_filters)
        return filters


class InsightItem(BaseModel):
    """A single data point from a crosstab result."""

    name: str
    percentage: float
    respondents: int | None = None


class ScenarioResult(BaseModel):
    """Result for one research scenario."""

    scenario: str
    display_name: str
    categories: dict[str, list[InsightItem]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class EnrichmentResult(BaseModel):
    """Full enrichment result across all scenarios."""

    persona_description: str
    country: str
    filters_used: list[str]
    approximations: list[str] = Field(default_factory=list)
    status: str = "complete"
    scenarios: list[ScenarioResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
