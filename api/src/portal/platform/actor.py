from dataclasses import dataclass
from typing import Literal
from uuid import UUID


@dataclass(frozen=True)
class Actor:
    kind: Literal["supplier", "system"]
    supplier_id: UUID | None = None

    @classmethod
    def supplier(cls, supplier_id: UUID) -> "Actor":
        return cls("supplier", supplier_id)

    @classmethod
    def system(cls) -> "Actor":
        return cls("system")
