from abc import ABC, abstractmethod
from typing import Optional, List, Any, Callable

class SQLProvider(ABC):
    @abstractmethod
    def execute_query(self, query: str, params: Optional[dict] = None) -> List[dict]:
        pass

    @abstractmethod
    def insert_alert(self, alert_data: dict) -> str:
        pass

    @abstractmethod
    def get_card_status(self, card_id: str) -> str:
        pass

class MessagingProvider(ABC):
    @abstractmethod
    def publish(self, topic: str, message: dict, **kwargs) -> bool:
        pass

    @abstractmethod
    def subscribe(self, topic: str, callback: Callable[[dict], None], **kwargs):
        pass
