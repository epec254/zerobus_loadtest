# How to

1. `cp .env.template .env`
2. Add keys to `.env`
3. Configure databricks-cli to connect to `https://dbc-7a5ac99c-89f6.cloud.databricks.com` in `DEFAULT` profile
4. `uv sync`
5. `source .venv/bin/activate`
6. `./start_litellm.sh`
7. `./run_agent_api.sh`
8. `uv run python test_chat.py`