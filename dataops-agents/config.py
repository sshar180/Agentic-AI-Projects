import os
from pathlib import Path
from dotenv import load_dotenv

"""
Step 1
__file__
Path of the current Python file config.py

Step 2
Path(__file__)
Converts the path string into a Path object.

Step 3
.resolve()
Returns the absolute, resolved path.
/Users/shubham/dataops-agents/config.py

Step 4
.parent
Returns the containing directory.
/Users/shubham/dataops-agents/
"""
BASE_DIR = Path(__file__).resolve().parent

# IN PYTHON / MEANING CONCATINATION IN PATH WITH /
load_dotenv(BASE_DIR / ".env")

# THE SECOND VALUE IS DEFAULT VALUE IN CASE ENV VERIABLE DONE'T HAVE VALUE
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")

MAX_ITERATIONS = int(os.getenv("MAX_ITERATIONS", "10"))

DB_PATH = BASE_DIR / "data" / "orders.db"


"""
We won't allow the LLM to generate arbitrary filesystem paths and read any file on our computer. 
It will only be allowed to request registered datasets.
"""
DATASETS = {
    "orders": BASE_DIR / "data" / "orders.csv"
}



