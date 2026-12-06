# Chapter 1: Building an Agentic System from Scratch using the Native OpenAI SDK

A foundational DataOps agent built with the native OpenAI Python SDK, Pydantic, and SQLite. The project demonstrates Agentic AI and Agent Harness Engineering without orchestration frameworks such as LangChain or LangGraph.

## 1. Project Overview

The business use case is a bounded data operation: validate a registered orders dataset, import it into a local database, verify the stored records against the source, and summarize the outcome.

The project demonstrates how to:

- Define an agent through instructions and available tools.
- Build a runtime that manages model calls, tool execution, observations, and termination.
- Keep data validation and database writes in deterministic Python functions.
- Distinguish a completed model response from verified task completion.

The LLM interprets the goal, selects tools, reasons over observations, and produces the final explanation. Python enforces explicit rules: permitted tool names, accepted arguments, row validity, database writes, and record comparison. This makes the boundary between probabilistic decisions and deterministic execution visible. The agent is an educational implementation with bounded safeguards, not a production-ready data platform.

## 2. System Architecture

```mermaid
flowchart TD
    U[User Goal] --> H[Runtime / Harness]
    A[Agent Definition: instructions and tools] --> H
    H --> C[Context Assembly: goal and accumulated history]
    C --> L[LLM: OpenAI Responses API]
    A --> L
    L --> R[Response Processing: status, output, function calls]
    R --> Q{Action Routing}
    Q -->|Function call| T[Tool Authorization: agent allowlist and registry]
    T --> V[Input Validation: DatasetInput]
    V --> E[Tool Execution: registered Python function]
    E --> O[Observation: structured result or handled error]
    T -->|Rejected| O
    V -->|Rejected| O
    O --> F[Feedback Loop: append function_call_output]
    F --> C
    Q -->|No function calls| P[Completion Policy: verified flag]
    P --> Z[Final response: completed or unverified]
    R -->|Incomplete model response| X[Stop: model_incomplete]
    H -->|Iteration budget exhausted| Y[Stop: iteration_limit_reached]
```

The runtime sends agent instructions, function definitions, and accumulated history on each model invocation. It preserves model output, including returned reasoning items, and correlates tool observations with requests using `call_id`. `store=False` disables response storage for these API requests; conversation history is maintained locally for the duration of the run.

The tool boundary has two layers: a function must be both exposed by the agent and present in the Python registry; its JSON arguments must then pass local Pydantic validation. Tool implementations additionally validate the source data before using it.

## 3. Agent Harness Components

| Component | Responsibility | Corresponding code implementation |
| --- | --- | --- |
| Agent orchestration | Coordinate model turns, tool requests, and termination | `runtime.py`: `AgentRuntime.run()`; `main.py`: `main()` |
| Context management | Assemble and append the user goal, model output, and tool observations | `runtime.py`: local `history`, `history.extend()`, `history.append()` |
| State management | Track conversation history and verification during one run | `runtime.py`: local `history` and `verified` variables |
| Model invocation | Invoke the configured model with instructions and tools | `runtime.py`: `call_model()`, `client.responses.create()` |
| Native function calling | Describe callable functions using OpenAI function schemas | `tools.py`: `TOOL_DEFINITIONS`; `runtime.py`: `function_call` processing |
| Tool routing | Identify requested functions and send them through execution checks | `runtime.py`: `tool_calls` filtering and `execute_tool()` |
| Tool registry | Map allowed tool names to Python callables | `tools.py`: `TOOL_REGISTRY` |
| Tool authorization | Require membership in both agent tools and the registry | `runtime.py`: `execute_tool()` and `allowed_tools` |
| Input guardrails | Reject unsupported datasets, extra arguments, invalid rows, empty input, and duplicate IDs | `tools.py`: `DatasetInput`, `Order`, `read_orders()`; `runtime.py`: `model_validate_json()` |
| Dynamic function dispatch | Resolve a registered callable and invoke validated keyword arguments | `runtime.py`: `TOOL_REGISTRY[tool_name]`, `function(**arguments.model_dump())` |
| Observation management | Serialize results and correlate them with tool calls | `runtime.py`: JSON `function_call_output` with `call_id` |
| Feedback loop | Let the model choose its next action using previous observations | `runtime.py`: bounded loop in `run()` |
| Completion guardrails | Return `completed` only when the model stops requesting tools and verification is true | `runtime.py`: `verified` tracking and terminal branch |
| Error handling | Return structured observations for authorization, validation, and selected execution failures | `runtime.py`: `execute_tool()` exception handlers |
| Reliability management | Revalidate data during each operation, use transactional UPSERT, compare exact records, and configure SDK retries | `tools.py`: `read_orders()`, `import_orders()`, `verify_import()`; `runtime.py`: `OpenAI(max_retries=2)` |
| Resource limits | Bound model iterations, output tokens, and individual SDK request timeout | `config.py`: `MAX_ITERATIONS`; `runtime.py`: `max_output_tokens=2000`, `timeout=60.0` |
| Observability | Log iterations, requested tools, observations, and handled execution exceptions | `main.py`: logging configuration; `runtime.py`: `logger` calls |

## 4. Agent Execution Lifecycle

The following sequence illustrates the intended successful path. Tool order is guided by instructions and descriptions; the runtime does not implement a deterministic inspect → import → verify state machine.

```mermaid
sequenceDiagram
    actor User
    participant App as main.py
    participant Harness as AgentRuntime
    participant Model as OpenAI LLM
    participant Tools as Python Tools
    participant DB as SQLite

    User->>App: Start application with predefined goal
    App->>Harness: run(dataops_agent, goal)
    Harness->>Harness: Initialize history and verified=false
    Harness->>Model: Assemble context, instructions, and tools
    Model-->>Harness: inspect_orders(dataset="orders")
    Harness->>Harness: Check response status, authorize, validate arguments
    Harness->>Tools: inspect_orders("orders")
    Tools->>Tools: Validate CSV rows, nonempty input, unique IDs
    Tools-->>Harness: Validation observation
    Harness->>Model: Updated history and inspection observation
    Model-->>Harness: import_orders(dataset="orders")
    Harness->>Harness: Reset verified; authorize and validate arguments
    Harness->>Tools: import_orders("orders")
    Tools->>Tools: Revalidate source dataset
    Tools->>DB: Create table if needed; transactional UPSERT
    DB-->>Tools: Commit
    Tools-->>Harness: Import observation
    Harness->>Model: Updated history and import observation
    Model-->>Harness: verify_import(dataset="orders")
    Harness->>Harness: Authorize and validate arguments
    Harness->>Tools: verify_import("orders")
    Tools->>DB: Read all orders sorted by ID
    DB-->>Tools: Stored rows
    Tools->>Tools: Compare complete source and database records
    Tools-->>Harness: verified=true observation
    Harness->>Harness: Set verified=true
    Harness->>Model: Updated history and verification observation
    Model-->>Harness: Final summary without function calls
    Harness->>Harness: Evaluate completion condition
    Harness-->>App: status=completed, iterations, answer
    App-->>User: Print JSON result
```

Every completed model turn is appended to history. If the model requests tools, their observations are appended before the next invocation. A model response with `status="completed"` only means generation finished; it does not establish business success.

## 5. Project Structure

```text
dataops-agents/
├── .env                 # Local environment configuration; ignored by Git
├── .gitignore           # Excludes environment, cache, and database artifacts
├── README.md            # Architecture and operating guide
├── requirements.txt     # Third-party Python dependencies
├── main.py              # Logging, predefined goal, runtime entry point, JSON output
├── agent.py             # Agent dataclass, operating instructions, DataOps instance
├── config.py            # Environment loading, model/iteration settings, trusted paths
├── runtime.py           # Model loop, authorization, dispatch, observations, completion
├── tools.py             # Input/data models, CSV/SQLite tools, registry, tool definitions
├── data/
│   ├── orders.csv       # Registered source dataset
│   └── orders.db        # Local SQLite database; created by import, ignored by Git
├── .venv/               # Local virtual environment; ignored by Git
└── __pycache__/         # Generated Python bytecode; ignored by Git
```

`config.py` resolves data paths relative to its own location. The dataset registry exposes only the identifier `orders`; the model cannot supply arbitrary file paths. There is no dedicated automated test suite in the current project. The commented testing block in `tools.py` is inactive.

## 6. Engineering Design Principles

### Separation of Concerns

`agent.py` defines intent and available capabilities. `runtime.py` controls execution. `tools.py` contains business operations and schemas. `config.py` owns environment settings and trusted paths, while `main.py` provides the application entry point.

### Deterministic vs Probabilistic Execution

The model chooses actions and interprets observations. Python validates data and performs parameterized SQL operations. The importer calls `read_orders()` itself, so an import still validates source data even if the model skips the inspection tool. Validation does not depend on the model remembering an earlier result.

### Reusable Agent Runtime

`AgentRuntime.run(agent, goal)` accepts an `Agent` rather than embedding its instructions directly. This provides a reusable loop shape, but reuse is currently limited by the global registry, shared `DatasetInput` schema, and hard-coded `import_orders` / `verify_import` completion behavior.

### Schema-Based Validation

`DatasetInput` accepts only `{"dataset": "orders"}` and forbids extra fields. Its generated JSON Schema is sent to the model with `strict=True`, and arguments are validated again locally. `Order` requires a positive integer ID, a nonnegative integer amount in cents, and a status of `completed` or `pending`. Pydantic converts compatible CSV strings into integers; these models do not enable strict type mode. Empty datasets and duplicate IDs are rejected explicitly.

### Tool-Level Authorization

The harness checks tool names against both `agent.tools` and `TOOL_REGISTRY`. Dispatch uses a dictionary of known callables, without evaluating generated code. This is an application-level allowlist, not identity-based access control or a sandbox.

### Idempotency through Database UPSERT

`order_id` is the SQLite primary key. Parameterized `INSERT ... ON CONFLICT(order_id) DO UPDATE` updates existing records and inserts new ones within a transaction. Reimporting identical records does not duplicate them. UPSERT does not delete database rows absent from the current CSV; verification compares the entire table and will report a mismatch if stale rows remain.

### Structured Error Handling

Unauthorized calls return `ok: false`. Pydantic errors produce structured validation details without input values or context. Selected execution exceptions (`OSError`, `sqlite3.Error`, `ValueError`) are logged and returned with a generic operation-failure message. The model receives these observations and decides whether to recover or stop. Other exceptions and exhausted SDK request failures are not caught by the run loop.

### Controlled Agent Termination

A final response without tool calls yields `completed` only if `verified` is true; otherwise it yields `unverified`. Any request named `import_orders` resets that flag before execution. A `verify_import` observation sets it according to whether `verified` is exactly `True`. The runtime also returns `model_incomplete` for an unfinished model response and `iteration_limit_reached` when its loop budget is exhausted.

## 7. Technology Stack

| Technology | Use and architectural rationale |
| --- | --- |
| Python | Implements a transparent runtime and deterministic data operations. Python 3.10+ is a practical baseline for this project and current dependency installation. |
| OpenAI Python SDK (`openai`) | Provides the Responses API, native function calling, request timeout, and SDK retry configuration without an orchestration framework. |
| Pydantic v2 (`pydantic>=2,<3`) | Validates arguments and CSV records, serializes validated values, and generates tool parameter schemas. |
| python-dotenv (`python-dotenv`) | Loads local `.env` configuration through `config.py`. |
| SQLite (`sqlite3`, standard library) | Provides a local transactional database and primary-key UPSERT without a separate database service. |
| Python standard library | `csv` parses source data; `json` serializes observations/results; `logging` records execution; `pathlib` resolves paths; `dataclasses` defines agent configuration; `contextlib` closes database connections. |

The dependency file does not pin `openai` or `python-dotenv` versions and does not provide a lockfile. The model defaults to `gpt-6-luna` in code and can be overridden through `OPENAI_MODEL`; actual model availability depends on the configured OpenAI account.

## 8. Setup and Execution

Run these commands from the repository root using Python 3.10+ and an OpenAI API account with access to a model supporting the requested Responses API features.

### Create and Activate a Virtual Environment

```bash
cd dataops-agents
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

### Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### Configure Environment Variables

Create a local `.env` file in `dataops-agents/` with placeholders replaced locally:

```dotenv
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=your_responses_api_model_id
MAX_ITERATIONS=10
```

`OPENAI_API_KEY` is read by the SDK. `config.py` loads `.env`, reads `OPENAI_MODEL` and `MAX_ITERATIONS`, and fixes the CSV/database locations under `data/`. Existing process environment variables take precedence under the default dotenv loading behavior. Keep credentials out of source control; `.env` is ignored. `MAX_ITERATIONS` must be an integer, and a positive value is needed to execute model turns.

### Run the Application

```bash
python main.py
```

The entry point uses this predefined goal; it does not accept interactive or command-line goal input:

```text
Import the orders dataset into the database.

Validate the data before importing.
Verify the database after importing.
Provide a final execution summary.
```

To supply a goal programmatically, call `AgentRuntime().run(agent=dataops_agent, goal=...)` from Python. The shipped entry point requires no changes to run its existing example.

### Test Tools Independently

The following manual smoke check uses the real CSV and a temporary SQLite database. It requires the installed dependencies but makes no model calls and needs no API key. Assigning `tools.DB_PATH` here affects only this Python process and leaves `data/orders.db` untouched.

```bash
python - <<'PY'
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tools

with TemporaryDirectory() as directory:
    tools.DB_PATH = Path(directory) / "orders.db"
    for function in (tools.inspect_orders, tools.import_orders, tools.verify_import):
        print(function.__name__)
        print(json.dumps(function(dataset="orders"), indent=2))
PY
```

Direct calls bypass harness authorization and argument parsing; the functions still validate CSV records through `read_orders()`. This smoke check is not a substitute for automated tests of runtime behavior and failure paths.

### Example Input and Expected Output

The supplied CSV contains:

```csv
order_id,amount_cents,status
1001,12050,completed
1002,8500,pending
1003,21000,completed
```

For that unchanged file and a matching database, expected tool results include:

| Tool | Expected result fields |
| --- | --- |
| `inspect_orders` | `ok: true`, `valid_records: 3`, `total_amount_cents: 41550` |
| `import_orders` | `ok: true`, `records_processed: 3` |
| `verify_import` | `ok: true`, `expected_records: 3`, `actual_records: 3`, `verified: true` |

The application prints logs followed by `FINAL RESULT` and JSON. An illustrative successful result is:

```json
{
  "status": "completed",
  "iterations": 4,
  "answer": "Validated 3 orders, imported them, and verified that all database records match the source."
}
```

Four iterations represent the illustrated three-tool path followed by a final text response. Actual tool choices, iteration count, and answer wording depend on the model; this example is not a recorded execution result. Existing database contents can affect verification.

## 9. Current Limitations

- **OpenAI-specific coupling:** the runtime directly uses OpenAI Responses API objects, function-call formats, and encrypted reasoning output. There is no provider adapter.
- **Shared tool input schema:** every tool uses `DatasetInput`; the registry does not associate a distinct validator with each callable.
- **Append-only context:** all model output and observations accumulate and are resent. There is no context-window accounting, compaction, or summarization.
- **In-memory state:** history and verification exist only within `run()`. There are no checkpoints, restart recovery, or durable execution records.
- **Synchronous execution:** model and tool calls block. `parallel_tool_calls=False` is configured, and returned calls are executed sequentially. There is no tool timeout or whole-run deadline.
- **Limited resource accounting:** iterations, per-response output tokens, and SDK timeout are bounded, but there is no cumulative token budget, usage aggregation, or monetary cost tracking. Retries do not establish a fixed total run duration.
- **Limited security guardrails:** dataset/tool allowlists, schema checks, parameterized SQL, and instructions to treat tool output as data provide useful boundaries. There is no sandbox, approval policy, user-based authorization, comprehensive prompt-injection defense, or log redaction policy. Observations and exception traces are logged.
- **DataOps-specific completion:** the harness recognizes particular tool names and a `verified` field. It does not track a completed inspection or successful import as separate prerequisites. Verification of an already-matching database can satisfy its completion flag.
- **No deterministic workflow sequencing:** instructions guide inspect/import/verify order, but authorization does not depend on workflow state. The importer independently revalidates data; the harness does not enforce the full sequence.
- **Limited failure recovery:** selected tool errors become observations, but there is no application-level retry/backoff policy for tools, compensating action, or catch-all recovery for model/API failures.
- **Small-dataset assumptions:** source rows and database results are loaded into memory. Verification checks the entire `orders` table, and each tool rereads the CSV without a source snapshot or change detection.
- **Minimal observability and validation infrastructure:** there are no structured traces, evaluation suite, automated tests, benchmark results, or dependency lockfile in the project.

## 10. Future Roadmap

The following improvements are planned directions, not implemented capabilities:

| Improvement | Engineering direction |
| --- | --- |
| Provider-independent model abstraction | Introduce adapters and normalized model response/tool-call types. |
| Centralized tool registry with per-tool schemas | Consolidate callable, description, input/output schemas, and authorization metadata into tool specifications. |
| Advanced context management and compaction | Add token-aware history selection, summarization, and preservation of essential observations. |
| Persistent state and checkpointing | Store execution state and resume interrupted runs with explicit recovery semantics. |
| Asynchronous tool execution | Support async invocation, safe concurrency, cancellation, and tool deadlines. |
| Token and cost management | Record usage, estimate monetary cost, and enforce cumulative budgets. |
| Advanced guardrails | Add workflow policies, stronger authorization, isolation, redaction, and defenses for untrusted content. |
| Agent observability and evaluation | Introduce structured traces, tool/runtime tests, failure scenarios, and repeatable outcome evaluations. |
| MCP integration | Explore exposing or consuming tools through the Model Context Protocol with explicit trust boundaries. |
| Multi-agent orchestration | Explore specialized agents and controlled handoffs after strengthening the single-agent execution contract. |

A key next step is to move completion rules into an explicit task policy so that the runtime can be reused while DataOps prerequisites are enforced independently of model behavior.
