"""Configure course chat generation. Retrieval embeddings stay local."""

import os
from pathlib import Path

from dotenv import dotenv_values

CHEAPERINFERENCE_URL = "https://api.cheaperinference.com/v1"
HOSTED_MODEL = "glm-5.3-flash"
HOSTED_COMPARE_MODEL = "gpt-oss-120b"
STUDENT_MODELS = (HOSTED_MODEL, HOSTED_COMPARE_MODEL, "gpt-5.6-luna")
OLLAMA_OPTIONS = {"temperature": 0.0, "reasoning": False, "format": "json", "num_ctx": 8192}


def course_settings():
    return {**dotenv_values(Path(__file__).resolve().parents[1] / ".env"), **os.environ}


def chat_provider():
    return "cheaperinference" if course_settings().get("OPENAI_BASE_URL") else "ollama"


def chat_model_id(local_model):
    return HOSTED_MODEL if chat_provider() == "cheaperinference" else local_model


def chat_options():
    if chat_provider() == "cheaperinference":
        return {"temperature": 0.0, "format": "json", "endpoint": "chat_completions"}
    return OLLAMA_OPTIONS.copy()


def response_format(format):
    if format == "json":
        return {"type": "json_object"}
    if isinstance(format, dict):
        return {"type": "json_schema", "json_schema": {
            "name": format.get("title", "course_response"), "schema": format,
        }}
    return None


def create_chat_model(model_id=None, *, local_model="gemma4:e2b", **options):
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
        timeout=60,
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
