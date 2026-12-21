"""The website: python app.py, then open http://localhost:8000

The browser sends a repo or a request, and gets one JSON object per line back: the steps as they happen, then the
result. Everything runs through the same agents as the chat page. Nothing is stored: to draft a change, the browser
sends the suggestion back. On your own computer you can also open pull requests. The public site can't.
"""
import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from google.adk.events import Event  # noqa: E402
from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from reviewer import agent as agents, github  # noqa: E402

PUBLIC = bool(os.environ.get("VERCEL"))
PORT = int(os.environ.get("PORT", 8000))
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
SECURITY = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

MOST, MINUTES = 10, 10  # requests per visitor of the public site
_recent: dict[str, list[float]] = {}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
runner = InMemoryRunner(app=agents.app)


def _too_many(visitor: str) -> bool:
    # shortcut: each running copy of the site counts on its own. A Vercel firewall rule counts over all of them.
    now = time.monotonic()
    if len(_recent) > 10_000:
        _recent.clear()
    times = _recent[visitor] = [t for t in _recent.get(visitor, []) if now - t < MINUTES * 60]
    times.append(now)
    return len(times) > MOST


@app.middleware("http")
async def only_from_this_site(request: Request, call_next):
    """Other websites must not be able to use this server from a visitor's browser, least of all to approve."""
    host, origin = request.headers.get("host"), request.headers.get("origin")
    if (not PUBLIC and host not in HOSTS) or (origin and urlsplit(origin).netloc != host):
        return JSONResponse({"error": "Not allowed."}, status_code=403)
    if PUBLIC and request.method == "POST" and _too_many(request.headers.get("x-real-ip", "")):  # Vercel sets this address
        return JSONResponse({"error": "Too many requests."}, status_code=429)
    response = await call_next(request)
    response.headers.update({"Content-Security-Policy": SECURITY, "X-Content-Type-Options": "nosniff",
                             "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache"})
    return response


class Repo(BaseModel):
    repo: str = Field(max_length=300)


class Suggestion(BaseModel):
    title: str = Field(max_length=300)
    problem: str = Field(max_length=1500)
    change: str = Field(max_length=1500)
    seen: str = Field(max_length=1500)


class Said(BaseModel):
    who: Literal["user", "editor"]
    said: str = Field(max_length=6000)


class Ask(BaseModel):
    repo: str = Field(pattern=r"^[\w-]+/[\w.-]+$", max_length=200)
    commit: str = Field(pattern="^[0-9a-f]{40}$")
    suggestion: Suggestion
    talk: list[Said] = Field(default=[], max_length=10)
    text: str = Field(min_length=1, max_length=2000)


class Approval(BaseModel):
    chat: uuid.UUID
    draft: str = Field(pattern="^[0-9a-f]{8}$")


def _line(**data) -> str:
    return json.dumps(data, ensure_ascii=False) + "\n"


def _step(name: str, result: dict) -> str | None:
    """What just happened, in words, from the material that was handed to an agent."""
    if name == "read_repo":
        failed = sum(not c["ok"] for c in result["checks"])
        return f"Read {result['file_count']} files and ran {len(result['checks'])} checks, {failed} failed. Reading the README"
    if name == "read_code":
        return f"Reading {len(result['files'])} code files"
    if name == "reported_problems":
        n = len(result["problems"])
        return f"Taking a second look at {n} possible problem{'s' if n > 1 else ''}"
    if name == "statements":
        return "Checking the facts behind them"
    return {"change_request": "Writing the change", "lines_to_check": "Checking every added line against the repo"}.get(name)


def _content(text: str, role: str = "user") -> types.Content:
    return types.Content(role=role, parts=[types.Part(text=text)])


async def _new_chat(state: dict | None = None):
    return await runner.session_service.create_session(app_name=agents.app.name, user_id="web", session_id=str(uuid.uuid4()),
                                                       state=state)


async def _run(chat: str, text: str, said: list[str]):
    """Yield a JSON line for each step, and add what the agents say to `said`."""
    async for e in runner.run_async(user_id="web", session_id=chat, new_message=_content(text)):
        for part in (e.content.parts or []) if e.content else []:
            if part.function_response and (step := _step(part.function_response.name, part.function_response.response)):
                yield _line(step=step)
            elif part.text and e.is_final_response():
                said.append(part.text)


async def _chat(chat: str):
    return await runner.session_service.get_session(app_name=agents.app.name, user_id="web", session_id=chat)


async def _forget(chat: str):
    await runner.session_service.delete_session(app_name=agents.app.name, user_id="web", session_id=chat)


def _stream(lines) -> StreamingResponse:
    async def safely():
        try:
            async for line in lines:
                yield line
        except Exception:
            logging.getLogger("uvicorn.error").exception("A request failed")
            yield _line(error="Something went wrong here. Please try again.")
    return StreamingResponse(safely(), media_type="application/x-ndjson")


@app.post("/api/review")
async def review(body: Repo):
    async def lines():
        repo = github.find_repo(body.repo.strip())
        if not repo:
            yield _line(error="That doesn't look like a GitHub repo. Use a link such as https://github.com/owner/name.")
            return
        yield _line(step=f"Downloading {repo}")
        chat, said = (await _new_chat()).id, []
        async for line in _run(chat, f"review {repo}", said):
            yield line
        result = (await _chat(chat)).state.get("review")
        await _forget(chat)
        if result:
            yield _line(review=result)
        else:
            yield _line(error=" ".join(said) or "The review did not finish. Please try again.")
    return _stream(lines())


@app.post("/api/draft")
async def draft(body: Ask):
    async def lines():
        try:
            report = github.read_repo(body.repo, body.commit)
        except github.GitHubError as error:
            yield _line(error=str(error))
            return
        # editor_asked sends whatever the visitor writes straight to the editor.
        session = await _new_chat({"report": report, "editor_asked": True, "review": {
            "repo": report["repo"], "commit": body.commit, "suggestions": [body.suggestion.model_dump()]}})
        for turn in body.talk:
            mine = turn.who == "user"
            await runner.session_service.append_event(session, Event(
                author="user" if mine else agents.editor.name, content=_content(turn.said, "user" if mine else "model")))
        said = []
        async for line in _run(session.id, body.text, said):
            yield line
        state = (await _chat(session.id)).state
        made = state.get("draft")
        can_open = bool(made) and not PUBLIC and bool(os.environ.get("GITHUB_TOKEN"))
        if not can_open:
            await _forget(session.id)
        if made:
            yield _line(draft={k: made[k] for k in ("id", "title", "reason", "diff")} | state["draft_check"],
                        chat=session.id if can_open else None)
        else:
            yield _line(said="\n\n".join(said) or "Nothing was drafted. Please try again.")
    return _stream(lines())


if not PUBLIC:
    @app.post("/api/approve")
    async def approve(body: Approval):
        async def lines():
            chat, said = str(body.chat), []
            if not await _chat(chat):
                yield _line(error="This draft is no longer open. Please draft it again.")
                return
            async for line in _run(chat, f"approve {body.draft}", said):
                yield line
            answer = " ".join(said)
            if answer.startswith("Opened"):
                yield _line(opened=answer[answer.index("https://"):])
            else:
                yield _line(error=answer)
        return _stream(lines())


@app.get("/")
def page():
    return FileResponse(ROOT / "web" / "index.html")


app.mount("/", StaticFiles(directory=ROOT / "web"))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=PORT)
