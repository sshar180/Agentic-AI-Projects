import logging

from pydantic import ValidationError

from tool_registry import (
    ToolRegistry,
    ToolExecutionError
)


logger = logging.getLogger(__name__)

#The ToolExecutor is responsible for secure, validated execution of registered tools.
class ToolExecutor:

    def __init__(self, registry: ToolRegistry):

        self.registry = registry


    @staticmethod
    def failure(code: str, message: str) -> dict:

        return {
            "ok": False,
            "error": code,
            "message": message
        }


    def execute(
        self,
        name: str,
        raw_arguments: str,
        allowed_tools: set[str]
    ) -> dict:

        # 1. Authorization

        if name not in allowed_tools:

            return self.failure(
                "TOOL_NOT_AUTHORIZED",
                "Tool is not available to this agent"
            )


        # 2. Registry lookup

        spec = self.registry.get(name)

        if spec is None:

            return self.failure(
                "TOOL_NOT_FOUND",
                "Tool implementation not registered"
            )


        # 3. Input validation

        try:

            arguments = (
                spec.input_schema.model_validate_json(
                    raw_arguments,
                    strict=True
                )
            )

        except ValidationError:

            return self.failure(
                "INVALID_ARGUMENTS",
                "Arguments violate the tool input schema"
            )


        # 4. Approval policy

        if spec.requires_approval:

            return self.failure(
                "APPROVAL_REQUIRED",
                "This operation requires human approval"
            )


        # 5. Actual tool execution

        try:

            result = spec.handler(
                **arguments.model_dump()
            )

        except ToolExecutionError as error:

            return self.failure(
                error.code,
                error.message
            )

        except ValidationError:

            return self.failure(
                "BUSINESS_VALIDATION_FAILED",
                "Business data failed validation"
            )

        except Exception as error:

            logger.error(
                "Tool %s failed with %s",
                name,
                type(error).__name__
            )

            return self.failure(
                "TOOL_EXECUTION_FAILED",
                "Unable to complete tool operation"
            )


        # 6. Output validation

        try:

            validated_output = (
                spec.output_schema.model_validate(
                    result,
                    strict=True
                )
            )

        except ValidationError:

            logger.error(
                "Output contract violation: %s",
                name
            )

            return self.failure(
                "OUTPUT_VALIDATION_FAILED",
                "Tool returned an invalid result"
            )


        # 7. Serialize observation

        return validated_output.model_dump(
            mode="json"
        )