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

The model field suggests the provider's known models from a built-in catalog (context window,
maximum output, tool, vision and reasoning support, list prices, retirement date), and still
accepts any name, for fine-tuned and self-hosted models. When a model's context window is
smaller than 64K tokens, older messages are summarized earlier to fit it.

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
support reasoning parameters are detected and called without them.

## Costs

Every model call is recorded with its tokens. **Usage** turns them into costs with a price list
you can edit (for negotiated prices or new models). A new price is pre-filled with the catalog's
list price; prices you saved are never overwritten. See [observability](observability.md).
