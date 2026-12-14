"""Counts tokens with the tokenizer of the model that answers a conversation.

A conversation runs on one agent, hence one model, so its context can be measured with that
model's own tokenizer instead of a characters-per-token guess. Only providers that expose an
exact count are supported; others return no counter and callers keep their estimate.
"""

from collections.abc import Callable
from typing import Any

from langchain_core.messages import HumanMessage

# [Exact Tokenizers] OpenAI's tiktoken matches only OpenAI models: OpenAI-compatible gateways
# (OpenRouter, Groq, vLLM...) serve models with other tokenizers
_OPENAI_PROVIDERS = {"openai", "azure", "azure_openai"}


def exact_token_counter(chat_model: Any, provider_id: str | None) -> Callable[[str], int] | None:
    """Builds a function returning the exact token count of a text for the given model.

    Gemini and Anthropic count through their (free) count-tokens endpoints, OpenAI locally
    with tiktoken.

    Args:
        chat_model (Any): LangChain chat model of the conversation's agent.
        provider_id (str | None): Provider identifier of the agent.

    Returns:
        Callable[[str], int] | None: The counter, or None when the provider has no exact one.
    """
    class_name = type(chat_model).__name__
    if class_name == "ChatGoogleGenerativeAI":
        return lambda text: int(chat_model.get_num_tokens(text)) if text else 0
    if class_name == "ChatAnthropic":
        # [Framing] The endpoint counts a whole message; its fixed envelope is measured once
        framing = int(chat_model.get_num_tokens_from_messages([HumanMessage(content=".")])) - 1

        def count_anthropic(text: str) -> int:
            """Counts a text as Anthropic bills it, without the message envelope.

            Args:
                text (str): Text to measure.

            Returns:
                int: Token count.
            """
            if not text:
                return 0
            total = int(chat_model.get_num_tokens_from_messages([HumanMessage(content=text)]))
            return max(0, total - framing)

        return count_anthropic
    if class_name in ("ChatOpenAI", "AzureChatOpenAI") and (provider_id or "") in _OPENAI_PROVIDERS:
        return lambda text: int(chat_model.get_num_tokens(text)) if text else 0
    return None
