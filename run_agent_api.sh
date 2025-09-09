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

# Kill any existing processes on the port
kill $(lsof -t -i:$FAST_API_PORT) || true

# Start uvicorn with 8 workers for better concurrency
# Note: --reload doesn't work with multiple workers, so we remove it for production
uvicorn load_test_agent.main:app --host 0.0.0.0 --port $FAST_API_PORT --workers 4
