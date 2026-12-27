"""LangChain LLM factory shared by the analysis steps (Steps 8 and 9).

LangChain imports are intentionally lazy so that the API can run (agent CRUD)
without the LangChain packages being installed. The model factory is only
invoked when an actual LLM call is needed.

Every agent prompt saved in ``tblAgent`` must include the standard variables
listed in :data:`PROMPT_VARIABLES`. The pre-editing process fills them with
the video's language, file name, duration, output size, transcription and the
available templates before invoking the saved agent.
"""
from __future__ import annotations

from typing import Any

from app.config import DEEPSEEK_API_KEY, OPENAI_API_KEY
from app.errors import ApiError

VENDORS = ("openai", "deepseek")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# Variables every saved agent prompt must provide a placeholder for.
PROMPT_VARIABLES = (
    "language_name",
    "file_name",
    "duration",
    "output_size",
    "video_transcription",
    "templates",
    "output_format",
)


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


def get_chat_model(vendor: str, model: str, effort: str = "") -> Any:
    """Return a LangChain chat model for the given provider/model/effort.

    ``effort`` is the reasoning effort saved on the agent (e.g. ``low``,
    ``medium``, ``high``). An empty value leaves the provider default in place;
    ``none`` disables reasoning (a no-op effort for OpenAI, ``thinking`` off for
    DeepSeek).
    """
    vendor = (vendor or "").lower()
    if vendor not in VENDORS:
        raise ApiError(400, "LLM_CONFIGURATION_ERROR", f"Unsupported provider: {vendor}")
    effort = (effort or "").strip().lower()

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
        options: dict[str, Any] = {"reasoning_effort": effort} if effort else {}
        return ChatOpenAI(model=model, api_key=api_key, **options)

    # deepseek: prefer the dedicated package, fall back to the OpenAI-compatible
    # endpoint when langchain-deepseek is unavailable.
    api_key = _require_key("deepseek")
    deepseek_options: dict[str, Any] = {}
    if effort == "none":
        # DeepSeek toggles the thinking mode through the request body.
        deepseek_options["extra_body"] = {"thinking": {"type": "disabled"}}
    elif effort:
        deepseek_options["reasoning_effort"] = effort
    try:
        from langchain_deepseek import ChatDeepSeek

        return ChatDeepSeek(model=model, api_key=api_key, **deepseek_options)
    except ImportError:
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise ApiError(
                500,
                "LLM_CONFIGURATION_ERROR",
                "Neither langchain-deepseek nor langchain-openai is installed.",
            ) from exc
        return ChatOpenAI(
            model=model, api_key=api_key, base_url=DEEPSEEK_BASE_URL, **deepseek_options
        )


def missing_prompt_variables(prompt: str) -> list[str]:
    """Return the required ``{variable}`` placeholders missing from a prompt."""
    text = prompt or ""
    return [name for name in PROMPT_VARIABLES if f"{{{name}}}" not in text]


def validate_agent_prompt(prompt: str) -> None:
    """Raise ``AGENT_PROMPT_INVALID`` when the prompt misses required variables."""
    missing = missing_prompt_variables(prompt)
    if missing:
        placeholders = ", ".join(f"{{{name}}}" for name in missing)
        raise ApiError(
            400,
            "AGENT_PROMPT_INVALID",
            f"The agent prompt must include all required variables: {placeholders}.",
        )


def build_agent(agent_record: dict, variables: dict[str, Any] | None = None) -> Any:
    """Build a LangChain Runnable from the prompt saved on the agent.

    ``agent_record`` is a ``tblAgent`` row (snake_case keys). The stored prompt
    is the only message sent to the model and must contain every placeholder
    listed in :data:`PROMPT_VARIABLES`. When ``variables`` is provided, those
    placeholders are filled immediately; otherwise the returned runnable
    expects them at invoke time.
    """
    prompt_text = agent_record.get("prompt") or ""
    validate_agent_prompt(prompt_text)
    model = get_chat_model(
        agent_record["api_vendor"],
        agent_record["model"],
        agent_record.get("effort") or "",
    )
    try:
        from langchain_core.prompts import ChatPromptTemplate
    except ImportError as exc:
        raise ApiError(
            500,
            "LLM_CONFIGURATION_ERROR",
            "langchain-core is not installed.",
        ) from exc

    prompt = ChatPromptTemplate.from_messages([("system", prompt_text)])
    allowed_variables = set(PROMPT_VARIABLES)
    unknown = sorted(name for name in prompt.input_variables if name not in allowed_variables)
    if unknown:
        placeholders = ", ".join(f"{{{name}}}" for name in unknown)
        allowed = ", ".join(f"{{{name}}}" for name in PROMPT_VARIABLES)
        raise ApiError(
            400,
            "AGENT_PROMPT_INVALID",
            f"The agent prompt uses unknown variables: {placeholders}. "
            f"Allowed variables: {allowed}.",
        )
    if variables is not None:
        values = {name: str(variables.get(name, "") or "") for name in PROMPT_VARIABLES}
        prompt = prompt.partial(**values)
    return prompt | model


def _response_text(response: Any) -> str:
    """Extract plain text from a LangChain AIMessage (or plain string)."""
    content = getattr(response, "content", response)
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                parts.append(str(block.get("text") or block.get("content") or ""))
            else:
                parts.append(str(block))
        return "".join(parts)
    return str(content or "")


def invoke_agent(
    agent_record: dict,
    variables: dict[str, Any],
) -> str:
    """Invoke the saved agent with the prompt variables filled and return its text."""
    chain = build_agent(agent_record, variables)
    response = chain.invoke({})
    return _response_text(response).strip()
