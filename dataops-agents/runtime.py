import json
import logging
import sqlite3

from openai import OpenAI

from pydantic import ValidationError

from agent import Agent

from config import (
    OPENAI_MODEL,
    MAX_ITERATIONS
)

from tools import (
    TOOL_REGISTRY,
    DatasetInput
)


logger = logging.getLogger(__name__)


class AgentRuntime:

    def __init__(self):

        self.client = OpenAI(
            timeout=60.0,
            max_retries=2
        )

        self.model = OPENAI_MODEL

        self.max_iterations = MAX_ITERATIONS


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
    
    # This is From the runtime harness layer 
    # tool_call Tool call object returned by the LLM
    def execute_tool(self, agent: Agent, tool_call):

        """
        tool_call is the LLM response which may look like 
        {
            "type": "function_call",
            "name": "inspect_orders",
            "arguments": "{\"dataset\":\"orders\"}",
            "call_id": "call_123"
        }

        Question : Where do we define the function tool call response schema?
        Answer: OPENAI has its own. 
        """
        tool_name = tool_call.name

        # Here we are extrating only the name from each dictionary and creating a Set. {} -> SET
        allowed_tools = {
            tool["name"]
            for tool in agent.tools
        }

        if (
            tool_name not in allowed_tools
            or tool_name not in TOOL_REGISTRY
        ):
            return {
                "ok": False,
                "error": "Tool is not authorized"
            }

        try:
            # IMPORTANT: VALIDATING ARGUMENT AGAIN
            # NEVER ASSUME THE RESPONSE WHICH LLM GAVE IS CORRCT, always validate. 
            arguments = DatasetInput.model_validate_json(
                tool_call.arguments
            )

            function = TOOL_REGISTRY[tool_name]

            result = function(
                **arguments.model_dump()
            )

            return result

        except ValidationError as error:

            return {
                "ok": False,
                "error": "Validation failed",
                "details": error.errors(
                    include_input=False,
                    include_context=False,
                    include_url=False
                )
            }

        except (
            OSError,
            sqlite3.Error,
            ValueError
        ) as error:

            logger.exception("Tool execution failed")

            return {
                "ok": False,
                "error": type(error).__name__,
                "message": "Unable to complete operation"
            }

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

                logger.info(
                    "Observation: %s",
                    observation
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



      