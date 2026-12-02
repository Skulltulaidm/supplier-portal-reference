"""Quién está haciendo la operación.

Un "actor" es la identidad con la que el código habla con la base de datos.
La base lo usa para decidir qué filas puede ver: un proveedor solo ve las suyas,
y el sistema (por ejemplo, el proceso que registra el resultado del escaneo)
puede ver todas.
"""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID


# frozen=True hace que el objeto no se pueda modificar después de crearlo.
# Así nadie cambia por accidente el proveedor de una operación a la mitad.
@dataclass(frozen=True)
class Actor:
    kind: Literal["supplier", "system"]
    supplier_id: UUID | None = None

    # Constructores con nombre: se lee mejor Actor.supplier(id) que Actor("supplier", id).
    @classmethod
    def supplier(cls, supplier_id: UUID) -> "Actor":
        return cls("supplier", supplier_id)

    @classmethod
    def system(cls) -> "Actor":
        return cls("system")
