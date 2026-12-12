import json
import logging

from openai import OpenAI

from agent import Agent

from config import (
    OPENAI_MODEL,
    MAX_ITERATIONS
)

from tool_registry import ToolRegistry

from tool_executor import ToolExecutor

logger = logging.getLogger(__name__)


class AgentRuntime:

    # In this Agent Harness all 3 are ready, model, and Tool Executor 
    def __init__(self, registry: ToolRegistry):

        self.client = OpenAI(
            timeout=60.0,
            max_retries=2
        )

        self.model = OPENAI_MODEL

        self.max_iterations = MAX_ITERATIONS

        self.tool_executor = ToolExecutor(
            registry
        )


    def call_model(
        self,
        agent: Agent,
        history: list
    ):

        response = self.client.responses.create(

            model=self.model,

            instructions=agent.instructions,

            input=history,

            tools=agent.tools,

            tool_choice="auto",

            parallel_tool_calls=False,

            max_output_tokens=2000,

            store=False,

            include=["reasoning.encrypted_content"]
        )

        return response

    def execute_tool(self, agent: Agent, tool_call):

        allowed_tools = {
            tool["name"]
            for tool in agent.tools
        }

        return self.tool_executor.execute(

            name=tool_call.name,

            raw_arguments=tool_call.arguments,

            allowed_tools=allowed_tools

        )
    
    def run(self, agent: Agent, goal: str):

        # 1. Initialize agent state

        history = [
            {
                "role": "user",
                "content": goal
            }
        ]

        #This is to track whether the imported databse recordes have been successfully verified.
        verified = False

        # 2. Start the agent loop

        for iteration in range( 1, self.max_iterations + 1):
            logger.info(
                "Agent iteration: %s", iteration
            )

            # 3. Assemble context and call LLM

            response = self.call_model( agent=agent, history=history)

            # 4. Check model execution status

            #response.status == "completed" does not mean the agent has accomplished its goal. It only means that the current model response has finished generating
            """
                    {
                        "id": "resp_123",
                        "object": "response",
                        "status": "completed",
                        "error": null,
                        "output": 
                        [
                            {
                                "type": "function_call",
                                "name": "inspect_orders",
                                "arguments": "{\"dataset\":\"orders\"}",
                                "call_id": "call_123"
                            }
                        ]
                    }
            """ 
            if response.status != "completed":

                return {
                    "status": "model_incomplete",
                    "message": "Model response did not complete"
                }

            # 5. Preserve model output in state

            history.extend(response.output)

            # 6. Identify tool requests

            tool_calls = [
                item
                for item in response.output
                if item.type == "function_call"
            ]

            # 7. Terminal condition

            if not tool_calls:

                return {
                    "status": (
                        "completed"
                        if verified
                        else "unverified"
                    ),
                    "iterations": iteration,
                    "answer": response.output_text
                }

            # 8. Execute requested actions

            for tool_call in tool_calls:

                logger.info(
                    "Executing tool: %s",
                    tool_call.name
                )

                if tool_call.name == "import_orders":
                    verified = False

                observation = self.execute_tool(
                    agent,
                    tool_call
                )

                if tool_call.name == "verify_import":

                    verified = (
                        observation.get("verified")
                        is True
                    )

                # logger.info(
                #     "Observation: %s",
                #     observation
                # )
                logger.info(
                    "Tool %s completed: ok=%s",
                    tool_call.name,
                    observation.get("ok")
                    )

                # 9. Add observation to context

                history.append({
                    "type": "function_call_output",
                    "call_id": tool_call.call_id,
                    "output": json.dumps(observation)
                })

            # 10. Loop back to the model

        return {
            "status": "iteration_limit_reached",
            "iterations": self.max_iterations,
            "message": "Agent stopped at execution limit"
        }



      