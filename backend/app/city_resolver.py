import re


class CityResolver:

    # Common alternate names used by Indian travel platforms.
    #
    # This is not used to replace the user's displayed city.
    # It only gives provider scrapers additional search candidates.
    CITY_ALIASES = {
        "tuticorin": [
            "Tuticorin",
            "Thoothukudi",
        ],

        "thoothukudi": [
            "Thoothukudi",
            "Tuticorin",
        ],

        "bombay": [
            "Bombay",
            "Mumbai",
        ],

        "mumbai": [
            "Mumbai",
            "Bombay",
        ],

        "calcutta": [
            "Calcutta",
            "Kolkata",
        ],

        "kolkata": [
            "Kolkata",
            "Calcutta",
        ],

        "madras": [
            "Madras",
            "Chennai",
        ],

        "chennai": [
            "Chennai",
            "Madras",
        ],

        "bengaluru": [
            "Bengaluru",
            "Bangalore",
        ],

        "bangalore": [
            "Bangalore",
            "Bengaluru",
        ],
    }

    @staticmethod
    def normalize(value: str) -> str:

        if not value:
            return ""

        value = str(value).strip().lower()

        value = re.sub(
            r"\s+",
            " ",
            value,
        )

        return value

    @classmethod
    def candidates(cls, city: str):

        normalized = cls.normalize(city)

        candidates = []

        # Always try exactly what the user typed first.
        candidates.append(city.strip())

        # Then provider-friendly aliases.
        for alias in cls.CITY_ALIASES.get(
            normalized,
            [],
        ):

            if alias not in candidates:
                candidates.append(alias)

        return candidates