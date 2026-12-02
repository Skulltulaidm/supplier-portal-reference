"""Quién es la persona (o la aplicación) que llama a la API.

IMPORTANTE: esta versión solo sirve para desarrollo local. Los tokens "dev:..." no son seguros.
En producción aquí va la validación de tokens de Microsoft Entra (aún no implementada);
por eso main.py se niega a arrancar si el entorno no es "local".
"""

from dataclasses import dataclass
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends, Request

from portal.platform.actor import Actor
from portal.platform.errors import ProblemError

# Rol que debe tener una aplicación (por ejemplo, una Azure Function) para usar rutas internas.
INTERNAL_ROLE = "Portal.Internal"


@dataclass(frozen=True)
class Principal:
    """Resultado de validar un token: de qué proveedor es la persona, o qué roles tiene la aplicación."""

    supplier_id: UUID | None
    roles: frozenset[str]


# Protocol define "qué debe saber hacer" un verificador sin decir cómo.
# Hoy hay uno de desarrollo; mañana se agrega uno de Entra sin cambiar el resto del código.
class TokenVerifier(Protocol):
    def verify(self, token: str) -> Principal | None: ...


class DevTokenVerifier:
    """Sustituto local de Entra. Formatos: 'dev:supplier:<uuid>' o 'dev:app:<rol>'."""

    def verify(self, token: str) -> Principal | None:
        parts = token.split(":")
        try:
            if parts[:2] == ["dev", "supplier"]:
                return Principal(UUID(parts[2]), frozenset())
            if parts[:2] == ["dev", "app"]:
                return Principal(None, frozenset({parts[2]}))
        except (IndexError, ValueError):
            return None
        return None


def _unauthorized() -> ProblemError:
    return ProblemError(401, "unauthorized", "No autenticado", "Inicia sesión para continuar.")


# Las funciones de abajo se usan con Depends(...) en los endpoints: FastAPI las ejecuta
# antes del endpoint y le entrega su resultado. Si lanzan error, el endpoint ni se ejecuta.
def current_principal(request: Request) -> Principal:
    # La cabecera debe verse así:  Authorization: Bearer <token>
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    principal = request.app.state.token_verifier.verify(token) if scheme.lower() == "bearer" else None
    if principal is None:
        raise _unauthorized()  # 401: no sabemos quién eres
    return principal


def supplier_actor(principal: Annotated[Principal, Depends(current_principal)]) -> Actor:
    """Para rutas de proveedores: exige que el token sea de un proveedor."""
    if principal.supplier_id is None:
        raise ProblemError(403, "forbidden", "Acceso denegado", "No tienes permiso para esta acción.")  # 403: sé quién eres, pero no puedes
    return Actor.supplier(principal.supplier_id)


def internal_actor(principal: Annotated[Principal, Depends(current_principal)]) -> Actor:
    """Para rutas internas: exige el rol Portal.Internal. Devuelve el actor "system"."""
    if INTERNAL_ROLE not in principal.roles:
        raise ProblemError(403, "forbidden", "Acceso denegado", "No tienes permiso para esta acción.")
    return Actor.system()
