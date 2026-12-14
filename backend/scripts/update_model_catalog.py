"""Refreshes the bundled model catalog from LiteLLM's public model list.

The platform never installs the LiteLLM package: it only copies this MIT-licensed data file,
reduced to the fields the platform uses, so self-hosted installs work offline and no third-party
code runs. Run it before a release, review the diff, then commit the result:

    uv run python backend/scripts/update_model_catalog.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO = "BerriAI/litellm"
FILE = "model_prices_and_context_window.json"
OUTPUT = Path(__file__).resolve().parents[1] / "app" / "data" / "model_catalog.json"

# [Scope] Only the providers the platform can configure, and only the modes it can use
PROVIDERS = {"openai", "anthropic", "gemini", "mistral", "groq", "openrouter", "ollama"}
MODES = {"chat", "embedding"}
NUMBERS = {
    "max_input_tokens": "context_window",
    "max_output_tokens": "max_output_tokens",
    "input_cost_per_token": "input",
    "output_cost_per_token": "output",
    "cache_read_input_token_cost": "cache_read",
    "cache_creation_input_token_cost": "cache_write",
}
FLAGS = {
    "supports_function_calling": "tools",
    "supports_vision": "vision",
    "supports_reasoning": "reasoning",
}


def _fetch(url: str) -> Any:
    """Downloads and decodes a JSON document.

    Args:
        url (str): Address to download.

    Returns:
        Any: The decoded JSON.
    """
    request = urllib.request.Request(url, headers={"User-Agent": "model-catalog-updater"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return json.loads(response.read())


def reduce_entry(name: str, raw: dict[str, Any]) -> dict[str, Any] | None:
    """Keeps the fields the platform uses from one LiteLLM entry.

    Args:
        name (str): LiteLLM model key, possibly prefixed with the provider.
        raw (dict[str, Any]): The LiteLLM entry.

    Returns:
        dict[str, Any] | None: The reduced entry, or None when it is out of scope.
    """
    provider = raw.get("litellm_provider")
    if provider not in PROVIDERS or raw.get("mode") not in MODES:
        return None
    entry: dict[str, Any] = {
        "provider": provider,
        "model": name.removeprefix(f"{provider}/"),
        "mode": raw["mode"],
    }
    for source, target in NUMBERS.items():
        value = raw.get(source)
        if isinstance(value, int | float) and not isinstance(value, bool):
            # [Units] Prices are stored per million tokens, the unit the pricing screen uses
            entry[target] = round(value * 1_000_000, 6) if "cost" in source else int(value)
    entry["capabilities"] = sorted(t for s, t in FLAGS.items() if raw.get(s) is True)
    if isinstance(raw.get("deprecation_date"), str):
        entry["deprecation_date"] = raw["deprecation_date"]
    return entry


def main() -> int:
    """Downloads the list, reduces it and writes the bundled catalog.

    Returns:
        int: Process exit code.
    """
    commit = _fetch(f"https://api.github.com/repos/{REPO}/commits?path={FILE}&per_page=1")[0]
    sha = commit["sha"]
    raw = _fetch(f"https://raw.githubusercontent.com/{REPO}/{sha}/{FILE}")
    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for name, value in sorted(raw.items()):
        entry = reduce_entry(name, value) if isinstance(value, dict) else None
        if entry is None:
            continue
        key = (entry["provider"], entry["model"].lower(), entry["mode"])
        # [Duplicates] LiteLLM lists some models with and without the provider prefix; keep
        # the most detailed entry so each name is suggested once
        if key not in unique or len(entry) + len(entry["capabilities"]) > len(unique[key]) + len(
            unique[key]["capabilities"]
        ):
            unique[key] = entry
    models = sorted(unique.values(), key=lambda m: (m["provider"], m["model"]))
    catalog = {
        "source": f"https://github.com/{REPO}/blob/{sha}/{FILE}",
        "license": "MIT, Copyright (c) 2023 Berri AI",
        "updated_at": datetime.now(UTC).date().isoformat(),
        "models": models,
    }
    # [Reviewable Diffs] One model per line, so a refresh shows which models changed
    header = json.dumps({k: v for k, v in catalog.items() if k != "models"}, indent=1)[:-2]
    lines = ",\n".join("  " + json.dumps(m, ensure_ascii=False) for m in models)
    OUTPUT.write_text(f'{header},\n "models": [\n{lines}\n ]\n}}\n')
    print(f"{len(models)} models written to {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
