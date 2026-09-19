"""
ARES production AI bridge.

ARES decides WHICH model should handle the message.
Existing production LLMClient remains responsible for the actual API call.
"""

from typing import Any, Dict, List, Optional


async def generate_with_ares(
    llm_client: Any,
    route: Dict[str, Any],
    history: List[Dict[str, Any]],
    system_prompt: str,
    user_message: str,
    **kwargs: Any,
) -> Any:
    """
    Route through ARES, then delegate the actual request
    to the existing production LLMClient.
    """

    model = route.get("model")

    if not model:
        raise ValueError("ARES route has no model")

    messages = []

    if system_prompt:
        messages.append({
            "role": "system",
            "content": system_prompt,
        })

    messages.extend(history)

    messages.append({
        "role": "user",
        "content": user_message,
    })

    return await llm_client.generate(
        model=model,
        messages=messages,
        **kwargs,
    )
