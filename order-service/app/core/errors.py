from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def unauthorized() -> HTTPException:
    return HTTPException(401, "Sesión ausente o inválida", headers={"WWW-Authenticate": "Bearer"})


async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    # Pydantic includes the rejected input, which can contain credentials.
    details = [
        {"field": ".".join(map(str, item["loc"])), "message": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse({"detail": details}, 422)
