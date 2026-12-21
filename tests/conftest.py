import base64
import hashlib
import io
import json
import os
import sys
import tarfile
from pathlib import Path

import httpx
import pytest

os.environ["GOOGLE_API_KEY"] = "not-a-real-key"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reviewer import github  # noqa: E402


class FakeGitHub:
    """Enough of GitHub's API to read one repo and open a pull request on it."""

    def __init__(self):
        self.private, self.can_push, self.fail_on_pull, self.limit_reached = False, True, False, False
        self.branches = {"main": {"README.md": "# Demo\n\nA demo.\n\n## Install\n\nRun it.\n"}}
        self.pulls, self.writes, self.commit = [], [], "abc"

    def file(self, branch, path):
        text = self.branches[branch].get(path)
        return text if text is None else {"encoding": "base64", "sha": hashlib.sha1(text.encode()).hexdigest(),
                                          "content": base64.b64encode(text.encode()).decode()}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/me/demo")
        if self.limit_reached and request.url.host == "api.github.com":
            return httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, json={"message": "limit"})
        body = json.loads(request.content) if request.content else {}
        if request.method != "GET":
            self.writes.append((request.method, path, body.get("branch") or body.get("ref") or body.get("head")))
        if path == "":
            return httpx.Response(200, json={
                "full_name": "me/demo", "private": self.private, "default_branch": "main", "size": 1, "description": None,
                "homepage": None, "topics": [], "language": None, "license": None, "permissions": {"push": self.can_push}})
        if request.url.host == "codeload.github.com":
            if self.private or not self.branches["main"]:
                return httpx.Response(404)
            packed = io.BytesIO()
            with tarfile.open(fileobj=packed, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": self.commit}) as tar:
                for name, text in self.branches["main"].items():
                    entry = tarfile.TarInfo(f"me-demo-abc/{name}")
                    data = text if isinstance(text, bytes) else text.encode()
                    entry.size = len(data)
                    tar.addfile(entry, io.BytesIO(data))
            return httpx.Response(200, content=packed.getvalue())
        if path == "/releases":
            return httpx.Response(200, json=[])
        if path.startswith("/contents/") and request.method == "GET":
            found = self.file(request.url.params["ref"], path.removeprefix("/contents/"))
            return httpx.Response(200, json=found) if found else httpx.Response(404, json={"message": "Not Found"})
        if path.startswith("/contents/") and request.method == "PUT":
            name, branch = path.removeprefix("/contents/"), body["branch"]
            self.branches[branch][name] = base64.b64decode(body["content"]).decode()
            return httpx.Response(200, json={})
        if path == "/git/ref/heads/main":
            return httpx.Response(200, json={"object": {"sha": "abc"}})
        if path == "/git/refs":
            self.branches[body["ref"].removeprefix("refs/heads/")] = dict(self.branches["main"])
            return httpx.Response(201, json={})
        if path.startswith("/git/refs/heads/") and request.method == "DELETE":
            del self.branches[path.removeprefix("/git/refs/heads/")]
            return httpx.Response(204)
        if path == "/pulls":
            if self.fail_on_pull:
                return httpx.Response(422, json={"message": "Validation Failed"})
            self.pulls.append(body)
            return httpx.Response(201, json={"html_url": "https://github.com/me/demo/pull/1"})
        return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def fake(monkeypatch):
    server = FakeGitHub()
    monkeypatch.setattr(github, "_last", {})
    monkeypatch.setattr(github, "_http", lambda signed_in=True: httpx.Client(
        base_url="https://api.github.com", transport=httpx.MockTransport(server)))
    monkeypatch.setenv("GITHUB_TOKEN", "fake")
    return server
