import logging
import json
from .base import MessagingProvider
from typing import Optional, Callable

logger = logging.getLogger(__name__)

class KafkaProvider(MessagingProvider):
    def __init__(self, bootstrap_servers: str):
        self.bootstrap_servers = bootstrap_servers
        try:
            from confluent_kafka import Producer
            self.producer = Producer({'bootstrap.servers': bootstrap_servers})
        except ImportError:
            logger.error("confluent-kafka not installed. Messaging functionality will be disabled.")
            self.producer = None

    def publish(self, topic: str, message: dict, **kwargs) -> bool:
        if not self.producer:
            logger.error("Fake: Publishing failed (no producer)")
            return False
        
        try:
            payload = json.dumps(message).encode('utf-8')
            # Handle additional kwargs as Kafka headers if needed
            headers = []
            for k, v in kwargs.items():
                if isinstance(v, str):
                    headers.append((k, v.encode('utf-8')))
            
            def delivery_report(err, msg):
                if err is not None:
                    logger.error(f"Message delivery failed: {err}")
                else:
                    logger.info(f"Message delivered to {msg.topic()} [{msg.partition()}]")

            self.producer.produce(topic, payload, headers=headers, callback=delivery_report)
            self.producer.poll(0)
            return True
        except Exception as e:
            logger.error(f"Kafka publish failed: {e}")
            return False

    def flush(self, timeout=10):
        if self.producer:
            self.producer.flush(timeout)

    def subscribe(self, topic: str, callback: Callable[[dict], None], **kwargs):
        group_id = kwargs.get('group_id', 'default-group')
        stop_event = kwargs.get('stop_event')
        
        try:
            from confluent_kafka import Consumer, KafkaError
            conf = {
                'bootstrap.servers': self.bootstrap_servers,
                'group.id': group_id,
                'auto.offset.reset': 'earliest'
            }
            consumer = Consumer(conf)
            consumer.subscribe([topic])

            while True:
                if stop_event and stop_event.is_set():
                    break
                msg = consumer.poll(1.0)
                if msg is None:
                    continue
                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    else:
                        logger.error(f"Consumer error: {msg.error()}")
                        break
                
                payload = json.loads(msg.value().decode('utf-8'))
                callback(payload)
            consumer.close()
        except Exception as e:
            logger.error(f"Kafka subscribe failed: {e}")
