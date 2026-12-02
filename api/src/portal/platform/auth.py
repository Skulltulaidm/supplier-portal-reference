from dataclasses import dataclass
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends, Request

from portal.platform.actor import Actor
from portal.platform.errors import ProblemError

INTERNAL_ROLE = "Portal.Internal"


@dataclass(frozen=True)
class Principal:
    supplier_id: UUID | None
    roles: frozenset[str]


class TokenVerifier(Protocol):
    def verify(self, token: str) -> Principal | None: ...


class DevTokenVerifier:
    """Local stand-in for Entra: 'dev:supplier:<uuid>' or 'dev:app:<role>'."""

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


def current_principal(request: Request) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    principal = request.app.state.token_verifier.verify(token) if scheme.lower() == "bearer" else None
    if principal is None:
        raise _unauthorized()
    return principal


def supplier_actor(principal: Annotated[Principal, Depends(current_principal)]) -> Actor:
    if principal.supplier_id is None:
        raise ProblemError(403, "forbidden", "Acceso denegado", "No tienes permiso para esta acción.")
    return Actor.supplier(principal.supplier_id)


def internal_actor(principal: Annotated[Principal, Depends(current_principal)]) -> Actor:
    if INTERNAL_ROLE not in principal.roles:
        raise ProblemError(403, "forbidden", "Acceso denegado", "No tienes permiso para esta acción.")
    return Actor.system()
