from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

try:
    import chromadb
except ImportError:
    chromadb = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

logger = logging.getLogger(__name__)


class DocumentProcessor:
    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
        collection: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._collection = collection
        self._openai_client: Any | None = None
        self._openai_initialized = False
        self._local_embedding_model: Any | None = None
        self._local_embedding_initialized = False
        self._document_pages: dict[str, list[tuple[int, str]]] = {}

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

    def extract_text_from_pdf(self, file_path: Path) -> tuple[str, list[tuple[int, str]]]:
        """Extract text and page-level segments from a PDF."""
        full_text = ""
        pages_data: list[tuple[int, str]] = []

        if fitz is not None:
            try:
                with fitz.open(file_path) as document:
                    for page_num, page in enumerate(document, start=1):
                        page_text = page.get_text("text")
                        if not page_text.strip():
                            continue

                        lines = page_text.split("\n")
                        lines = [
                            line
                            for line in lines
                            if not (line.strip().isdigit() and len(line.strip()) < 4)
                        ]
                        cleaned_page_text = "\n".join(lines)
                        full_text += cleaned_page_text + "\n\n"
                        pages_data.append((page_num, cleaned_page_text))
                return full_text, pages_data
            except Exception:
                logger.exception(
                    "PyMuPDF extraction failed; trying PyPDF2",
                    extra={"path": str(file_path)},
                )

        if PyPDF2 is not None:
            with file_path.open("rb") as file:
                reader = PyPDF2.PdfReader(file)
                for page_number, page in enumerate(reader.pages, start=1):
                    page_text = page.extract_text() or ""
                    full_text += page_text + "\n"
                    pages_data.append((page_number, page_text))
            return full_text, pages_data

        raise RuntimeError("No PDF extraction library is available.")

    def extract_text_from_docx(self, file_path: Path) -> str:
        try:
            import docx
        except ImportError as exc:
            raise RuntimeError("python-docx is required to process DOCX files.") from exc

        document = docx.Document(file_path)
        return "\n".join(paragraph.text for paragraph in document.paragraphs)

    def recursive_chunk_text(
        self,
        text: str,
        chunk_size: int | None = None,
        overlap: int | None = None,
    ) -> list[str]:
        """Split text using paragraph, sentence, and hard-boundary fallbacks."""
        effective_chunk_size = chunk_size or self.settings.chunk_size
        effective_overlap = self.settings.chunk_overlap if overlap is None else overlap

        if len(text) <= effective_chunk_size:
            return [text]

        parts = text.split("\n\n")
        chunks: list[str] = []
        current_chunk = ""

        for part in parts:
            if len(current_chunk) + len(part) + 2 > effective_chunk_size:
                if current_chunk:
                    chunks.append(current_chunk)
                    overlap_text = (
                        current_chunk[-effective_overlap:]
                        if effective_overlap < len(current_chunk)
                        else current_chunk
                    )
                    current_chunk = overlap_text + "\n\n" + part
                else:
                    current_chunk = part
            elif current_chunk:
                current_chunk += "\n\n" + part
            else:
                current_chunk = part

            if len(current_chunk) > effective_chunk_size:
                sentences = re.split(r"(?<=[.!?])\s+", current_chunk)
                temp_chunk = ""
                for sentence in sentences:
                    if len(temp_chunk) + len(sentence) > effective_chunk_size:
                        if temp_chunk:
                            chunks.append(temp_chunk)
                            temp_chunk = sentence
                        else:
                            chunks.append(sentence[:effective_chunk_size])
                            temp_chunk = sentence[effective_chunk_size:]
                    else:
                        temp_chunk += " " + sentence
                current_chunk = temp_chunk

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    def _page_number_for_chunk(
        self,
        chunk: str,
        pages_data: list[tuple[int, str]] | None,
    ) -> int:
        page_number = 1
        snippet = chunk[:50].strip()
        if not pages_data or not snippet:
            return page_number

        for candidate_page, page_text in pages_data:
            if snippet in page_text:
                return candidate_page
        return page_number

    def process_document(self, file_path: Path, filename: str) -> str:
        document_id = str(uuid.uuid4())
        pages_data: list[tuple[int, str]] | None = None
        text = ""

        suffix = Path(filename).suffix.lower()
        if suffix == ".pdf":
            text, pages_data = self.extract_text_from_pdf(file_path)
        elif suffix in {".doc", ".docx"}:
            text = self.extract_text_from_docx(file_path)
            pages_data = [(1, text)]

        if not text.strip():
            raise ValueError("The uploaded document contains no extractable text.")

        self._document_pages[document_id] = pages_data or []
        chunks = self.recursive_chunk_text(text)
        upload_date = datetime.now(UTC).isoformat()

        embeddings: list[list[float]] = []
        ids: list[str] = []
        metadatas: list[dict[str, Any]] = []
        documents: list[str] = []

        for index, chunk in enumerate(chunks):
            embeddings.append(self.get_embedding(chunk))
            ids.append(f"{document_id}_{index}")
            metadatas.append(
                {
                    "document_id": document_id,
                    "filename": filename,
                    "chunk_index": index,
                    "page_number": self._page_number_for_chunk(chunk, pages_data),
                    "upload_date": upload_date,
                }
            )
            documents.append(chunk)

        self.collection.add(
            embeddings=embeddings,
            ids=ids,
            metadatas=metadatas,
            documents=documents,
        )
        return document_id

    def search_documents(
        self,
        query: str,
        n_results: int | None = None,
        document_id: str | None = None,
    ) -> list[tuple[str, float]]:
        """Search the vector collection and return text-distance pairs."""
        result_count = n_results or self.settings.default_search_results
        query_params: dict[str, Any] = {
            "query_embeddings": [self.get_embedding(query)],
            "n_results": result_count,
        }
        if document_id:
            query_params["where"] = {"document_id": document_id}

        results = self.collection.query(**query_params)
        documents = results.get("documents") or [[]]
        distances = results.get("distances") or [[0.0] * len(documents[0])]
        return list(zip(documents[0], distances[0], strict=False))


@lru_cache
def get_document_processor() -> DocumentProcessor:
    return DocumentProcessor()
