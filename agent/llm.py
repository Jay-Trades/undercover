"""The model both agents use, and the middleware that retries it through outages."""

import os
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain.agents.middleware import ModelRetryMiddleware, ToolRetryMiddleware
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT = 60
RETRIES = 2
RETRY_DELAY = 2.0


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
        max_retries=0,
    )


def retries() -> list[Any]:
    """Retry the model and the backend through short outages, then give up."""
    return [
        ModelRetryMiddleware(
            max_retries=RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
        ToolRetryMiddleware(
            max_retries=RETRIES,
            initial_delay=RETRY_DELAY,
            retry_on=(httpx.TransportError,),
            on_failure="error",
        ),
    ]
