"""Lean library for forming open-data metadata: read → analyze → describe →
export (passport, structure, Schema.org)."""

from .analyze import Column, Dataset, analyze
from .describe import (
    Description, describe, get_last_llm_error, list_models, llm_selftest,
    ollama_available, pick_model, pull_model,
)
from .passport import SupplierRequisites, build_passport_data, to_meta_csv, to_meta_json
from .reader import SUPPORTED, read_dataset
from .schemaorg import to_json_ld, to_json_ld_string, to_readme
from .structure import to_structure_csv, to_structure_json

__all__ = [
    "Column", "Dataset", "analyze",
    "Description", "describe", "ollama_available",
    "list_models", "pick_model", "pull_model",
    "get_last_llm_error", "llm_selftest",
    "read_dataset", "SUPPORTED",
    "SupplierRequisites", "build_passport_data", "to_meta_csv", "to_meta_json",
    "to_structure_csv", "to_structure_json",
    "to_json_ld", "to_json_ld_string", "to_readme",
]
