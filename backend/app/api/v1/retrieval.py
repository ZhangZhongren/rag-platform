from fastapi import APIRouter, Depends

from app.api.deps import get_retrieval_service
from app.modules.retrieval.application.services import RetrievalApplicationService
from app.modules.retrieval.domain.models import RetrievalRequest, RetrievalResponse

router = APIRouter(tags=["retrieval"])


@router.get("/retrieval/ping")
async def retrieval_ping() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/retrieval/search", response_model=RetrievalResponse)
async def retrieve(
    request: RetrievalRequest,
    service: RetrievalApplicationService = Depends(get_retrieval_service),
) -> RetrievalResponse:
    return await service.retrieve(request)
