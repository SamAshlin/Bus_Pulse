from app.city_catalogue import (
    find_city,
    get_supported_cities,
    normalize_city_name,
)


def _build_alias_map():
    """Keep the historical normalized-name -> candidates mapping."""

    aliases = {}

    for city in get_supported_cities():

        names = [city["name"], *city.get("aliases", [])]

        for term in names:
            aliases[normalize_city_name(term)] = names

    return aliases


class CityResolver:

    # Common alternate names used by Indian travel platforms.
    #
    # This is not used to replace the user's displayed city.
    # It only gives provider scrapers additional search candidates.

    CITY_ALIASES = _build_alias_map()

    @staticmethod
    def normalize(value: str) -> str:

        return normalize_city_name(value)

    @classmethod
    def candidates(cls, city: str):

        candidates = []

        stripped = str(city).strip() if city else ""

        # Always try exactly what the user typed first.
        if stripped:
            candidates.append(stripped)

        # Then provider-friendly aliases.
        for alias in cls.CITY_ALIASES.get(
            cls.normalize(city),
            [],
        ):

            if alias.casefold() not in {
                item.casefold() for item in candidates
            }:
                candidates.append(alias)

        return candidates

    @classmethod
    def canonical_name(cls, city: str):
        """Return the canonical city name, or None if unsupported."""

        entry = find_city(city)

        return entry["name"] if entry else None
