from abc import ABC, abstractmethod


class BaseBusScraper(ABC):

    provider_name = "unknown"

    @abstractmethod
    async def search(
        self,
        from_city: str,
        to_city: str,
        travel_date: str
    ):
        """
        Search buses from a provider.

        Returns:
            list[dict]
        """
        pass