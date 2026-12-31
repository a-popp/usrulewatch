"""Secret resolution: environment, OS keyring, or .env file.

Resolution order for a secret NAME:
  1. Environment variable NAME (server/CI deployments, explicit override)
  2. OS keyring (Windows Credential Manager, macOS Keychain, Secret Service)
     under service ``usrulewatch`` — the recommended local storage, encrypted
     at rest, never written to disk by this project
  3. ``.env`` file in the current directory (documented contributor fallback)

The project never writes secret values to disk. ``store_secret`` writes only
to the OS keyring.
"""

from __future__ import annotations

import os
from contextlib import suppress
from pathlib import Path

SERVICE = "usrulewatch"

# Secret names the application knows about, mapped to their env-var spelling.
KNOWN_SECRETS = {
    "do-model-access-key": "DO_MODEL_ACCESS_KEY",
}


class SecretNotFound(LookupError):
    pass


def _read_dotenv(path: Path, env_name: str) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() == env_name:
            return value.strip().strip('"').strip("'") or None
    return None


def get_secret(name: str, env: dict | None = None) -> str:
    """Resolve a secret by its short name (e.g. ``do-model-access-key``)."""
    env_name = KNOWN_SECRETS.get(name, name)
    env = os.environ if env is None else env

    value = env.get(env_name)
    if value:
        return value

    # Keyring backends raise diverse errors; a backend failure must never
    # break the .env fallback.
    with suppress(Exception):
        import keyring

        value = keyring.get_password(SERVICE, name)
        if value:
            return value

    value = _read_dotenv(Path(".env"), env_name)
    if value:
        return value

    raise SecretNotFound(
        f"secret {name!r} not found: set env var {env_name}, store it with "
        f"'usrulewatch secrets set {name}', or put {env_name}=... in .env"
    )


def store_secret(name: str, value: str) -> None:
    """Store a secret in the OS keyring. Never touches the filesystem."""
    import keyring

    keyring.set_password(SERVICE, name, value)


def delete_secret(name: str) -> bool:
    """Remove a secret from the OS keyring. Returns True if it existed."""
    import keyring

    try:
        keyring.delete_password(SERVICE, name)
        return True
    except Exception:  # noqa: BLE001 - deleting is best-effort cleanup
        return False


def secret_source(name: str, env: dict | None = None) -> str | None:
    """Report where a secret resolves from, without revealing its value."""
    env_name = KNOWN_SECRETS.get(name, name)
    env = os.environ if env is None else env
    if env.get(env_name):
        return "environment"
    # Backend failure just means "not from keyring".
    with suppress(Exception):
        import keyring

        if keyring.get_password(SERVICE, name):
            return "keyring"
    if _read_dotenv(Path(".env"), env_name):
        return ".env"
    return None
