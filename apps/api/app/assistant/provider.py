"""The connection to the model provider. Only the worker uses it."""

from functools import lru_cache
from typing import TYPE_CHECKING

from app.core.config import get_settings

if TYPE_CHECKING:
    from anthropic import Anthropic


@lru_cache
def client() -> "Anthropic":
    # Imported here, so the web process never loads it.
    from anthropic import Anthropic

    key = get_settings().anthropic_api_key
    if key is None:
        raise RuntimeError("ANTHROPIC_API_KEY is not set.")
    # It does not try again by itself. The conversation first has to ask whether
    # the answer is still wanted.
    return Anthropic(api_key=key.get_secret_value(), max_retries=0)
