from opentelemetry import trace
from databricks.sdk import WorkspaceClient
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace import ReadableSpan
from typing import Sequence
import json
from datetime import datetime

from langfuse import Langfuse

_otel_tracer = None
_langfuse_client = None

class FileSpanExporter(SpanExporter):
    """Custom span exporter that writes spans to a file."""
    
    def __init__(self, file_path="spans.jsonl"):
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

def get_langfuse_client():
    """Get or create the global Langfuse client instance."""
    global _langfuse_client
    if _langfuse_client is None:
        get_otel_tracer_with_langfuse()
        return _langfuse_client
    return _langfuse_client

def get_otel_tracer_with_langfuse():
    """Get or create the global OTEL tracer instance with Langfuse client."""
    global _otel_tracer
    global _langfuse_client
    if _otel_tracer is None:
        # Set up Databricks Workspace Client with OAuth authentication
        databricks_workspace_client = WorkspaceClient()

        # Set up OpenTelemetry Tracer
        provider = TracerProvider()
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            headers={
                "content-type": "application/x-protobuf",
                # Retrieve the Databricks OAuth token from the Databricks Workspace Client
                # and set it as a header
                **databricks_workspace_client.config.authenticate()
            }
        )))
        # Also add FileSpanExporter to write spans to a file
        provider.add_span_processor(BatchSpanProcessor(FileSpanExporter("traces.jsonl")))
        trace.set_tracer_provider(provider)
        _langfuse_client = Langfuse(tracer_provider=provider) # connect langfuse in to send its spans to DBX too
        _otel_tracer = trace.get_tracer(__name__)
    return _otel_tracer

def start_tracing():
    get_otel_tracer_with_langfuse()
    print("OTEL & LangFuse initialized")

def log_user_session(user_id, session_id):
    """
    Log user session information to the current trace.
    
    Args:
        user_id: The user/customer ID
        session_id: The session ID for grouping related traces
    """
    # Update current trace with user and session information
    langfuse = get_langfuse_client()
    langfuse.update_current_trace(
        user_id=user_id,
        session_id=session_id
    )
    