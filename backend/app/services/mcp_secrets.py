"""Encryption and masking of MCP server secrets (stdio environment variables and HTTP headers).

MCP servers usually carry credentials (``GITHUB_TOKEN``, ``Authorization`` headers...). They
are stored encrypted with the application's Fernet key, decrypted only when a server is
started or called, and never returned in clear by the API: responses show a masked value, and
a masked value sent back by the UI means "keep the current secret".
"""

from cryptography.fernet import InvalidToken

from app.core.security import get_fernet_cipher

ENCRYPTED_PREFIX = "enc:v1:"
_FULL_MASK = "••••••••"
_MIN_PARTIAL_MASK_LENGTH = 16


def encrypt_secret_map(plain: dict[str, str]) -> dict[str, str]:
    """Encrypts every value of a secrets map; values already encrypted are kept as is.

    Args:
        plain (dict[str, str]): Names and plaintext values.

    Returns:
        dict[str, str]: Same names with ``enc:v1:``-prefixed Fernet tokens.
    """
    cipher = get_fernet_cipher()
    encrypted: dict[str, str] = {}
    for key, value in plain.items():
        text = str(value)
        if text.startswith(ENCRYPTED_PREFIX):
            encrypted[key] = text
        else:
            encrypted[key] = ENCRYPTED_PREFIX + cipher.encrypt(text.encode("utf-8")).decode("utf-8")
    return encrypted


def decrypt_secret_map(stored: dict[str, str] | None) -> dict[str, str]:
    """Decrypts a stored secrets map for use by the MCP client.

    Values saved before encryption existed are returned unchanged; values that cannot be
    decrypted (rotated key, corrupted data) become empty rather than leaking ciphertext.

    Args:
        stored (dict[str, str] | None): Stored map.

    Returns:
        dict[str, str]: Names and plaintext values.
    """
    cipher = get_fernet_cipher()
    plain: dict[str, str] = {}
    for key, value in (stored or {}).items():
        text = str(value)
        if not text.startswith(ENCRYPTED_PREFIX):
            plain[key] = text
            continue
        try:
            token = text[len(ENCRYPTED_PREFIX) :].encode("utf-8")
            plain[key] = cipher.decrypt(token).decode("utf-8")
        except (InvalidToken, ValueError):
            plain[key] = ""
    return plain


def mask_secret(value: str) -> str:
    """Hides a secret value, keeping only enough to recognize it.

    Args:
        value (str): Plaintext value.

    Returns:
        str: ``ghp_…a1b2`` for long values, a fixed mask otherwise (short values would be
        almost fully revealed by a partial mask).
    """
    if len(value) < _MIN_PARTIAL_MASK_LENGTH:
        return _FULL_MASK
    return f"{value[:4]}…{value[-4:]}"


def mask_secret_map(stored: dict[str, str] | None) -> dict[str, str]:
    """Masks every value of a stored secrets map for API responses.

    Args:
        stored (dict[str, str] | None): Stored (encrypted or legacy) map.

    Returns:
        dict[str, str]: Same names with masked values.
    """
    return {key: mask_secret(value) for key, value in decrypt_secret_map(stored).items()}


def merge_secret_map(incoming: dict[str, str], stored: dict[str, str] | None) -> dict[str, str]:
    """Resolves values sent by the UI against the stored secrets.

    The UI only ever sees masked values; when it sends one back unchanged, the stored secret
    is kept. Any other value replaces it, and names absent from ``incoming`` are removed.

    Args:
        incoming (dict[str, str]): Names and values from the request.
        stored (dict[str, str] | None): Current stored map.

    Returns:
        dict[str, str]: Names and plaintext values to save or use.
    """
    current = decrypt_secret_map(stored)
    merged: dict[str, str] = {}
    for key, value in incoming.items():
        text = str(value)
        previous = current.get(key)
        merged[key] = previous if previous is not None and text == mask_secret(previous) else text
    return merged
