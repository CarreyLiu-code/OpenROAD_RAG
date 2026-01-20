"""
EDADocEval-QA Benchmark

A benchmark for evaluating type-aware retrieval in EDA documentation QA.

Query Types:
- PL (Parameter Lookup): table, inline_symbol
- SR (Syntax Retrieval): codeblock, command_mention
- PS (Procedure Synthesis): procedure_steps, file_artifact
- DC (Debug & Constraint): error_message, constraints, metrics
- VI (Visual/Interface): figure, gui_operation
"""

from pathlib import Path

BENCHMARK_DIR = Path(__file__).parent
DATA_DIR = BENCHMARK_DIR / "data"
METRICS_DIR = BENCHMARK_DIR / "metrics"

# Query type definitions
QUERY_TYPES = {
    "PL": {
        "name": "Parameter Lookup",
        "primary_types": ["table", "inline_symbol"],
    },
    "SR": {
        "name": "Syntax Retrieval",
        "primary_types": ["codeblock", "command_mention"],
    },
    "PS": {
        "name": "Procedure Synthesis",
        "primary_types": ["procedure_steps", "file_artifact"],
    },
    "DC": {
        "name": "Debug & Constraint",
        "primary_types": ["error_message", "constraints", "metrics"],
    },
    "VI": {
        "name": "Visual/Interface",
        "primary_types": ["figure", "gui_operation"],
    },
}

__all__ = ["BENCHMARK_DIR", "DATA_DIR", "QUERY_TYPES"]
