import os
from .trace_provider import (
    TRACING_BACKEND,
    BACKEND_LANGFUSE,
    BACKEND_OTEL_AND_LANGFUSE
)


def get_openai_client():
    """
    Returns an AsyncOpenAI client based on the tracing backend configuration.
    
    If TRACING_BACKEND is BACKEND_LANGFUSE or BACKEND_OTEL_AND_LANGFUSE,
    uses langfuse.openai.AsyncOpenAI which supports OTEL + MLflow.
    Otherwise uses the standard openai.AsyncOpenAI.
    """
    LITELLM_MASTER_KEY = os.getenv("LITELLM_MASTER_KEY")
    LITE_LLM_PORT = os.getenv("LITE_LLM_PORT")
    MODEL_NAME = os.getenv("MODEL_NAME")
    
    if not LITE_LLM_PORT or not LITELLM_MASTER_KEY or not MODEL_NAME:
        raise ValueError("LITE_LLM_PORT, LITELLM_MASTER_KEY, MODEL_NAME environment variables must be set.")
    
    base_url = f"http://localhost:{LITE_LLM_PORT}"
    
    if TRACING_BACKEND in [BACKEND_LANGFUSE, BACKEND_OTEL_AND_LANGFUSE]:
        from langfuse.openai import AsyncOpenAI
    else:
        from openai import AsyncOpenAI
    
    return AsyncOpenAI(api_key=LITELLM_MASTER_KEY, base_url=base_url)