# Models and providers

The platform does not include model usage: each workspace brings its own provider keys and pays
its provider directly.

## Supported providers

| Provider | Notes |
|---|---|
| **OpenAI** | GPT models, including reasoning models. |
| **Anthropic** | Claude models, with prompt caching applied automatically on tool loops. |
| **Google Gemini** | Free tier available. Also provides embeddings for knowledge bases. |
| **Mistral** | Also provides embeddings. |
| **Groq** | Fast open models; free tier available. |
| **OpenRouter** | One key for many vendors, including free models. |
| **Ollama** | Local models on your own machine or server. |
| **OpenAI-compatible endpoints** | vLLM, LM Studio and similar servers, with a custom base URL. |

## Adding a key

Open **Models**, pick the provider, paste the key (and a base URL for local or compatible servers).
Keys are encrypted with the instance secret key and never displayed again in full.

Good practice:

- Create a **dedicated key** for the platform, with a **spending limit** at the provider.
- One key per workspace keeps costs separate and lets you revoke one team without the others.

Instance-wide fallback keys can also be set in the environment (`OPENAI_API_KEY`, ...; see
[configuration](configuration.md#models-and-tools)), but keys added in the app are preferred.

## Local models

With [Ollama](https://ollama.com), models run on your hardware and nothing leaves your network:

1. Install Ollama on the server (or another machine reachable from it) and pull models, for example
   a chat model and `bge-m3` for embeddings.
2. Set `OLLAMA_BASE_URL` (on a self-hosted install: `http://host.docker.internal:11434` for Ollama
   on the same server).
3. In **Models**, add the Ollama provider and select its models in your agents.

Tool calling quality varies between local models: prefer models trained for tool use, and test
your agent in the Playground.

## Reasoning models

For models that think before answering, enable **reasoning** on the agent and choose the effort.
The platform reads each vendor's reasoning format (OpenAI, Anthropic, Gemini, and `<think>` tags
used by DeepSeek, Qwen and others) and shows it apart from the answer. Older models that do not
support reasoning parameters are detected and called without them: the platform reads a public
catalog of several thousand models (LiteLLM's model map, bundled, no network call) to know which
ones accept reasoning, tools and PDF input.

## Costs

Every model call is recorded with its tokens. **Usage** turns them into costs. Public list prices
from the model catalog apply from the first call; set your own prices for negotiated rates or
models the catalog does not know. See [observability](observability.md).

## Model gateway

`MODEL_GATEWAY` chooses how cloud models are called:

| Value | How | Why |
|---|---|---|
| `native` (default) | One LangChain integration per provider. | Tested the longest. |
| `litellm` | One [LiteLLM](https://docs.litellm.ai) client (through LangChain's `ChatLiteLLM`) for OpenAI, Anthropic, Gemini, Mistral, Groq and OpenRouter. | Reasoning effort is translated for each vendor; parameters a model does not accept are dropped instead of failing the call; rate limits and outages are retried with the provider's `Retry-After` (`MODEL_NUM_RETRIES`, default 2); Anthropic prompts are cached. |

Local and custom endpoints (Ollama, vLLM, LM Studio) always use the OpenAI-compatible client.
With the gateway, a provider configuration's extra parameters are passed to LiteLLM, for example
`{"fallbacks": ["gpt-4o-mini"]}` to fall back to another model of the same provider.

Run the [evaluations](harness.md#evaluations) with both values before switching an instance.
