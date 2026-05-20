"""Predefined search strategies for each consumer research scenario."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SearchStrategy:
    """A single search strategy within a scenario."""

    query: str
    category: str
    preferred_indicators: list[str] = field(default_factory=list)
    fallback_queries: list[str] = field(default_factory=list)


@dataclass
class ScenarioConfig:
    """Configuration for a research scenario."""

    name: str
    display_name: str
    description: str
    strategies: list[SearchStrategy]
    max_questions: int = 8


SCENARIOS: dict[str, ScenarioConfig] = {
    "media": ScenarioConfig(
        name="media",
        display_name="媒介偏好 (Media Preferences)",
        description="社交媒体使用、流媒体消费、新闻获取渠道、广告触点偏好",
        strategies=[
            SearchStrategy(
                query="social media usage",
                category="Social Media",
                preferred_indicators=["Social media usage by brand", "Social media usage by network"],
                fallback_queries=["social network usage", "social media platforms"],
            ),
            SearchStrategy(
                query="streaming services",
                category="Streaming & Video",
                preferred_indicators=["Video streaming", "Streaming usage by brand"],
                fallback_queries=["video streaming platforms", "online video consumption"],
            ),
            SearchStrategy(
                query="news consumption sources",
                category="News Consumption",
                preferred_indicators=["News sources", "Media usage"],
                fallback_queries=["news media", "information sources"],
            ),
            SearchStrategy(
                query="podcast listening",
                category="Podcast & Audio",
                preferred_indicators=["Podcast", "Audio streaming"],
                fallback_queries=["audio content", "music streaming"],
            ),
            SearchStrategy(
                query="digital advertising attitudes",
                category="Advertising Touchpoints",
                preferred_indicators=["Advertising", "Ad attitudes"],
                fallback_queries=["online advertising", "advertising channels"],
            ),
        ],
    ),
    "profile": ScenarioConfig(
        name="profile",
        display_name="画像完善 (Consumer Profile)",
        description="兴趣爱好、生活方式、价值观、科技态度、品牌亲和力",
        strategies=[
            SearchStrategy(
                query="hobbies activities",
                category="Hobbies & Activities",
                preferred_indicators=["Hobbies & activities", "Leisure activities"],
                fallback_queries=["leisure activities", "free time activities"],
            ),
            SearchStrategy(
                query="personal interests topics",
                category="Interests",
                preferred_indicators=["Personal interests", "Interest topics"],
                fallback_queries=["interests and topics", "interest areas"],
            ),
            SearchStrategy(
                query="sports activities",
                category="Sports & Fitness",
                preferred_indicators=["Sports activities", "Fitness"],
                fallback_queries=["fitness activities", "exercise habits"],
            ),
            SearchStrategy(
                query="attitudes towards technology",
                category="Technology Attitudes",
                preferred_indicators=["Attitudes towards technology", "Innovation"],
                fallback_queries=["technology adoption", "tech attitudes"],
            ),
            SearchStrategy(
                query="attitudes sustainability environment",
                category="Sustainability Values",
                preferred_indicators=["Sustainability", "Environment"],
                fallback_queries=["environmental attitudes", "green lifestyle"],
            ),
        ],
    ),
    "purchase": ScenarioConfig(
        name="purchase",
        display_name="购买链路 (Purchase Journey)",
        description="购买频率、渠道偏好、决策因素、价格敏感度、线上线下偏好",
        strategies=[
            SearchStrategy(
                query="online shopping frequency",
                category="Shopping Frequency",
                preferred_indicators=["Online shopping", "Shopping frequency"],
                fallback_queries=["e-commerce usage", "online purchase frequency"],
            ),
            SearchStrategy(
                query="purchase criteria decision factors",
                category="Decision Factors",
                preferred_indicators=["Purchase criteria", "Decision factors"],
                fallback_queries=["buying criteria", "product selection factors"],
            ),
            SearchStrategy(
                query="brand loyalty price sensitivity",
                category="Brand vs Price",
                preferred_indicators=["Brand loyalty", "Price sensitivity", "Shopper typology"],
                fallback_queries=["shopper typology", "brand versus price"],
            ),
            SearchStrategy(
                query="purchase intention products",
                category="Purchase Intention",
                preferred_indicators=["Purchase intention", "Planned purchases"],
                fallback_queries=["buying intention", "planned product purchases"],
            ),
            SearchStrategy(
                query="online offline shopping channels",
                category="Channel Preferences",
                preferred_indicators=["Shopping channels", "Online vs offline"],
                fallback_queries=["retail channels", "shopping channel preference"],
            ),
        ],
    ),
}


def get_scenario(name: str) -> ScenarioConfig | None:
    return SCENARIOS.get(name)


def get_all_scenarios() -> list[ScenarioConfig]:
    return list(SCENARIOS.values())


def get_scenario_names() -> list[str]:
    return list(SCENARIOS.keys())
