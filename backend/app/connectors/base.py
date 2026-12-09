from abc import ABC, abstractmethod
from typing import Any

class Connector(ABC):
    name: str
    capabilities: set[str]

    @abstractmethod
    async def execute(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        ...
