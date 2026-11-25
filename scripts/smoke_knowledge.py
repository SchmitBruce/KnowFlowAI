"""End-to-end check of the knowledge-base management and quiz features.

Starts a real uvicorn in a throwaway workspace, registers a user, uploads a
multi-page DOCX (tables + explicit page breaks) and a PPTX, then exercises the
management endpoints (stats, preview) and quiz generation. Quiz questions come
from the configured provider; without any key the extractive fallback answers,
so this script can sit in the repo without breaking offline machines.

Registry, uploads and Chroma are redirected under .pytest_tmp, so the developer
database is never touched.

Usage (from the repository root):

    ./.venv/Scripts/python.exe scripts/smoke_knowledge.py
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
WORK = ROOT / ".pytest_tmp" / "smoke_knowledge"

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("  ok   " if condition else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def make_docx(path: Path) -> None:
    """A three-logical-page Word document whose second page is a table."""
    import docx

    document = docx.Document()
    document.add_paragraph("第一章 总则")
    document.add_paragraph("知识库数据留存期为七年，到期后自动删除。")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "条款"
    table.cell(0, 1).text = "说明"
    table.cell(1, 0).text = "A-1"
    table.cell(1, 1).text = "审计日志必须留存至少三年"
    document.add_page_break()
    document.add_paragraph("第二章 审计要求")
    document.add_paragraph("审计日志统一写入审计平台，每季度复核一次。")
    document.add_page_break()
    document.add_paragraph("第三章 附则")
    document.add_paragraph("本规范自发布之日起施行。")
    document.save(path)


def make_pptx(path: Path) -> None:
    import pptx
    from pptx.util import Inches

    presentation = pptx.Presentation()
    for lines in (
        ("季度回顾", "Zephyr 项目在 Q3 交付了 4712 台设备"),
        ("风险提示", "单一供应商位于都灵，存在断供风险"),
    ):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        frame = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(4)).text_frame
        frame.text = lines[0]
        frame.add_paragraph().text = lines[1]
    presentation.save(path)


def wait_health(client: httpx.Client, base: str, timeout: float = 90.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if client.get(f"{base}/api/health", timeout=2).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    return False


def launch(port: int, env: dict[str, str]) -> subprocess.Popen[bytes]:
    log = (WORK / f"server-{port}.log").open("wb")
    return subprocess.Popen(
        [str(PYTHON), "-m", "app.main"],
        cwd=str(BACKEND),
        env={**env, "HOST": "127.0.0.1", "PORT": str(port),
             "UVICORN_LOOP": "asyncio:SelectorEventLoop"},
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def configured_provider() -> str | None:
    sys.path.insert(0, str(BACKEND))
    from app.core.config import Settings

    settings = Settings()
    if settings.deepseek_api_key_value:
        return "deepseek"
    if settings.google_api_key_value:
        return "gemini"
    if settings.openai_api_key_value:
        return "openai"
    return None


def wait_ready(client: httpx.Client, base: str, auth: dict, document_id: str) -> str:
    deadline = time.time() + 120
    status = "processing"
    while time.time() < deadline and status == "processing":
        time.sleep(0.5)
        detail = client.get(f"{base}/api/documents/{document_id}", headers=auth)
        status = detail.json()["status"]
    return status


def main() -> int:
    provider = configured_provider()
    print(f"provider under test: {provider or '(none, quiz falls back offline)'}")

    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    for sub in ("uploads", "chroma", "data"):
        (WORK / sub).mkdir(parents=True, exist_ok=True)

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "JWT_SECRET_KEY": "smoke-test-secret-key-at-least-32-characters",
        "ENVIRONMENT": "test",
        "UPLOAD_DIR": str(WORK / "uploads"),
        "CHROMA_DIR": str(WORK / "chroma"),
        "DATABASE_PATH": str(WORK / "data" / "smoke.db"),
        "INDEX_WORKERS": "1",
        "LOG_LEVEL": "WARNING",
        "PYTHONPATH": str(BACKEND),
    }

    server = launch(port, env)
    try:
        with httpx.Client(timeout=180.0) as client:
            if not wait_health(client, base):
                log = next(WORK.glob("server-*.log"), None)
                print("server did not become healthy")
                if log:
                    print(log.read_text(encoding="utf-8", errors="replace")[-2000:])
                return 1

            print("\n[1] auth + uploads")
            password = "correct horse battery"
            client.post(
                f"{base}/api/auth/register",
                json={"email": "smoke@example.com", "password": password},
            )
            login = client.post(
                f"{base}/api/auth/login",
                json={"email": "smoke@example.com", "password": password},
            )
            check("login", login.status_code == 200, str(login.status_code))
            auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

            docx_path = WORK / "handbook.docx"
            make_docx(docx_path)
            pptx_path = WORK / "deck.pptx"
            make_pptx(pptx_path)

            uploads = {}
            for name, path, mime in (
                ("handbook.docx", docx_path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                ("deck.pptx", pptx_path, "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
            ):
                response = client.post(
                    f"{base}/api/documents/upload",
                    headers=auth,
                    files={"file": (name, path.read_bytes(), mime)},
                )
                check(f"upload {name} returns 202", response.status_code == 202,
                      str(response.status_code))
                uploads[name] = response.json().get("document_id")

            statuses = {
                name: wait_ready(client, base, auth, document_id)
                for name, document_id in uploads.items()
            }
            check("docx indexed to ready", statuses["handbook.docx"] == "ready",
                  statuses["handbook.docx"])
            check("pptx indexed to ready", statuses["deck.pptx"] == "ready",
                  statuses["deck.pptx"])

            print("\n[2] management endpoints")
            listing = client.get(
                f"{base}/api/documents", headers=auth, params={"q": "handbook"}
            )
            check(
                "filename search finds the docx",
                listing.status_code == 200 and listing.json()["total"] == 1,
                str(listing.json().get("total")),
            )
            by_type = client.get(
                f"{base}/api/documents", headers=auth, params={"file_type": "pptx"}
            )
            check(
                "type filter finds the pptx",
                by_type.status_code == 200 and by_type.json()["total"] == 1,
                str(by_type.json().get("total")),
            )

            stats = client.get(f"{base}/api/documents/stats", headers=auth)
            body = stats.json()
            check("stats total", body.get("total") == 2, str(body))
            check("stats pages >= 5", body.get("total_pages", 0) >= 5,
                  str(body.get("total_pages")))
            check("stats by_type", body.get("by_type") == {"docx": 1, "pptx": 1},
                  str(body.get("by_type")))

            preview = client.get(
                f"{base}/api/documents/{uploads['handbook.docx']}/preview", headers=auth
            )
            preview_body = preview.json()
            preview_text = "\n".join(page["text"] for page in preview_body.get("pages", []))
            check("preview returns 200", preview.status_code == 200, str(preview.status_code))
            check("preview keeps all three pages", preview_body.get("page_count") == 3,
                  str(preview_body.get("page_count")))
            check("preview keeps the table", "审计日志必须留存至少三年" in preview_text)
            check("preview pages are numbered",
                  [page["page_number"] for page in preview_body.get("pages", [])] == [1, 2, 3])

            pptx_preview = client.get(
                f"{base}/api/documents/{uploads['deck.pptx']}/preview", headers=auth
            ).json()
            pptx_text = "\n".join(page["text"] for page in pptx_preview.get("pages", []))
            check("pptx preview keeps both slides", "4712" in pptx_text and "都灵" in pptx_text)
            check("pptx slide numbers",
                  [page["page_number"] for page in pptx_preview.get("pages", [])] == [1, 2])

            print("\n[3] quiz generation")
            started = time.time()
            quiz = client.post(
                f"{base}/api/quiz/generate",
                headers=auth,
                json={"count": 3, "difficulty": "medium"},
            )
            elapsed = time.time() - started
            check("quiz returns 200", quiz.status_code == 200, str(quiz.status_code))
            quiz_body = quiz.json()
            questions = quiz_body.get("questions", [])
            print(f"       {elapsed:.2f}s | generated_by={quiz_body.get('generated_by')}")
            for question in questions:
                print(f"       Q: {question['question']} -> {question['options'][question['answer_index']]}")
            check("quiz has questions", len(questions) == 3, str(len(questions)))
            check(
                "every question has four distinct options",
                all(
                    len(q["options"]) == 4 and len(set(q["options"])) == 4
                    for q in questions
                ),
            )
            check(
                "answer index inside range",
                all(0 <= q["answer_index"] < 4 for q in questions),
            )
            if provider:
                check("questions come from the LLM", quiz_body.get("generated_by") == "llm")
                check("questions are in Chinese",
                      all(re.search(r"[\u4e00-\u9fff]", q["question"]) for q in questions))
            else:
                check("fallback quiz is labelled", quiz_body.get("generated_by") == "fallback")

            print("\n[4] cleanup")
            deleted = client.delete(
                f"{base}/api/documents/{uploads['deck.pptx']}", headers=auth
            )
            check("delete returns 204", deleted.status_code == 204, str(deleted.status_code))
            stats_after = client.get(f"{base}/api/documents/stats", headers=auth).json()
            check("stats drop to 1", stats_after.get("total") == 1, str(stats_after.get("total")))

        summary = f"\n{len(PASS)} passed, {len(FAIL)} failed"
        print(summary)
        return 0 if not FAIL else 1
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    sys.exit(main())
