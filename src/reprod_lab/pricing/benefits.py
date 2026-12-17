"""Claimed API grants are separate resources, never extra logged-in capacity."""

from __future__ import annotations

from dataclasses import dataclass

OPENAI: str = "https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions"
ANTHROPIC: str = "https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans"
GOOGLE: str = "https://developers.google.com/program/plans-and-pricing"


@dataclass(frozen=True, slots=True)
class Benefit:
    provider: str
    usd: float
    source: str


# Monthly consumer renewal, after activation; each plan is an alternative.
GRANTS: dict[str, Benefit] = {
    **{
        f"ChatGPT Pro {price}": Benefit("OpenAI", price, OPENAI)
        for price in (100, 200, 500)
    },
    "Claude Max": Benefit("Anthropic", 100, ANTHROPIC),
    "Claude Ultra": Benefit("Anthropic", 200, ANTHROPIC),
    "Google AI Pro": Benefit("Google", 10, GOOGLE),
    "Google AI Ultra 5x": Benefit("Google", 40, GOOGLE),
    "Google AI Ultra 20x": Benefit("Google", 100, GOOGLE),
}
