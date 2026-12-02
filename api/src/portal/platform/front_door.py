import hmac

from fastapi import FastAPI, Request

from portal.platform.errors import problem_response

HEALTH_PATH = "/healthz"


def install_front_door_check(app: FastAPI, front_door_id: str) -> None:
    @app.middleware("http")
    async def require_front_door(request: Request, call_next):
        sent_id = request.headers.get("x-azure-fdid", "")
        if request.url.path != HEALTH_PATH and not hmac.compare_digest(sent_id, front_door_id):
            return problem_response(request, 403, "forbidden", "Acceso denegado", "La petición fue bloqueada.")
        return await call_next(request)
