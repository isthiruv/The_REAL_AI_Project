from abc import ABC, abstractmethod
from typing import Optional, List, Any

class DBProvider(ABC):
    @abstractmethod
    def list_incidents(self, status: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[dict]:
        pass

    @abstractmethod
    def get_incident(self, incident_id: str) -> Optional[dict]:
        pass

    @abstractmethod
    def get_events(self, tx_id: str) -> List[dict]:
        pass

    @abstractmethod
    def get_containment_log(self, incident_id: str) -> List[dict]:
        pass

    @abstractmethod
    def approve_containment(self, incident_id: str, approved_by: str, notes: str) -> bool:
        pass

    @abstractmethod
    def resolve_incident(self, incident_id: str, status: str, notes: str) -> bool:
        pass

    @abstractmethod
    def get_summary(self) -> dict:
        pass

    @abstractmethod
    def get_trend(self) -> List[dict]:
        pass

    @abstractmethod
    def get_export_data(self, limit: int = 1000) -> List[dict]:
        pass

class MessagingProvider(ABC):
    @abstractmethod
    def publish_containment(self, payload: dict) -> bool:
        pass
