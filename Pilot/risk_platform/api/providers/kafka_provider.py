import logging
import json
from .base import MessagingProvider

logger = logging.getLogger(__name__)

class KafkaMessagingProvider(MessagingProvider):
    def __init__(self, bootstrap_servers: str, topic: str):
        self.bootstrap_servers = bootstrap_servers
        self.topic = topic
        try:
            from confluent_kafka import Producer
            self.producer = Producer({'bootstrap.servers': bootstrap_servers})
        except ImportError:
            logger.error("confluent-kafka not installed. Messaging functionality will be disabled.")
            self.producer = None

    def publish_containment(self, payload: dict) -> bool:
        if not self.producer:
            logger.error("Fake: Publishing failed (no producer)")
            return False
        
        try:
            data = json.dumps(payload).encode('utf-8')
            self.producer.produce(self.topic, data)
            self.producer.poll(0)
            return True
        except Exception as e:
            logger.error(f"Kafka publish_containment failed: {e}")
            return False

    def flush(self, timeout=10):
        if self.producer:
            self.producer.flush(timeout)
