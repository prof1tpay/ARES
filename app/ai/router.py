
"""
ARES AI Router.

A1 — DeepSeek Flash: основной дешёвый маршрут.
A2 — Luna: сложные диалоги.
A3 — Analyst: аналитический слой, не отвечает клиенту.

ВАЖНО:
Router не отправляет сообщения самостоятельно.
Он только принимает решение о маршруте.
Фактический LLM client остаётся в существующем production layer.
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional


A1_MODEL = "deepseek/deepseek-v4-flash-0731"
A2_MODEL = "openai/gpt-5.6-luna"
A3_ROLE = "analyst"


@dataclass
class AIRoute:
    model: str
    reason: str
    tier: str


def _complexity_score(
    message: str,
    history_size: int = 0,
    *,
    user_stage: Optional[str] = None,
) -> int:
    """
    Conservative complexity score.

    Higher score => more suitable for A2.
    """

    text = (message or "").strip().lower()
    score = 0

    if len(text) > 700:
        score += 2
    elif len(text) > 350:
        score += 1

    if history_size >= 20:
        score += 2
    elif history_size >= 10:
        score += 1

    difficult_markers = (
        "почему",
        "объясни",
        "не понимаю",
        "проблема",
        "ошибка",
        "не работает",
        "что делать",
        "сомневаюсь",
        "почему так",
        "как это",
    )

    score += sum(1 for marker in difficult_markers if marker in text)

    if user_stage in {
        "qualified",
        "offer",
        "click",
        "registration",
        "deposit",
    }:
        score += 1

    return score


def choose_route(
    message: str,
    history_size: int = 0,
    *,
    user_stage: Optional[str] = None,
) -> AIRoute:
    """
    Выбирает модель для ответа клиенту.

    0–2  -> A1
    3+   -> A2
    """

    score = _complexity_score(
        message,
        history_size,
        user_stage=user_stage,
    )

    if score >= 3:
        return AIRoute(
            model=A2_MODEL,
            reason=f"complexity_score={score}",
            tier="A2",
        )

    return AIRoute(
        model=A1_MODEL,
        reason=f"complexity_score={score}",
        tier="A1",
    )


def route_message(
    message: str,
    history_size: int = 0,
    *,
    user_stage: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Public router API.
    """

    route = choose_route(
        message,
        history_size,
        user_stage=user_stage,
    )

    return {
        "model": route.model,
        "tier": route.tier,
        "reason": route.reason,
        "analyst": A3_ROLE,
    }


def analyst_model() -> str:
    """A3 никогда не используется как клиентский responder."""
    return A3_ROLE
