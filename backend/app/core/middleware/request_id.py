from __future__ import annotations

from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware

from app.core.context import RequestContext, set_request_context


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid4()))
        set_request_context(RequestContext(request_id=request_id))
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

