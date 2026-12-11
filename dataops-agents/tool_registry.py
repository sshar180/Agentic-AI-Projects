from dataclasses import dataclass
from typing import Callable, Literal

from pydantic import BaseModel

"""
 Below is the ToolSpec, this will hold all the details of each tool. 

 Below tools spec can be divided into two: Model and the Harness facing variables.

 -> LLM Model facing variable: Tool name, Description, Input Json Schema, Strict Mode.
 -> Harness facing variable: Handler (Holds Function reference), Output Schema, Approval requirements, Side effects 

"""

@dataclass(frozen=True)
class ToolSpec:

    name: str

    description: str

    input_schema: type[BaseModel]

    output_schema: type[BaseModel]

    # Making handler executable function, with ...-> input parameter and dict as the output.
    # ... ellipsis meaning it can hold any parameter, parameter is not specified. 
    """This Will Hold the actual tool function reference"""
    handler: Callable[..., dict] 

    effect: Literal["read", "write"] # effect is descriptive metadata. In our security chapter, we will use it for permission enforcement, approval policies and execution restrictions.

    requires_approval: bool = False


    def to_openai_schema(self) -> dict:

        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": (
                self.input_schema.model_json_schema()
            ),
            "strict": True
        }

""" Working : Below is Tool registry, all the tools (ToolSpec) will be defined inside the tool registry"""

class ToolRegistry:

    def __init__(self):

        self._tools: dict[str, ToolSpec] = {}

    #Goal: Register a tool and prevent duplicate names
    #Consumer: Application startup
    def register(self, spec: ToolSpec) -> None:

        if spec.name in self._tools:

            raise ValueError(
                f"Tool already registered: {spec.name}"
            )

        self._tools[spec.name] = spec

    #Goal: Retrieve a tool specification
    #Consumer: Tool Executer
    def get(self, name: str) -> ToolSpec | None:

        return self._tools.get(name)

    #Goal: Generate model-compatible tool schemas
    #Consumer: Agent configuration
    def definitions(self, *names: str) -> list[dict]:

        return [
            self._tools[name].to_openai_schema()
            for name in names
        ]

    #Goal: List All the registered tools 
    #Consumer: Debugger and Admin
    def names(self) -> list[str]:

        return list(self._tools.keys())


    """
    Working: This Decorator will take the tool since I'll be on the top of each tool method
    -> It'll take the tool -> Create the ToolSpec and then register it in the registory. 

    Notes: 
    >> Notice that definitions() requires explicit tool names.
    >> This means that registering ten tools does not automatically expose all ten tools to every agent.
    """

    def tool(
        self,
        *,
        name: str,
        description: str,
        input_schema: type[BaseModel],
        output_schema: type[BaseModel],
        effect: Literal["read", "write"],
        requires_approval: bool = False
    ):

        def decorator(func):

            spec = ToolSpec(
                name=name,
                description=description,
                input_schema=input_schema,
                output_schema=output_schema,
                handler=func,
                effect=effect,
                requires_approval=requires_approval
            )

            self.register(spec)

            return func

        return decorator

# This allows a tool to explicitly report an expected operational failure. Having a proper way of tool failer. 
"""
Throwing Custom Exception 

raise ToolExecutionError(
    code="UPSTREAM_TIMEOUT",
    message="Customer service did not respond"
)
"""
class ToolExecutionError(Exception):

    def __init__(self, code: str, message: str):

        super().__init__(message)

        self.code = code

        self.message = message