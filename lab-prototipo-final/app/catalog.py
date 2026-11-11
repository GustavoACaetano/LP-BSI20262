"""Bounded experiment vocabulary and declared User-Agent catalog."""

import re
from typing import TypedDict


class UserAgentIdentity(TypedDict):
    provider: str
    category: str
    identification_state: str


VARIANTS: tuple[str, ...] = ("control", "link", "instruction", "transform")
CALLBACK_OUTCOMES = (
    "success",
    "repeat",
    "expired",
    "wrong_type",
    "wrong_answer",
    "unknown_token",
    "invalid_path",
    "storage_error",
)
# UA declarations only. No IP verification or authentication is implied.
CATALOG_VERSION = "2026-10-14"
UA_CATALOG = (
    ("OAI-SearchBot", "openai", "search"),
    ("ChatGPT-User", "openai", "user_triggered"),
    ("GPTBot", "openai", "crawler"),
    ("Claude-SearchBot", "anthropic", "search"),
    ("Claude-User", "anthropic", "user_triggered"),
    ("ClaudeBot", "anthropic", "crawler"),
    ("Perplexity-User", "perplexity", "user_triggered"),
    ("PerplexityBot", "perplexity", "search"),
)
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300, 900)
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32}$")


def identify(ua: str) -> UserAgentIdentity:
    for marker, provider, category in UA_CATALOG:
        if re.search(r"(?<![A-Za-z0-9_-])" + re.escape(marker) + r"(?![A-Za-z0-9_-])", ua, re.I):
            return {"provider": provider, "category": category, "identification_state": "declared"}
    return {"provider": "unknown", "category": "unknown", "identification_state": "unknown"}
