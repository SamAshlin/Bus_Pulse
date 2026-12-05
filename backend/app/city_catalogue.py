"""Cached loader and lookup helpers for the supported-city catalogue.

This module intentionally contains no city data. The catalogue lives in
``app/data/cities.json`` and is loaded once per process. Add, remove or
edit cities only in that JSON file.
"""

import json
import re
from functools import lru_cache
from pathlib import Path


CATALOGUE_PATH = Path(__file__).resolve().parent / "data" / "cities.json"


def normalize_city_name(value: str) -> str:
    """Lowercase, trim and collapse whitespace for matching."""

    if not value:
        return ""

    return re.sub(r"\s+", " ", str(value).strip().lower())


def _parse_catalogue(raw):
    """Validate the JSON payload and return normalized city entries."""

    if not isinstance(raw, list):
        raise ValueError(
            f"{CATALOGUE_PATH} must contain a JSON array of cities"
        )

    cities = []
    seen_names = set()

    for entry in raw:

        if not isinstance(entry, dict):
            raise ValueError(
                f"{CATALOGUE_PATH} contains a non-object city entry"
            )

        name = str(entry.get("name", "")).strip()

        if not name:
            raise ValueError(
                f"{CATALOGUE_PATH} contains a city without a name"
            )

        key = normalize_city_name(name)

        if key in seen_names:
            raise ValueError(
                f"{CATALOGUE_PATH} contains duplicate city '{name}'"
            )

        seen_names.add(key)

        aliases = entry.get("aliases") or []

        if not isinstance(aliases, list):
            raise ValueError(
                f"{CATALOGUE_PATH} aliases for '{name}' must be an array"
            )

        clean_aliases = []

        for alias in aliases:

            clean_alias = str(alias).strip()

            if clean_alias:
                clean_aliases.append(clean_alias)

        cities.append(
            {
                "name": name,
                "state": str(entry.get("state", "")).strip(),
                "aliases": clean_aliases,
            }
        )

    return tuple(cities)


@lru_cache(maxsize=1)
def get_supported_cities():
    """Return the catalogue, loaded once per process."""

    with CATALOGUE_PATH.open(encoding="utf-8") as handle:
        raw = json.load(handle)

    return _parse_catalogue(raw)


@lru_cache(maxsize=1)
def _build_city_index():
    """Map every canonical name and alias to its city entry."""

    index = {}

    for city in get_supported_cities():

        terms = [city["name"], *city["aliases"]]

        for term in terms:

            normalized = normalize_city_name(term)
            existing = index.get(normalized)

            if existing and existing["name"] != city["name"]:

                raise ValueError(
                    f"Duplicate city alias '{term}' for "
                    f"{existing['name']} and {city['name']}"
                )

            index[normalized] = city

    return index


def find_city(value: str):
    """Return the catalogue entry for a name or alias, or None."""

    return _build_city_index().get(normalize_city_name(value))


def canonical_city_name(value: str):
    """Return the canonical display name, or None if unsupported."""

    city = find_city(value)

    return city["name"] if city else None


def reload_cities():
    """Clear cached data, mainly for tests and local tooling."""

    get_supported_cities.cache_clear()
    _build_city_index.cache_clear()
