from __future__ import annotations

from uuid import uuid4

from app.libs.doc_models import ChunkDocument, ChunkMetadata, ParsedDocument
from app.modules.ingestion.interfaces.chunker import ChunkerAdapter


class LengthChunkerAdapter(ChunkerAdapter):
    async def chunk(
        self,
        parsed_document: ParsedDocument,
        config: dict[str, object],
    ) -> list[ChunkDocument]:
        chunk_size = int(config.get("chunk_size", 800))
        chunk_overlap = int(config.get("chunk_overlap", 120))
        chunks: list[ChunkDocument] = []
        ordinal = 0

        for block in parsed_document.blocks:
            text = block.text.strip()
            if not text:
                continue
            start = 0
            step = max(chunk_size - chunk_overlap, 1)
            while start < len(text):
                segment = text[start : start + chunk_size].strip()
                if not segment:
                    break
                ordinal += 1
                chunks.append(
                    ChunkDocument(
                        tenant_id=parsed_document.tenant_id,
                        kb_id=parsed_document.kb_id,
                        document_id=parsed_document.document_id,
                        chunk_id=str(uuid4()),
                        ordinal=ordinal,
                        text=segment,
                        metadata=ChunkMetadata(
                            source_uri=parsed_document.metadata.source_uri,
                            filename=parsed_document.metadata.filename,
                            page_number=block.page_number,
                            heading_path=block.heading_path,
                            attributes=block.attributes,
                        ),
                    )
                )
                start += step
        return chunks

