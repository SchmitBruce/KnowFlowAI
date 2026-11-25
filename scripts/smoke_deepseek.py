"""End-to-end check of the answer-generation path over real HTTP.

Starts a real uvicorn in a throwaway workspace, registers a user, uploads a
two-page PDF, then asks questions through both the batch and the SSE endpoints.
The provider key is read from the environment or backend/.env; without one the
run is skipped so this can sit in the repo without breaking offline machines.

Registry, uploads and Chroma are redirected under .pytest_tmp, so the developer
database is never touched.

Usage (from the repository root):

    ./.venv/Scripts/python.exe scripts/smoke_deepseek.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
WORK = ROOT / ".pytest_tmp" / "smoke_deepseek"

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("  ok   " if condition else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def make_pdf(path: Path) -> None:
    doc = pymupdf.open()
    for text in (
        "Quarterly Report: the Zephyr programme reached 4712 units shipped in Q3.",
        "Risk section: the Zephyr programme depends on a single supplier in Turin.",
    ):
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 540, 720), text, fontsize=11)
    doc.save(path)
    doc.close()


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
    """Return the first provider that has a key, or None when everything is offline."""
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


def main() -> int:
    provider = configured_provider()
    if provider is None:
        print(
            "no provider key configured "
            "(DEEPSEEK_API_KEY / GOOGLE_API_KEY / OPENAI_API_KEY); skipping"
        )
        return 0
    print(f"provider under test: {provider}")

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

    print(f"starting the API on {base}")
    server = launch(port, env)
    try:
        with httpx.Client(timeout=120.0) as client:
            if not wait_health(client, base):
                log = next(WORK.glob("server-*.log"), None)
                print("server did not become healthy")
                if log:
                    print(log.read_text(encoding="utf-8", errors="replace")[-2000:])
                return 1

            print("\n[1] auth + upload")
            password = "correct horse battery"
            created = client.post(
                f"{base}/api/auth/register",
                json={"email": "smoke@example.com", "password": password},
            )
            check("register", created.status_code in (200, 201), str(created.status_code))
            login = client.post(
                f"{base}/api/auth/login",
                json={"email": "smoke@example.com", "password": password},
            )
            check("login", login.status_code == 200, str(login.status_code))
            auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

            pdf = WORK / "q3.pdf"
            make_pdf(pdf)
            upload = client.post(
                f"{base}/api/documents/upload",
                headers=auth,
                files={"file": ("q3.pdf", pdf.read_bytes(), "application/pdf")},
            )
            check("upload returns 202", upload.status_code == 202, str(upload.status_code))
            document_id = upload.json()["document_id"]

            deadline = time.time() + 90
            status = "processing"
            while time.time() < deadline and status == "processing":
                time.sleep(0.5)
                detail = client.get(f"{base}/api/documents/{document_id}", headers=auth)
                status = detail.json()["status"]
            check("indexed to ready", status == "ready", status)
            check("chunks stored", detail.json().get("chunk_count", 0) > 0,
                  str(detail.json().get("chunk_count")))

            print("\n[2] batch answer")
            started = time.time()
            answer = client.post(
                f"{base}/api/chat/",
                headers=auth,
                json={
                    "message": "How many Zephyr units shipped in Q3?",
                    "document_id": document_id,
                },
            )
            elapsed = time.time() - started
            check("chat returns 200", answer.status_code == 200, str(answer.status_code))
            body = answer.json()
            text = body.get("response", "")
            print(f"       {elapsed:.2f}s | {text[:160]}")
            check("not the offline fallback", not text.startswith("Offline Mode"), text[:40])
            check("mentions the figure", "4712" in text)
            sources = body.get("sources", [])
            cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text)})
            check("cites at least one excerpt", bool(cited), str(cited))
            check(
                "every citation index is in range",
                bool(cited) and all(1 <= n <= len(sources) for n in cited),
                f"cited={cited} sources={len(sources)}",
            )
            check(
                "the cited excerpt holds the figure",
                any("4712" in sources[n - 1]["text_snippet"] for n in cited if n <= len(sources)),
                str([s["text_snippet"][:40] for s in sources]),
            )
            check("sources returned", len(sources) >= 1, str(len(sources)))
            conversation_id = body.get("conversation_id")

            print("\n[3] SSE stream")
            events: list[str] = []
            deltas: list[str] = []
            first_token_at = None
            started = time.time()
            with client.stream(
                "POST",
                f"{base}/api/chat/stream",
                headers=auth,
                json={
                    "message": "Which supplier does the programme depend on?",
                    "document_id": document_id,
                    "conversation_id": conversation_id,
                },
            ) as stream:
                check("stream returns 200", stream.status_code == 200, str(stream.status_code))
                for line in stream.iter_lines():
                    if line.startswith("event:"):
                        events.append(line.split(":", 1)[1].strip())
                    elif line.startswith("data:"):
                        try:
                            data = json.loads(line.split(":", 1)[1].strip())
                        except json.JSONDecodeError:
                            continue
                        chunk = data.get("text")
                        if chunk:
                            if first_token_at is None:
                                first_token_at = time.time() - started
                            deltas.append(chunk)
            streamed = "".join(deltas)
            print(f"       first token {first_token_at or -1:.2f}s | {streamed[:160]}")
            check("start event", bool(events) and events[0] == "start", str(events[:3]))
            check("sources event", "sources" in events)
            check("token deltas", len(deltas) > 1, str(len(deltas)))
            check("close event last", bool(events) and events[-1] == "close", str(events[-2:]))
            check("no error event", "error" not in events)
            check("mentions the supplier", "Turin" in streamed)
            check("streamed answer cites", "[1]" in streamed)

            print("\n[4] follow-up keeps history")
            follow = client.post(
                f"{base}/api/chat/",
                headers=auth,
                json={
                    "message": "And in one word, was that a risk?",
                    "conversation_id": conversation_id,
                },
            )
            check("follow-up 200", follow.status_code == 200, str(follow.status_code))
            history = client.get(f"{base}/api/chat/{conversation_id}", headers=auth).json()
            roles = [message["role"] for message in history.get("messages", [])]
            # Two turns came from steps 2-3 on this conversation, plus this one.
            check("history has 3 user turns", roles.count("user") == 3, str(roles))
            check("history alternates roles", roles == ["user", "assistant"] * 3, str(roles))
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("failed:", FAIL)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
