"""Optional AWS Kinesis publisher adapter; creates no resources by itself."""

from __future__ import annotations

import hashlib
import json


class KinesisPublisher:
    def __init__(self, stream_name: str, region_name: str) -> None:
        import boto3

        self.stream_name = stream_name
        self.client = boto3.client("kinesis", region_name=region_name)

    def publish(self, event: dict) -> str:
        payload = json.dumps(event, separators=(",", ":"), default=str).encode()
        partition_key = str(event.get("source_account") or event.get("event_id") or "unknown")
        result = self.client.put_record(
            StreamName=self.stream_name,
            Data=payload,
            PartitionKey=hashlib.sha256(partition_key.encode()).hexdigest()[:32],
        )
        return str(result["SequenceNumber"])
