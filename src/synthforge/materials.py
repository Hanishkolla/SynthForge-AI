"""In-memory definitions for trusted, deterministic family generators."""
from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class FileData:
    content: bytes
    role: str
    media_type: str

@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[tuple[str, str], ...]
    rows: tuple[tuple, ...]

@dataclass(frozen=True)
class SqlMaterial:
    tables: tuple[Table, ...]
    columns: tuple[tuple[str, str], ...]
    rows: tuple[tuple, ...]
    reference: str
    negatives: dict[str, str]

@dataclass(frozen=True)
class PythonCase:
    name: str
    input: Any
    expected: Any
    public: bool = False

@dataclass(frozen=True)
class PythonMaterial:
    starter: str
    reference: str
    cases: tuple[PythonCase, ...]
    function: str = "solve"
    submission: str = "python"

@dataclass(frozen=True)
class Blueprint:
    family: str
    domain: str
    subdomain: str
    title: str
    instructions: str
    difficulty: int
    evaluator: SqlMaterial | PythonMaterial
    context: str | None = None
