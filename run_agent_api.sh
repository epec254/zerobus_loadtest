#!/bin/bash

# Load environment variables from .env file if it exists
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

# Check if FAST_API_PORT is set
if [ -z "$FAST_API_PORT" ]; then
    echo "Error: FAST_API_PORT environment variable is not set"
    exit 1
fi

# Check if LITE_LLM_PORT is set
if [ -z "$LITE_LLM_PORT" ]; then
    echo "Error: LITE_LLM_PORT environment variable is not set"
    exit 1
fi

##############
# Kill any existing processes on the ports
##############
kill -9 $(lsof -t -i:$FAST_API_PORT) 2>/dev/null || true
kill -9 $(lsof -t -i:$LITE_LLM_PORT) 2>/dev/null || true

##############
# Create logs directory if it doesn't exist
##############
mkdir -p logs
LOG_FOLDER="logs/$(date +%Y%m%d_%H%M%S)"
mkdir -p "$LOG_FOLDER"

##############
# Start LiteLLM
##############
LITELLM_LOG_FILE="$LOG_FOLDER/litellm.log"

# Start LiteLLM proxy in background and redirect logs
litellm --config config.yaml --port $LITE_LLM_PORT --num_workers 8 > "$LITELLM_LOG_FILE" 2>&1 &

# Get the PID of the background process
LITELLM_PID=$!
echo "LiteLLM started with PID: $LITELLM_PID"
echo "Logging to: $LITELLM_LOG_FILE"

##############
# Start Agent
##############

# Used by tracing code in agent
export SPAN_LOGS_FILE="$LOG_FOLDER/spans.log"
FASTAPI_LOG_FILE="$LOG_FOLDER/fastapi.log"

touch "$SPAN_LOGS_FILE"

# Start uvicorn with 8 workers for better concurrency
# Note: --reload doesn't work with multiple workers, so we remove it for production
uvicorn load_test_agent.main:app --host 0.0.0.0 --port $FAST_API_PORT --workers 8 --reload --reload-dir load_test_agent --reload-include .env > "$FASTAPI_LOG_FILE" 2>&1 &
FAST_API_PID=$!
echo "FastAPI started with PID: $FAST_API_PID"


# Function to cleanup on exit
cleanup() {
    echo -e "\nShutting down LiteLLM (PID: $LITELLM_PID)..."
    # Kill the entire process group to ensure all workers are terminated
    kill -TERM -$LITELLM_PID 2>/dev/null || kill $LITELLM_PID 2>/dev/null
    wait $LITELLM_PID 2>/dev/null
    echo "LiteLLM stopped."

    echo -e "\nShutting down FastAPI (PID: $FAST_API_PID)..."
    # Kill the entire process group to ensure all workers are terminated
    kill -TERM -$FAST_API_PID 2>/dev/null || kill $FAST_API_PID 2>/dev/null
    wait $FAST_API_PID 2>/dev/null
    echo "FastAPI stopped."
    exit 0
}
# Trap SIGINT and SIGTERM to cleanup
trap cleanup SIGINT SIGTERM

tail -f "$FASTAPI_LOG_FILE" "$SPAN_LOGS_FILE"