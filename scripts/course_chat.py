"""Configure course chat generation. Retrieval embeddings stay local."""

import math
import os
from pathlib import Path

from dotenv import dotenv_values

CHEAPERINFERENCE_URL = "https://api.cheaperinference.com/v1"
HOSTED_MODEL = "glm-5.3-flash"
HOSTED_COMPARE_MODEL = "gpt-oss-120b"
DEFAULT_API_TIMEOUT_SECONDS = 60
STUDENT_MODELS = (HOSTED_MODEL, HOSTED_COMPARE_MODEL, "gpt-5.6-luna")
OLLAMA_OPTIONS = {"temperature": 0.0, "reasoning": False, "format": "json", "num_ctx": 8192}


def course_settings():
    return {**dotenv_values(Path(__file__).resolve().parents[1] / ".env"), **os.environ}


def chat_provider():
    return "cheaperinference" if course_settings().get("OPENAI_BASE_URL") else "ollama"


def chat_model_id(local_model, *, hosted_model=HOSTED_MODEL):
    return hosted_model if chat_provider() == "cheaperinference" else local_model


def api_timeout_seconds(settings=None, *, default=DEFAULT_API_TIMEOUT_SECONDS):
    settings = course_settings() if settings is None else settings
    try:
        timeout = float(settings.get("OPENAI_TIMEOUT_SECONDS", default))
    except (TypeError, ValueError):
        timeout = 0
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("OPENAI_TIMEOUT_SECONDS must be a positive number")
    return timeout


def chat_options(*, default_timeout=DEFAULT_API_TIMEOUT_SECONDS):
    if chat_provider() == "cheaperinference":
        options = {"temperature": 0.0, "format": "json", "endpoint": "chat_completions"}
        timeout = api_timeout_seconds(default=default_timeout)
        if timeout != DEFAULT_API_TIMEOUT_SECONDS:
            options["timeout_seconds"] = timeout
        return options
    return OLLAMA_OPTIONS.copy()


def response_format(format):
    if format == "json":
        return {"type": "json_object"}
    if isinstance(format, dict):
        return {"type": "json_schema", "json_schema": {
            "name": format.get("title", "course_response"), "schema": format,
        }}
    return None


def create_chat_model(model_id=None, *, local_model="gemma4:e2b",
                      default_timeout=DEFAULT_API_TIMEOUT_SECONDS, **options):
    model_id = model_id or chat_model_id(local_model)
    if chat_provider() == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(model=model_id, **{**OLLAMA_OPTIONS, **options})

    settings = course_settings()
    key = settings.get("OPENAI_API_KEY")
    if not key or key == "ci_live_replace_me":
        raise ValueError("Set OPENAI_API_KEY to your student key in the repository .env")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model_id,
        api_key=key,
        base_url=settings["OPENAI_BASE_URL"],
        temperature=options.get("temperature", 0.0),
        max_retries=0,
        timeout=api_timeout_seconds(settings, default=default_timeout),
        use_responses_api=False,
        model_kwargs={"response_format": response_format(options.get("format", "json"))}
        if options.get("format", "json") is not None else {},
    )


def supports_chat_format(model):
    fields = getattr(type(model), "model_fields", {})
    return "format" in fields or "openai_api_base" in fields


def with_chat_format(model, format):
    fields = getattr(type(model), "model_fields", {})
    if "format" in fields:
        return model.model_copy(update={"format": format})
    if "openai_api_base" in fields:
        kwargs = {key: value for key, value in model.model_kwargs.items() if key != "response_format"}
        if format is not None:
            kwargs["response_format"] = response_format(format)
        return model.model_copy(update={"model_kwargs": kwargs})
    return model


def chat_completion_reason(reply):
    metadata = reply.response_metadata
    reason = metadata.get("done_reason") or metadata.get("finish_reason")
    if reason == "stop":
        return "end_turn"
    if reason == "tool_calls":
        return "tool_use"
    return reason
