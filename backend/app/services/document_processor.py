from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.chunking.page_chunker import chunk_pages
from app.core.config import Settings, get_settings
from app.parsers.base import NO_TEXT_MESSAGE, EmptyDocumentError
from app.parsers.registry import ParserRegistry, get_parser_registry

try:
    import chromadb
except ImportError:
    chromadb = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

logger = logging.getLogger(__name__)


def chunk_scope(owner_id: str, document_id: str | None = None) -> dict[str, Any]:
    """Build the Chroma metadata filter for one owner and optional document.

    Every read of the vector store must go through this helper. Filtering only
    by ``document_id`` would trust the caller to have already proven ownership,
    so an omitted or wrong check would expose another user's chunks.
    """
    if document_id is None:
        return {"owner_id": owner_id}
    return {"$and": [{"owner_id": owner_id}, {"document_id": document_id}]}


@dataclass(frozen=True)
class IndexResult:
    """What an indexing run produced, persisted on the document registry."""

    document_id: str
    page_count: int
    chunk_count: int


@dataclass(frozen=True)
class RetrievedChunk:
    """One vector hit with the metadata needed to build a citation.

    Retrieval used to return bare text, which made it impossible to tell the
    caller which document and page an excerpt came from (P2-04).
    """

    text: str
    metadata: dict[str, Any]
    distance: float | None = None


_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")
_ASCII_TERM_RE = re.compile(r"[a-z][a-z0-9_-]{1,}")
_NUMBER_TERM_RE = re.compile(r"\d+(?:\.\d+)?")
_CJK_BIGRAM_WEIGHT = 0.5


def extract_query_terms(query: str) -> list[tuple[str, float]]:
    """Split a query into weighted terms for the keyword fallback ranking.

    When no embedding backend is configured every vector is zero, so vector
    ranking is meaningless and the retrieval falls back to term overlap
    (KF-007). CJK runs of three or more characters also contribute character
    bigrams: users search with phrases and documents rarely repeat the exact
    phrase, but almost always contain its two-character pieces.
    """
    terms: list[tuple[str, float]] = []
    seen: set[str] = set()

    def add(term: str, weight: float) -> None:
        if term and term not in seen:
            seen.add(term)
            terms.append((term, weight))

    lowered = query.lower()
    for term in _ASCII_TERM_RE.findall(lowered):
        add(term, 1.0)
    for number in _NUMBER_TERM_RE.findall(query):
        add(number, 1.0)
    for run in _CJK_RUN_RE.findall(query):
        add(run, 1.0)
        if len(run) >= 3:
            for index in range(len(run) - 1):
                add(run[index : index + 2], _CJK_BIGRAM_WEIGHT)
    return terms


def keyword_score(text: str, terms: list[tuple[str, float]]) -> float:
    """Total weighted occurrence count of ``terms`` inside ``text``."""
    if not terms:
        return 0.0
    lowered = text.lower()
    return sum(weight * lowered.count(term) for term, weight in terms)


class DocumentProcessor:
    """Turn an uploaded file into searchable chunks and run vector queries.

    Parsing lives in ``app.parsers`` and chunking in ``app.chunking`` so both
    can be tested without ChromaDB or an embedding provider.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
        collection: Any | None = None,
        registry: ParserRegistry | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._collection = collection
        self._registry = registry
        self._openai_client: Any | None = None
        self._openai_initialized = False
        self._local_embedding_model: Any | None = None
        self._local_embedding_initialized = False

    @property
    def client(self) -> Any:
        if self._client is None:
            if chromadb is None:
                raise RuntimeError(
                    "ChromaDB is not installed. Install the backend runtime dependencies."
                )
            self._client = chromadb.PersistentClient(
                path=str(self.settings.chroma_dir),
                settings=chromadb.config.Settings(
                    anonymized_telemetry=self.settings.chroma_anonymized_telemetry
                ),
            )
        return self._client

    @property
    def collection(self) -> Any:
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self.settings.chroma_collection
            )
        return self._collection

    @property
    def parser_registry(self) -> ParserRegistry:
        if self._registry is None:
            self._registry = get_parser_registry()
        return self._registry

    @property
    def openai_client(self) -> Any | None:
        if not self._openai_initialized:
            self._openai_initialized = True
            api_key = self.settings.openai_api_key_value
            if api_key and OpenAI is not None:
                try:
                    self._openai_client = OpenAI(api_key=api_key)
                except Exception:
                    logger.exception("OpenAI client initialization failed")
                    self._openai_client = None
        return self._openai_client

    def _get_local_embedding_model(self) -> Any | None:
        if not self._local_embedding_initialized:
            self._local_embedding_initialized = True
            try:
                from sentence_transformers import (
                    SentenceTransformer,
                )
            except ImportError:
                logger.warning(
                    "sentence-transformers is not installed; embeddings will be zero-filled"
                )
                return None

            try:
                self._local_embedding_model = SentenceTransformer(
                    self.settings.local_embedding_model
                )
            except Exception:
                logger.exception("local embedding model initialization failed")
                self._local_embedding_model = None

        return self._local_embedding_model

    def get_embedding(self, text: str) -> list[float]:
        """Generate an embedding using OpenAI first and Sentence Transformers as fallback."""
        normalized_text = text.replace("\n", " ")

        if self.openai_client is not None:
            try:
                response = self.openai_client.embeddings.create(
                    model=self.settings.openai_embedding_model,
                    input=normalized_text,
                )
                return list(response.data[0].embedding)
            except Exception:
                logger.exception("OpenAI embedding failed; trying the local fallback")

        local_model = self._get_local_embedding_model()
        if local_model is not None:
            return list(local_model.encode(normalized_text).tolist())

        return [0.0] * self.settings.fallback_embedding_dim

    def process_document(self, file_path: Path, filename: str, *, owner_id: str) -> str:
        """Parse, chunk and index one upload, returning its new document id."""
        return self.index_document(
            file_path,
            filename,
            str(uuid.uuid4()),
            owner_id=owner_id,
        ).document_id

    def index_document(
        self,
        file_path: Path,
        filename: str,
        document_id: str,
        *,
        owner_id: str,
    ) -> IndexResult:
        """Parse, chunk and index one upload under a caller supplied id."""
        parser = self.parser_registry.resolve(filename)
        parsed = parser.parse(file_path)

        chunks = chunk_pages(
            parsed.pages,
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )
        if not chunks:
            raise EmptyDocumentError(NO_TEXT_MESSAGE)

        upload_date = datetime.now(UTC).isoformat()

        embeddings: list[list[float]] = []
        ids: list[str] = []
        metadatas: list[dict[str, Any]] = []
        documents: list[str] = []

        for chunk in chunks:
            metadata: dict[str, Any] = {
                "document_id": document_id,
                "owner_id": owner_id,
                "filename": filename,
                "chunk_index": chunk.chunk_index,
                "upload_date": upload_date,
            }
            # Word documents carry no pagination. Omitting the key keeps a
            # missing page distinguishable from a real page 1.
            if chunk.page_number is not None:
                metadata["page_number"] = chunk.page_number

            embeddings.append(self.get_embedding(chunk.text))
            ids.append(f"{document_id}_{chunk.chunk_index}")
            metadatas.append(metadata)
            documents.append(chunk.text)

        self.collection.add(
            embeddings=embeddings,
            ids=ids,
            metadatas=metadatas,
            documents=documents,
        )
        logger.info(
            "document indexed",
            extra={
                "document_id": document_id,
                "chunks": len(chunks),
                "pages": parsed.page_count,
                "page_numbers_known": parsed.has_page_numbers,
            },
        )
        return IndexResult(
            document_id=document_id,
            page_count=parsed.page_count,
            chunk_count=len(chunks),
        )

    def delete_document_chunks(self, document_id: str) -> None:
        """Remove every vector chunk that belongs to one document."""
        self.collection.delete(where={"document_id": document_id})

    def list_chunks(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
        limit: int = 10,
    ) -> list[RetrievedChunk]:
        """Return stored chunks scoped to one owner.

        Used when semantic search finds nothing usable: the caller still needs
        the document's opening content to answer broad questions.
        """
        results = self.collection.get(
            where=chunk_scope(owner_id, document_id),
            limit=limit,
            include=["documents", "metadatas"],
        )
        documents = results.get("documents") or []
        metadatas = results.get("metadatas") or []
        return [
            RetrievedChunk(text=text, metadata=dict(metadata or {}))
            for text, metadata in zip(documents, metadatas, strict=False)
            if text
        ]

    def get_chunk_count(self, *, owner_id: str, document_id: str | None = None) -> int:
        """Number of stored chunks for one owner (optionally one document)."""
        results = self.collection.get(where=chunk_scope(owner_id, document_id))
        return len(results.get("ids") or [])

    def get_all_chunks(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
    ) -> list[RetrievedChunk]:
        """Every stored chunk of one document, in document order.

        Full-document analysis reads this instead of a top-k search: a 28-page
        deck must reach the model as 28 chunks, not the 8 a ranked query
        returns. Order is (document_id, chunk_index) so the context follows
        the pages the reader would see.
        """
        results = self.collection.get(
            where=chunk_scope(owner_id, document_id),
            include=["documents", "metadatas"],
        )
        documents = results.get("documents") or []
        metadatas = results.get("metadatas") or []
        chunks: list[tuple[tuple[str, int], RetrievedChunk]] = []
        for text, metadata in zip(documents, metadatas, strict=False):
            if not text:
                continue
            metadata = dict(metadata or {})
            tie_break = (
                str(metadata.get("document_id") or ""),
                int(metadata.get("chunk_index") or 0),
            )
            chunks.append((tie_break, RetrievedChunk(text=text, metadata=metadata)))
        chunks.sort(key=lambda item: item[0])
        return [chunk for _, chunk in chunks]

    def search_documents(
        self,
        query: str,
        n_results: int | None = None,
        document_id: str | None = None,
        *,
        owner_id: str,
    ) -> list[RetrievedChunk]:
        """Search the vector collection and return chunks with their metadata.

        ``owner_id`` is mandatory so a future caller cannot silently search
        across tenants by forgetting the filter.
        """
        available = self.collection.count()
        if available == 0:
            return []

        requested = n_results or self.settings.default_search_results
        scope = chunk_scope(owner_id, document_id)
        query_embedding = self.get_embedding(query)
        if not any(query_embedding) or self._stored_embeddings_are_zero(scope):
            # No embedding backend configured (or the provider returned an
            # all-zero vector), or the stored chunks predate one and are all
            # zero-filled. Either way every stored distance is an exact 0 tie,
            # and Chroma returns ties in reverse insertion order — so a
            # 28-slide deck would only ever surface its last chunks (KF-007).
            # Rank by keyword overlap instead; ties keep document order so the
            # opening pages stay reachable.
            return self._keyword_search(query, scope, requested)

        query_params: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": min(requested, available),
            "where": scope,
            "include": ["documents", "metadatas", "distances"],
        }

        results = self.collection.query(**query_params)
        documents = results.get("documents") or [[]]
        metadatas = results.get("metadatas") or [[]]
        distances = results.get("distances") or [[]]
        if not documents[0]:
            return []

        hits: list[RetrievedChunk] = []
        for text, metadata, distance in zip(
            documents[0],
            metadatas[0],
            distances[0],
            strict=False,
        ):
            if not text:
                continue
            hits.append(
                RetrievedChunk(
                    text=text,
                    metadata=dict(metadata or {}),
                    distance=float(distance),
                )
            )
        return hits

    def _stored_embeddings_are_zero(self, scope: dict[str, Any]) -> bool:
        """Check whether the scoped chunks carry only zero-filled vectors.

        One sampled chunk is enough: the indexer wrote every chunk with the
        same backend, so a zero sample means the whole scope is unsearchable
        by vectors (KF-007). Unknown shapes (no embedding data) count as
        "usable" so callers keep the vector path.
        """
        sample = self.collection.get(where=scope, limit=1, include=["embeddings"])
        # ``sample or {}`` would raise on Chroma's numpy-backed results: the
        # truth value of the array is ambiguous, so test keys explicitly.
        embeddings = sample.get("embeddings") if isinstance(sample, dict) else None
        if embeddings is None or len(embeddings) == 0:
            return False
        try:
            return not any(embeddings[0])
        except (TypeError, ValueError):
            return False

    def _keyword_search(
        self,
        query: str,
        scope: dict[str, Any],
        limit: int,
    ) -> list[RetrievedChunk]:
        """Rank the scoped chunks by query-term overlap.

        ``distance`` stays ``None`` so the caller's distance threshold treats
        the whole ranked set as recall: relevance here is the ordering, not the
        absolute score.
        """
        results = self.collection.get(where=scope, include=["documents", "metadatas"])
        documents = results.get("documents") or []
        metadatas = results.get("metadatas") or []
        terms = extract_query_terms(query)

        scored: list[tuple[float, tuple[str, int], RetrievedChunk]] = []
        for text, metadata in zip(documents, metadatas, strict=False):
            if not text:
                continue
            metadata = dict(metadata or {})
            score = keyword_score(text, terms)
            tie_break = (
                str(metadata.get("document_id") or ""),
                int(metadata.get("chunk_index") or 0),
            )
            scored.append(
                (-score, tie_break, RetrievedChunk(text=text, metadata=metadata))
            )

        scored.sort(key=lambda item: (item[0], item[1]))
        return [item[2] for item in scored[: max(limit, 0)]]


@lru_cache
def get_document_processor() -> DocumentProcessor:
    return DocumentProcessor()
