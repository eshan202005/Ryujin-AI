from langchain_core.tools import tool
from backend.agents.search import search_tool


# Host execution could read backend credentials and bypass ownership checks.
# Reconnect execution only through a per-run sandbox with no backend secrets
# or shared filesystem. Code generation and web search remain available.
EXECUTION_UNAVAILABLE = (
    "Server execution is unavailable until an isolated execution sandbox is configured. "
    "No code or command was run. Provide code and instructions for the user to run locally."
)


@tool
def python_execution(code: str) -> str:
    """Request Python verification; execution currently requires an isolated sandbox."""
    return EXECUTION_UNAVAILABLE


@tool
def run_tests(test_command: str) -> str:
    """Request test execution; server shell execution is currently unavailable."""
    return EXECUTION_UNAVAILABLE
