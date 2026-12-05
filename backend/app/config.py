"""Runtime configuration shared by the backend."""

import os


def _env_flag(name: str, default: bool) -> bool:
    """Read a boolean environment variable."""

    raw_value = os.getenv(name)

    if raw_value is None:
        return default

    return raw_value.strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


# Browsers run headless by default so the backend works inside a
# container without a display server. Set PLAYWRIGHT_HEADLESS=false
# to watch a search in a local browser window.
PLAYWRIGHT_HEADLESS = _env_flag(
    "PLAYWRIGHT_HEADLESS",
    default=True,
)


DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated environment variable."""

    raw_value = os.getenv(name)

    if raw_value is None:
        return default

    return tuple(
        item.strip()
        for item in raw_value.split(",")
        if item.strip()
    )


# Comma-separated frontend origins allowed to call the API.
CORS_ORIGINS = _env_list(
    "CORS_ORIGINS",
    DEFAULT_CORS_ORIGINS,
)
