# Pydantic v2 — Quick Developer Guide

A practical reference for the DataOps Agents project (Chapter 2: Tool Engineering).

## 1. Why Pydantic?

Python type hints alone do not enforce types at runtime. Pydantic validates incoming data, parses values, serializes objects and generates JSON schemas.

```bash
python -m pip install 'pydantic>=2,<3'
```

| Java / Spring Boot | Pydantic equivalent |
|---|---|
| DTO / POJO | `BaseModel` |
| Jakarta Bean Validation | `Field()` and validators |
| Jackson deserialization | `model_validate()`, `model_validate_json()` |
| Jackson serialization | `model_dump()`, `model_dump_json()` |
| OpenAPI data schema | `model_json_schema()` |
| Enum-like restriction | `Literal`, `Enum` |

## 2. Define a model

```python
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, ValidationError

class Order(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: int = Field(gt=0)
    amount_cents: int = Field(ge=0)
    status: Literal["completed", "pending"]

order = Order(order_id=101, amount_cents=500, status="completed")
print(order.amount_cents)  # 500
```

`BaseModel` provides initialization and validation; no custom `__init__()` is needed. `Literal` restricts accepted values during Pydantic validation. Outside Pydantic, a type hint alone does not enforce that restriction at runtime.

## 3. Field(): field-level configuration

```python
amount_cents: int = Field(
    ge=0,
    le=100000,
    description="Order amount in cents",
    strict=True
)
```

| Argument | Purpose |
|---|---|
| `gt`, `ge` | Greater than; greater than or equal |
| `lt`, `le` | Less than; less than or equal |
| `min_length`, `max_length` | Length constraints |
| `pattern` | Regular expression constraint |
| `description` | Metadata included in JSON schema; not a validation rule |
| `default` | Value when omitted |
| `default_factory` | Generate a default, e.g. `Field(default_factory=list)` |
| `alias` | Alternative field name for input; use `by_alias=True` when dumping by alias |
| `strict=True` | Restrict implicit type conversion |

Example for an agent tool:

```python
class SearchOrdersInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["all", "completed", "pending"] = Field(
        description="Filter orders by status"
    )
```

This field is required. Its description guides the LLM; the `Literal` enforces permitted values.

## 4. Required vs nullable vs default

| Declaration | Required? | Accepts None? |
|---|---|---|
| `order_id: int` | Yes | No |
| `quantity: int = 1` | No | No |
| `status: str \| None` | Yes | Yes |
| `description: str \| None = None` | No | Yes |
| `tags: list[str] = Field(default_factory=list)` | No | No |

In Pydantic v2, nullable does not mean optional to supply. Defaults are not validated by default; enable `validate_default=True` when necessary.

## 5. Supported types and nested models

Use normal Python types: `str`, `int`, `float`, `bool`, `list[str]`, `dict[str, int]`, `set[str]`, `Literal[...]`, unions (`int | None`), enums and nested models.

```python
class Customer(BaseModel):
    customer_id: int
    name: str

class CustomerOrder(BaseModel):
    order_id: int
    customer: Customer

order = CustomerOrder.model_validate({
    "order_id": 101,
    "customer": {"customer_id": 1, "name": "Alex"}
})
```

Nested data is validated automatically.

## 6. ConfigDict: model-level configuration

```python
class ToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ok: bool
    message: str

class ImportOrdersOutput(ToolOutput):
    records_processed: int = Field(ge=0)
```

Child models inherit fields and configuration.

| Option | Purpose |
|---|---|
| `extra="forbid"` | Reject unknown fields |
| `extra="ignore"` | Ignore unknown fields (default) |
| `extra="allow"` | Accept and retain unknown fields |
| `strict=True` | Restrict type coercion |
| `frozen=True` | Prevent normal attribute reassignment (not deep immutability) |
| `validate_assignment=True` | Validate later attribute assignments |
| `validate_default=True` | Validate default values |
| `str_strip_whitespace=True` | Strip surrounding string whitespace |

## 7. Core methods — memorize these

| Method | Input → Output |
|---|---|
| `Order.model_validate(data)` | Python dictionary/object → validated model |
| `Order.model_validate_json(raw)` | JSON string/bytes → validated model |
| `order.model_dump()` | Model → Python dictionary |
| `order.model_dump(mode="json")` | Model → JSON-compatible Python dictionary |
| `order.model_dump_json()` | Model → JSON string |
| `Order.model_json_schema()` | Model class → JSON schema dictionary |
| `order.model_copy()` | Copy model (updates are not validated) |
| `Order.model_construct(...)` | Construct model without validation; trusted data only |

```python
data = {"order_id": 101, "amount_cents": 500, "status": "completed"}
raw = '{"order_id": 101, "amount_cents": 500, "status": "completed"}'

order = Order.model_validate(data)
order = Order.model_validate_json(raw)

print(order.model_dump())       # Python dict
print(order.model_dump_json())  # JSON string
print(Order.model_json_schema())
```

Validation and schema generation are called on the **class**; serialization is called on the **instance**. `mode="json"` converts values such as datetimes into JSON-compatible representations, but does not produce a JSON string.

## 8. Strict validation vs normalization

CSV ingestion intentionally allows conversion because CSV values are strings:

```python
order = Order.model_validate({
    "order_id": "101", "amount_cents": "500", "status": "completed"
})
```

Internal tool outputs should obey their declared contract:

```python
ImportOrdersOutput.model_validate({
    "ok": True, "message": "Imported", "records_processed": "3"
})  # ValidationError: expected int, not str
```

| Input for a nonnegative integer | Lax | Strict |
|---|---|---|
| `3` | Accept | Accept |
| `"3"` | Convert | Reject |
| `3.0` | Convert | Reject |
| `True` | Convert to 1 | Reject |
| `"three"` | Reject | Reject |
| `-3` | Reject | Reject |

Strict mode is configurable per model, field or validation call. Some types (e.g. dates) have different strict rules for JSON input versus Python objects.

**Design rule:** Normalize external data deliberately; enforce internal contracts strictly.

## 9. Custom business validation

### Validate one field

```python
from pydantic import field_validator

class Payment(BaseModel):
    amount_cents: int = Field(ge=0)

    @field_validator("amount_cents")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value % 5 != 0:
            raise ValueError("Amount must be divisible by 5")
        return value
```

### Validate multiple fields together

```python
from pydantic import model_validator

class PriceRange(BaseModel):
    minimum: int
    maximum: int

    @model_validator(mode="after")
    def validate_range(self):
        if self.minimum > self.maximum:
            raise ValueError("Minimum cannot exceed maximum")
        return self
```

Use `Field()` for standard constraints, `@field_validator` for individual field logic and `@model_validator` for cross-field logic. Validators can also run before parsing using `mode="before"` when raw input needs preprocessing.

## 10. Handling validation errors

```python
try:
    Order.model_validate({"order_id": -1, "amount_cents": 500,
                          "status": "completed"})
except ValidationError as error:
    print(error.errors())
```

In production, avoid sending raw error details containing sensitive input to the LLM or logs. Return controlled, structured errors instead.

## 11. Pydantic in our agent architecture

```mermaid
flowchart TD
    A[Tool Registry: model_json_schema] --> B[LLM generates tool call]
    B --> C[Tool Executor: authorization and registry lookup]
    C --> D[Input: model_validate_json]
    D --> E[Approval gate]
    E --> F[Handler: unpack model_dump]
    F --> G[Output: model_validate]
    G --> H[Serialize: model_dump mode=json]
    H --> I[Observation to Runtime and LLM]
```

Core executor snippet (assumes an authorized `spec` and that approval requirements have been handled):

```python
# Parse and validate LLM-generated JSON arguments
arguments = spec.input_schema.model_validate_json(raw_arguments, strict=True)

# Execute registered function using keyword argument unpacking
result = spec.handler(**arguments.model_dump())

# Validate returned business data
validated_output = spec.output_schema.model_validate(result, strict=True)

# Return a JSON-compatible Python dictionary
return validated_output.model_dump(mode="json")
```

- `input_schema` and `output_schema` store references to Pydantic model classes, not instances.
- `handler` stores the callable tool function reference.
- `**arguments.model_dump()` turns `{"dataset": "orders"}` into `dataset="orders"`.
- Validation failures should become structured executor errors.
- Schema validation does not guarantee factual accuracy, authorization or business correctness. A failed output validation does not undo an already committed database write.
- Provider-specific structured tool schemas may require additional adaptation; Pydantic JSON schema is not automatically compatible with every provider's strict schema subset.

## 12. When to use Pydantic

| Use case | Recommended |
|---|---|
| LLM tool arguments and structured responses | Pydantic |
| Tool output contracts | Pydantic |
| API responses / external data / CSV ingestion | Pydantic |
| Agent state requiring validated serialization | Pydantic |
| Application settings | `pydantic-settings` (separate package) |
| Trusted internal tool metadata (`ToolSpec`) | Dataclass |
| Runtime, Registry, Executor | Regular class |
| Business logic | Regular functions or classes |

## 13. Quick revision

- `BaseModel`: define and validate a data contract.
- `Field()`: constraints, metadata, defaults, aliases.
- `Literal`: permitted values.
- `ConfigDict`: model-wide behavior.
- `model_validate*`: incoming data to model.
- `model_dump*`: model to transferable data.
- `model_json_schema`: communicate the contract to the LLM or other systems.
- `ValidationError`: handle invalid data.
- Custom validators: enforce additional business rules.

Official reference: [Pydantic v2 documentation](https://docs.pydantic.dev/latest/).
