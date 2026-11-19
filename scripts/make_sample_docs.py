"""Generate reproducible sample documents for the P0-08 main-chain check.

Both ingestion paths are exercised: a two-page PDF so page-level metadata can be
asserted, and a DOCX so the Word parser is covered. The output directory is
gitignored, which keeps binary fixtures out of the repository while still giving
reviewers a one-command way to reproduce the verification.

Usage:
    python scripts/make_sample_docs.py [--output-dir backend/samples]
"""

from __future__ import annotations

import argparse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = REPO_ROOT / "backend" / "samples"

# Facts are deliberately distinctive so retrieval results can be eyeballed.
PDF_PAGES = [
    (
        "KnowFlow AI Document Handling Policy\n"
        "\n"
        "Section 1. Scope\n"
        "This policy covers every document uploaded to the KnowFlow AI question "
        "answering service.\n"
        "\n"
        "Section 2. Retention\n"
        "Uploaded files are retained for 400 days. Vector chunks derived from an "
        "uploaded file are deleted together with the source document.\n"
        "\n"
        "Section 3. Upload limits\n"
        "The maximum upload size is 50 megabytes. Accepted suffixes are .pdf, "
        ".doc and .docx."
    ),
    (
        "KnowFlow AI Document Handling Policy (page 2)\n"
        "\n"
        "Section 4. Access control\n"
        "Only authenticated members of the document owner's team may query an "
        "indexed document. Anonymous requests are rejected with HTTP 401.\n"
        "\n"
        "Section 5. Incident contacts\n"
        "Report a suspected data leak to security@knowflow.example within 24 "
        "hours. The on-call rotation changes every Monday at 09:00 Asia/Shanghai."
    ),
]

DOCX_PARAGRAPHS = [
    "KnowFlow AI Release Checklist",
    "Every release must pass ruff, mypy, pytest, ESLint, the React test suite "
    "and a production frontend build before it is merged.",
    "The release owner records the verification output in CHANGELOG.md and "
    "updates the task status in DEVELOPMENT_PLAN.md.",
    "Rollback target: the previous semver tag. Database and vector store "
    "migrations must be reversible or explicitly flagged as breaking.",
]


def build_pdf(target: Path) -> Path:
    import fitz  # PyMuPDF

    document = fitz.open()
    for text in PDF_PAGES:
        page = document.new_page()
        page.insert_textbox(fitz.Rect(72, 72, 540, 720), text, fontsize=11)
    document.save(target)
    document.close()
    return target


def build_docx(target: Path) -> Path:
    import docx

    document = docx.Document()
    document.add_heading(DOCX_PARAGRAPHS[0], level=1)
    for paragraph in DOCX_PARAGRAPHS[1:]:
        document.add_paragraph(paragraph)
    document.save(target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for the generated sample documents.",
    )
    args = parser.parse_args()

    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    for created in (
        build_pdf(output_dir / "knowflow-policy.pdf"),
        build_docx(output_dir / "knowflow-release-checklist.docx"),
    ):
        print(f"created {created} ({created.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
