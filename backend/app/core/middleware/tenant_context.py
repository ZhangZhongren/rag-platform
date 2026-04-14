from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware

from app.core.context import RequestContext, get_request_context, set_request_context


class TenantContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        tenant_id = request.headers.get("X-Tenant-ID")
        current = get_request_context()
        set_request_context(
            RequestContext(
                request_id=current.request_id,
                tenant_id=tenant_id,
                user_id=current.user_id,
            )
        )
        return await call_next(request)

