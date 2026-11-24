"""Shared column types for ORM models.

`Vector` maps the pgvector `vector(N)` column without pulling in the pgvector
Python package (not in 04_TRD §1). Values round-trip as Python `list[float]`:
the bind processor renders pgvector's text form `[a,b,c]` and the result
processor parses it back. ANN similarity operators are issued via SQL where
needed.

The `pg_enum` helper references the native ENUM types created by the migrations
(`create_type=False`), so the ORM never tries to CREATE/DROP them.
"""

from collections.abc import Callable

from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.types import UserDefinedType


class Vector(UserDefinedType):
    cache_ok = True

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def get_col_spec(self, **kw: object) -> str:
        return f"VECTOR({self.dim})"

    def bind_processor(self, dialect: object) -> Callable[[object], str | None]:
        def process(value: object) -> str | None:
            if value is None:
                return None
            return "[" + ",".join(str(float(x)) for x in value) + "]"  # type: ignore[union-attr]

        return process

    def result_processor(
        self, dialect: object, coltype: object
    ) -> Callable[[object], list[float] | None]:
        def process(value: object) -> list[float] | None:
            if value is None:
                return None
            if isinstance(value, (list, tuple)):
                return [float(x) for x in value]
            inner = str(value).strip().lstrip("[").rstrip("]")
            if not inner:
                return []
            return [float(x) for x in inner.split(",")]

        return process


def pg_enum(name: str, *labels: str) -> PgEnum:
    """A native ENUM column bound to an existing type (migrations own the type)."""
    return PgEnum(*labels, name=name, create_type=False)
