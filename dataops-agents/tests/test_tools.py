import json

import pytest
import httpx

from pydantic import BaseModel, ConfigDict

from tool_registry import (
    ToolRegistry,
    ToolExecutionError
)

from tool_executor import ToolExecutor

import tools


def test_valid_tool_execution():

    executor = ToolExecutor(
        tools.TOOL_REGISTRY
    )

    result = executor.execute(

        name="inspect_orders",

        raw_arguments='{"dataset":"orders"}',

        allowed_tools={"inspect_orders"}
    )

    assert result["ok"] is True

    assert result["valid_records"] > 0


@pytest.mark.parametrize(
    "arguments",
    [
        '{"dataset":"customers"}',
        '{"dataset":"orders","extra":true}',
        '{}',
        'invalid json'
    ]
)
def test_invalid_arguments(arguments):

    executor = ToolExecutor(
        tools.TOOL_REGISTRY
    )

    result = executor.execute(

        name="inspect_orders",

        raw_arguments=arguments,

        allowed_tools={"inspect_orders"}
    )

    assert result["ok"] is False

    assert result["error"] == "INVALID_ARGUMENTS"

def test_unauthorized_tool():

    executor = ToolExecutor(
        tools.TOOL_REGISTRY
    )

    result = executor.execute(

        name="import_orders",

        raw_arguments='{"dataset":"orders"}',

        allowed_tools={"inspect_orders"}
    )

    assert result["ok"] is False

    assert result["error"] == (
        "TOOL_NOT_AUTHORIZED"
    )

def test_invalid_tool_output():

    registry = ToolRegistry()

    class TestInput(BaseModel):

        model_config = ConfigDict(
            extra="forbid"
        )

        value: int


    class TestOutput(BaseModel):

        ok: bool

        count: int


    @registry.tool(
        name="broken_tool",
        description="A deliberately broken tool",
        input_schema=TestInput,
        output_schema=TestOutput,
        effect="read"
    )
    def broken_tool(value: int):

        return {
            "ok": True,
            "count": "invalid"
        }


    executor = ToolExecutor(registry)

    result = executor.execute(
        name="broken_tool",
        raw_arguments='{"value":5}',
        allowed_tools={"broken_tool"}
    )

    assert result["error"] == (
        "OUTPUT_VALIDATION_FAILED"
    )

def test_approval_required():

    registry = ToolRegistry()

    calls = []

    @registry.tool(
        name="protected_import",
        description="Protected database write",
        input_schema=tools.DatasetInput,
        output_schema=tools.ToolOutput,
        effect="write",
        requires_approval=True
    )
    def protected_import(dataset: str):

        calls.append(dataset)

        return {
            "ok": True,
            "message": "Imported"
        }


    executor = ToolExecutor(registry)

    result = executor.execute(
        name="protected_import",
        raw_arguments='{"dataset":"orders"}',
        allowed_tools={"protected_import"}
    )

    assert result["error"] == "APPROVAL_REQUIRED"

    assert calls == []

def test_import_and_verify(tmp_path, monkeypatch):

    csv_path = tmp_path / "orders.csv"

    csv_path.write_text(
        "order_id,amount_cents,status\n"
        "1001,12050,completed\n"
        "1002,8500,pending\n",
        encoding="utf-8"
    )

    monkeypatch.setitem(
        tools.DATASETS,
        "orders",
        csv_path
    )

    monkeypatch.setattr(
        tools,
        "DB_PATH",
        tmp_path / "orders.db"
    )

    executor = ToolExecutor(
        tools.TOOL_REGISTRY
    )

    allowed = {
        "inspect_orders",
        "import_orders",
        "verify_import"
    }

    arguments = json.dumps(
        {"dataset": "orders"}
    )

    inspected = executor.execute(
        "inspect_orders", arguments, allowed
    )

    assert inspected["ok"] is True

    for _ in range(2):

        imported = executor.execute(
            "import_orders",
            arguments,
            allowed
        )

        assert imported["ok"] is True

    verified = executor.execute(
        "verify_import",
        arguments,
        allowed
    )

    assert verified["verified"] is True

    assert verified["actual_records"] == 2

def test_customer_api():

    def handler(request):

        assert request.method == "GET"

        assert request.url.path == "/users/1"

        return httpx.Response(
            200,
            json={
                "id": 1,
                "name": "Test Customer"
            }
        )

    transport = httpx.MockTransport(handler)

    with httpx.Client(
        transport=transport
    ) as client:

        result = tools.fetch_demo_customer(
            customer_id=1,
            client=client
        )

    assert result["ok"] is True

    assert result["name"] == "Test Customer"


def test_customer_api_timeout():

    def handler(request):

        raise httpx.ReadTimeout(
            "Simulated timeout",
            request=request
        )

    transport = httpx.MockTransport(handler)

    with httpx.Client(
        transport=transport
    ) as client:

        with pytest.raises(
            ToolExecutionError
        ) as error:

            tools.fetch_demo_customer(
                customer_id=1,
                client=client
            )

    assert error.value.code == "UPSTREAM_TIMEOUT"





