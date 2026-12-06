import csv
import sqlite3

from contextlib import closing 

from typing import Literal
"""
>> from typing import Literal

It restricts a type to specific perdefined value. Matlab only defined value hi bas vo variable hold kar sakta hai. 

status: Literal["completed", "pending"], ->>>> This mean the status variable can hold only, "completed" and "pending" value nothing else.
"""

from pydantic import BaseModel, Field, ConfigDict
""" pydantic library is for >> data validation, >> type conversion, >> serialization and >> json schema creation. 
1. BaseClass -> Base class for creating data validation models (Model is pojo, MVC vala, just like java bean)
2. Field ->  Defines validation constraints and filed metadata (Model is pojo, MVC vala)
3. ConfigDict ->> Configure models-leval behaviour, 

 """


from config import DATASETS, DB_PATH

#Below is the dataset Input class. 

class DatasetInput(BaseModel):

    """ Configuration  | Behavior
        extra="forbid" | Reject unknown fields
        extra="ignore" | Ignore unknown fields (default)
        extra="allow"  | Accept and retain unknown fields
    """
    """
    Why is this important in agentic AI?
        >> The LLM may generate incorrect or unexpected tool arguments. We validate those arguments before allowing the harness to execute the tool.
        >> This is one part of input guardrails, not a complete security mechanism.
    """
    model_config = ConfigDict(extra="forbid")

    dataset: Literal["orders"]

#Below is the Order Class. 
class Order(BaseModel):

    model_config = ConfigDict(extra="forbid")

    order_id: int = Field(gt=0) # gt greater than 

    amount_cents: int = Field(ge=0) # ge

    status: Literal["completed", "pending"]



"""
Note: Use an LLM for decisions that require reasoning. Use deterministic code for rules that can be explicitly defined.
"""

# Tool Functions
def read_orders(dataset: str) -> list[Order]:

    path = DATASETS[dataset] # Getting the CSV file path 

    with path.open(
        "r", encoding="utf-8", newline=""
    ) as file:

        reader = csv.DictReader(file)

        orders = [
            Order.model_validate(row)
            for row in reader
        ]

    if not orders:
        raise ValueError("Dataset is empty")

    order_ids = [order.order_id for order in orders]

    if len(order_ids) != len(set(order_ids)):
        raise ValueError("Duplicate order IDs found")

    return orders

#Validating the CSV order data 
def inspect_orders(dataset: str) -> dict:

    orders = read_orders(dataset) # above method to get the csv path and then reading it. 

    return {
        "ok": True,
        "dataset": dataset,
        "valid_records": len(orders),
        "total_amount_cents": sum(
            order.amount_cents for order in orders
        ),
        "message": "Dataset validation passed"
    }


def import_orders(dataset: str) -> dict:

    orders = read_orders(dataset)

    with closing(sqlite3.connect(DB_PATH)) as conn:

        with conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    order_id INTEGER PRIMARY KEY,
                    amount_cents INTEGER NOT NULL,
                    status TEXT NOT NULL
                )
            """)

            # Reprocessing the identical records doesn't create duplicated. 

            conn.executemany("""
                INSERT INTO orders (
                    order_id,
                    amount_cents,
                    status
                )
                VALUES (?, ?, ?)

                ON CONFLICT(order_id)
                DO UPDATE SET
                    amount_cents = excluded.amount_cents,
                    status = excluded.status
            """, [
                (
                    order.order_id,
                    order.amount_cents,
                    order.status
                )
                for order in orders
            ])

    return {
        "ok": True,
        "records_processed": len(orders),
        "message": "Database import committed"
    }

def verify_import(dataset: str) -> dict:

    orders = read_orders(dataset)

    expected = sorted([
        (
            order.order_id,
            order.amount_cents,
            order.status
        )
        for order in orders
    ])

    if not DB_PATH.exists():
        return {
            "ok": False,
            "message": "Database does not exist"
        }

    with closing(sqlite3.connect(DB_PATH)) as conn:

        actual = conn.execute("""
            SELECT order_id, amount_cents, status
            FROM orders
            ORDER BY order_id
        """).fetchall()

    verified = expected == actual

    return {
        "ok": verified,
        "expected_records": len(expected),
        "actual_records": len(actual),
        "verified": verified,
        "message": (
            "All records match"
            if verified
            else "Source and database mismatch"
        )
    }

"""Below three are connecting our python function to our LLM, and the agent harness"""

# Tool Registry Consumer will be Harness, which python function to execute 
"""Important, here we'll be using dynamic function disptch for implement it

>> In Python, functions are first-class objects. You can assign them to variables, pass them as arguments and store them in collections.

->function = TOOL_REGISTRY["inspect_orders"]
-> result = function(dataset="orders")

result = inspect_orders(dataset="orders")


Step1-> LLM response "import_orders" -> function = TOOL_REGISTRY["import_orders"] -> Function Execution (function(dataset="orders"))


"""
TOOL_REGISTRY = {
    "inspect_orders": inspect_orders,
    "import_orders": import_orders,
    "verify_import": verify_import
}


# This tells what each tool does and when to do it. 
"""Why we need tool description this is because, LLM cant see the internal python implementation of your tools. It relies on tool names, 
descriptions and parameters schemas to decide which tool to request. 
"""
TOOL_DESCRIPTIONS = {
    "inspect_orders": (
        "Read and validate an order dataset. "
        "Check its data quality before importing."
    ),

    "import_orders": (
        "Import validated orders into the database. "
        "Use after inspecting the dataset."
    ),

    "verify_import": (
        "Compare source orders with database records. "
        "Use after importing to verify correctness."
    )
}

#This is what we sends to the llm, looping through the "TOOL_REGISTRY", setting it up in a way that we can send the 
# 1. Parametes for that tool.
# 2. Description of that tool. 
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "name": name,
        "description": TOOL_DESCRIPTIONS[name],
        "parameters": DatasetInput.model_json_schema(),
        "strict": True
    }
    for name in TOOL_REGISTRY
]


# if __name__ == "__main__":
#     print("Testing tools...")

#     orders = read_orders("orders")
#     print(orders)

#     result = inspect_orders("orders")
#     print(result)
