"""LangChain LLM factory shared by the analysis steps (Steps 8 and 9).

LangChain imports are intentionally lazy so that the API can run (agent CRUD)
without the LangChain packages being installed. The model factory is only
invoked when an actual LLM call is needed.
"""
from __future__ import annotations

from typing import Any

from app.config import DEEPSEEK_API_KEY, OPENAI_API_KEY
from app.errors import ApiError

VENDORS = ("openai", "deepseek")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"


def _require_key(vendor: str) -> str:
    key = OPENAI_API_KEY if vendor == "openai" else DEEPSEEK_API_KEY
    if not key:
        raise ApiError(
            400,
            "LLM_CONFIGURATION_ERROR",
            f"Missing API key for provider '{vendor}'. "
            "Set the corresponding environment variable (OPENAI_API_KEY / DEEPSEEK_API_KEY).",
        )
    return key


def get_chat_model(vendor: str, model: str) -> Any:
    """Return a LangChain chat model for the given provider/model."""
    vendor = (vendor or "").lower()
    if vendor not in VENDORS:
        raise ApiError(400, "LLM_CONFIGURATION_ERROR", f"Unsupported provider: {vendor}")

    if vendor == "openai":
        api_key = _require_key("openai")
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise ApiError(
                500,
                "LLM_CONFIGURATION_ERROR",
                "langchain-openai is not installed.",
            ) from exc
        return ChatOpenAI(model=model, api_key=api_key)

    # deepseek: prefer the dedicated package, fall back to the OpenAI-compatible
    # endpoint when langchain-deepseek is unavailable.
    api_key = _require_key("deepseek")
    try:
        from langchain_deepseek import ChatDeepSeek

        return ChatDeepSeek(model=model, api_key=api_key)
    except ImportError:
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise ApiError(
                500,
                "LLM_CONFIGURATION_ERROR",
                "Neither langchain-deepseek nor langchain-openai is installed.",
            ) from exc
        return ChatOpenAI(model=model, api_key=api_key, base_url=DEEPSEEK_BASE_URL)


def build_agent(agent_record: dict, system_prompt: str | None = None) -> Any:
    """Build a LangChain Runnable: system prompt template + chat model.

    ``agent_record`` is a ``tblAgent`` row (snake_case keys). ``system_prompt``
    overrides the agent's stored prompt; when omitted, the stored prompt is used.
    """
    model = get_chat_model(agent_record["api_vendor"], agent_record["model"])
    try:
        from langchain_core.prompts import ChatPromptTemplate
    except ImportError as exc:
        raise ApiError(
            500,
            "LLM_CONFIGURATION_ERROR",
            "langchain-core is not installed.",
        ) from exc

    prompt_text = system_prompt if system_prompt is not None else (agent_record.get("prompt") or "")
    prompt = ChatPromptTemplate.from_messages(
        [("system", prompt_text), ("human", "{input}")]
    )
    return prompt | model
