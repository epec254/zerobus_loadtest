
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.sdk.trace import ReadableSpan
from typing import Sequence
import json
from datetime import datetime

import os 

SPAN_LOGS_FILE = os.getenv("SPAN_LOGS_FILE")

if not SPAN_LOGS_FILE:
    raise ValueError("SPAN_LOGS_FILE environment variable must be set.")

class FileSpanExporter(SpanExporter):
    """Custom span exporter that writes spans to a file."""
    
    def __init__(self, file_path=SPAN_LOGS_FILE):
        self.file_path = file_path
        
    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export spans to a file in JSONL format."""
        try:
            with open(self.file_path, "a") as f:
                for span in spans:
                    span_dict = {
                        "name": span.name,
                        "trace_id": format(span.context.trace_id, "032x"),
                        "span_id": format(span.context.span_id, "016x"),
                        "start_time": span.start_time,
                        "end_time": span.end_time,
                        "status": {"status_code": span.status.status_code.name} if span.status else None,
                        "attributes": dict(span.attributes) if span.attributes else {},
                        "events": [
                            {
                                "name": event.name,
                                "timestamp": event.timestamp,
                                "attributes": dict(event.attributes) if event.attributes else {}
                            }
                            for event in span.events
                        ] if span.events else [],
                        "timestamp": datetime.now().isoformat()
                    }
                    f.write(json.dumps(span_dict) + "\n")
            return SpanExportResult.SUCCESS
        except Exception as e:
            print(f"Failed to export spans to file: {e}")
            return SpanExportResult.FAILURE
    
    def shutdown(self) -> None:
        """Shutdown the exporter."""
        pass