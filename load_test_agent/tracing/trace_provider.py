

import os
import mlflow
from typing import Callable, Optional
from functools import wraps

# Tracing backend constants
BACKEND_NONE = "none"
BACKEND_MLFLOW = "mlflow"
BACKEND_LANGFUSE = "langfuse"
BACKEND_OTEL_AND_LANGFUSE = "otel_and_langfuse"

VALID_BACKENDS = [BACKEND_NONE, BACKEND_MLFLOW, BACKEND_LANGFUSE, BACKEND_OTEL_AND_LANGFUSE]

TRACING_BACKEND = os.getenv("TRACING_BACKEND") 

if not TRACING_BACKEND:
    raise ValueError("TRACING_BACKEND environment variable must be set.")

if TRACING_BACKEND not in VALID_BACKENDS:
    raise ValueError(f"Invalid TRACING_BACKEND value: {TRACING_BACKEND}. Must be one of {', '.join(VALID_BACKENDS)}.")

if TRACING_BACKEND == BACKEND_MLFLOW:
    import mlflow

if TRACING_BACKEND in [BACKEND_LANGFUSE, BACKEND_OTEL_AND_LANGFUSE]:
    from langfuse import observe, Langfuse

if TRACING_BACKEND == BACKEND_OTEL_AND_LANGFUSE:
    from opentelemetry import trace
    from databricks.sdk import WorkspaceClient
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from .span_exporter import FileSpanExporter

_otel_tracer = None
_langfuse_client = None

def get_langfuse_client():
    """Get or create the global Langfuse client instance."""
    global _langfuse_client
    if _langfuse_client is None:
        if TRACING_BACKEND == BACKEND_OTEL_AND_LANGFUSE:
            get_otel_tracer_with_langfuse()
        else:
            _langfuse_client = Langfuse()  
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
    if TRACING_BACKEND == BACKEND_NONE:
        print("Tracing is disabled.")
        return
    
    # Initialize tracing based on the selected backend
    if TRACING_BACKEND == BACKEND_MLFLOW:
        mlflow.openai.autolog()
    elif TRACING_BACKEND == BACKEND_LANGFUSE:
        get_langfuse_client()
    elif TRACING_BACKEND == BACKEND_OTEL_AND_LANGFUSE:
        get_otel_tracer_with_langfuse()
    
    print(f"Tracing initialized with backend: {TRACING_BACKEND}")

def log_user_session(user_id, session_id):
    """
    Log user session information to the current trace.
    
    Args:
        user_id: The user/customer ID
        session_id: The session ID for grouping related traces
    """
    if TRACING_BACKEND == BACKEND_MLFLOW:
        mlflow.update_current_trace(
            metadata={
                "mlflow.trace.user": user_id,      # Links this trace to a specific user
                "mlflow.trace.session": session_id, # Groups this trace with others in the same conversation
            }
            )
    elif TRACING_BACKEND in ["langfuse", "otel_and_langfuse"]:
        langfuse = get_langfuse_client()
        langfuse.update_current_trace(
            user_id=user_id,
            session_id=session_id
        )

def trace_func(name: Optional[str] = None, span_type: Optional[str] = None, **kwargs):
    """
    Generic decorator that wraps different tracing decorators based on configuration.
    
    Args:
        name: Optional name for the trace/span
        span_type: Optional span type (e.g., "TOOL", "CHAIN", "LLM")
        **kwargs: Additional kwargs to pass to the underlying tracing decorator
    
    Returns:
        The appropriate decorator based on TRACING_BACKEND
    """
    def decorator(func: Callable) -> Callable:
        # Apply the appropriate tracing decorator based on backend
        if TRACING_BACKEND == BACKEND_MLFLOW:
            # Build kwargs for mlflow.trace
            mlflow_kwargs = {}
            if name:
                mlflow_kwargs["name"] = name
            
            # Map span_type to MLflow's span_type parameter
            if span_type:
                # MLflow built-in types (uppercase) - pass through directly
                mlflow_types = {"CHAT_MODEL", "CHAIN", "AGENT", "TOOL", "EMBEDDING", 
                               "RETRIEVER", "PARSER", "RERANKER", "MEMORY", "UNKNOWN"}
                
                if span_type.upper() in mlflow_types:
                    mlflow_kwargs["span_type"] = span_type.upper()
                # Map Langfuse types to MLflow types
                elif span_type.lower() == "generation":
                    mlflow_kwargs["span_type"] = "CHAT_MODEL"
                elif span_type.lower() == "tool":
                    mlflow_kwargs["span_type"] = "TOOL"
                elif span_type.lower() == "agent":
                    mlflow_kwargs["span_type"] = "AGENT"
                elif span_type.lower() == "chain":
                    mlflow_kwargs["span_type"] = "CHAIN"
                elif span_type.lower() == "embedding":
                    mlflow_kwargs["span_type"] = "EMBEDDING"
                elif span_type.lower() == "retriever":
                    mlflow_kwargs["span_type"] = "RETRIEVER"
                # Mlflow supports any span type, so we can pass through custom types
                else:
                    mlflow_kwargs["span_type"] = span_type

                
            # Add any additional kwargs
            mlflow_kwargs.update(kwargs)
            
            # Use mlflow.trace decorator with all kwargs
            traced_func = mlflow.trace(**mlflow_kwargs)(func) if mlflow_kwargs else mlflow.trace(func)
            return traced_func
        elif TRACING_BACKEND in ["langfuse", "otel_and_langfuse"]:
            # Langfuse tracing using @observe decorator
            observe_kwargs = {}
            if name:
                observe_kwargs["name"] = name
            
            # Map span_type to Langfuse's as_type parameter
            if span_type:
                # Langfuse built-in types (lowercase) - pass through directly
                langfuse_types = {"event", "span", "generation", "agent", "tool", 
                                  "chain", "retriever", "evaluator", "embedding", "guardrail"}
                
                if span_type.lower() in langfuse_types:
                    observe_kwargs["as_type"] = span_type.lower()
                # Map our custom types to Langfuse types
                elif span_type == "TOOL":
                    observe_kwargs["as_type"] = "tool"
                elif span_type == "AGENT":
                    observe_kwargs["as_type"] = "agent"
                elif span_type == "CHAIN":
                    observe_kwargs["as_type"] = "chain"
                elif span_type in ["CHAT_MODEL"]:
                    observe_kwargs["as_type"] = "generation"
                elif span_type == "EMBEDDING":
                    observe_kwargs["as_type"] = "embedding"
                elif span_type == "RETRIEVER":
                    observe_kwargs["as_type"] = "retriever"
                elif span_type in ["PARSER", "MEMORY", "RERANKER", "UNKNOWN"]: # no mapping
                    observe_kwargs["as_type"] = "span"  
        
                # If span_type doesn't match any known type, don't set as_type at all
            
            # Add any additional kwargs
            observe_kwargs.update(kwargs)

            return observe(**observe_kwargs)(func)
        elif TRACING_BACKEND == BACKEND_NONE:
            # No tracing - pass through
            return func
        else:
            # Default behavior - pass through with proper metadata preservation
            @wraps(func)
            def wrapper(*args, **kwargs):
                return func(*args, **kwargs)
            return wrapper
    
    # Handle both @generic_trace and @generic_trace() usage
    if callable(name):
        # Called as @generic_trace without parentheses
        func = name
        name = None
        return decorator(func)
    else:
        # Called as @generic_trace() or @generic_trace(name="something", span_type="TOOL")
        return decorator
    

def update_trace_previews(input: str, output: str):
    """
    Update the current trace/span with input and output previews.
    
    Args:
        input: The input text/content
        output: The output text/content
    """
    if TRACING_BACKEND == BACKEND_MLFLOW:
        mlflow.update_current_trace(
            response_preview=output,
            request_preview=input,   
        )
    elif TRACING_BACKEND in ["langfuse", "otel_and_langfuse"]:
        langfuse_client = get_langfuse_client()
        langfuse_client.update_current_trace(
            input=input,
            output=output
        )