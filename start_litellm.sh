#!/bin/bash

# Load environment variables from .env
export $(grep -v '^#' .env | xargs)

# Create logs directory if it doesn't exist
mkdir -p logs

# Generate log filename with timestamp
LOG_FILE="logs/litellm_$(date +%Y%m%d_%H%M%S).log"

# Start LiteLLM proxy in background and redirect logs
litellm --config config.yaml --port $LITE_LLM_PORT --num_workers 8 > "$LOG_FILE" 2>&1 &

# Get the PID of the background process
LITELLM_PID=$!
echo "LiteLLM started with PID: $LITELLM_PID"
echo "Logging to: $LOG_FILE"

# Function to cleanup on exit
cleanup() {
    echo -e "\nShutting down LiteLLM (PID: $LITELLM_PID)..."
    kill $LITELLM_PID 2>/dev/null
    wait $LITELLM_PID 2>/dev/null
    echo "LiteLLM stopped."
    exit 0
}

# Trap SIGINT (Ctrl+C), SIGTERM, and EXIT signals
trap cleanup SIGINT SIGTERM EXIT

# Tail the log file
tail -f "$LOG_FILE"