import json
import logging

from agent import dataops_agent
from runtime import AgentRuntime
import httpx

from tool_registry import ToolExecutionError
from tools import TOOL_REGISTRY


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def main():

    goal = """
    Import the orders dataset into the database.
    Validate the dataset before importing.
    Verify database records after importing.
    After successful verification, calculate the number and total amount of completed orders.
    Provide a final execution summary.
    """

    runtime = AgentRuntime(registry=TOOL_REGISTRY)

    result = runtime.run(
        agent=dataops_agent,
        goal=goal
    )

    print("\nFINAL RESULT\n")

    print(
        json.dumps(
            result,
            indent=2
        )
    )


if __name__ == "__main__":
    main()