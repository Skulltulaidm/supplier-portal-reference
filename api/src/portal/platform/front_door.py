"""Comprobación de que la petición pasó por Azure Front Door.

Front Door (con el WAF) es la única puerta pública. Agrega a cada petición la cabecera
X-Azure-FDID con el identificador de NUESTRO Front Door. Si la API recibe una petición sin
esa cabecera, alguien intentó llegar directo al servidor saltándose el WAF.
"""

import hmac

from fastapi import FastAPI, Request

from portal.platform.errors import problem_response

# Azure revisa la salud de la API desde dentro, sin pasar por Front Door: esta ruta se exceptúa.
HEALTH_PATH = "/healthz"


def install_front_door_check(app: FastAPI, front_door_id: str) -> None:
    # Un middleware se ejecuta en TODAS las peticiones, antes de llegar a cualquier endpoint.
    @app.middleware("http")
    async def require_front_door(request: Request, call_next):
        sent_id = request.headers.get("x-azure-fdid", "")
        # compare_digest compara en tiempo constante: evita que un atacante adivine el valor
        # midiendo cuánto tarda la respuesta.
        if request.url.path != HEALTH_PATH and not hmac.compare_digest(sent_id, front_door_id):
            return problem_response(request, 403, "forbidden", "Acceso denegado", "La petición fue bloqueada.")
        return await call_next(request)
