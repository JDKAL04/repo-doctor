"""Read a public GitHub repo, prepare changes to it, and open an approved change as a pull request."""
import base64
import difflib
import hashlib
import io
import os
import re
import tarfile
from urllib.parse import quote, unquote

import httpx

from .checks import hide_secrets, main_language, repo_checks

README_LIMIT = 16_000
FILE_LIMIT = 3_000
DOWNLOAD_LIMIT = 60_000_000   # bytes of the compressed repo
UNPACKED_LIMIT = 400_000_000
TEXT_LIMIT = 300_000          # bytes of one file; bigger ones are data, not something to read
MANIFESTS = ("package.json", "pyproject.toml", "requirements.txt", "setup.py", "Cargo.toml", "go.mod", "pom.xml")


class GitHubError(Exception):
    """A problem the user can be told about in these words."""


class LimitReached(GitHubError):
    """GitHub's limit on requests an hour is used up."""


def _http(signed_in: bool = True) -> httpx.Client:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "repo-reviewer"}
    if signed_in and (token := os.environ.get("GITHUB_TOKEN")):
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(base_url="https://api.github.com", headers=headers, timeout=30, follow_redirects=True)


def _call(http: httpx.Client, method: str, path: str, missing_ok=False, **kwargs):
    try:
        reply = http.request(method, path, **kwargs)
    except httpx.HTTPError as error:
        raise GitHubError(f"Could not reach GitHub ({type(error).__name__}).") from error
    if reply.status_code == 404 and missing_ok:
        return None
    if reply.status_code == 401:
        raise GitHubError("GitHub did not accept the GITHUB_TOKEN. It may be wrong or out of date.")
    if reply.status_code in (403, 429) and reply.headers.get("x-ratelimit-remaining") == "0":
        raise LimitReached("GitHub's hourly limit is used up. Set GITHUB_TOKEN for a higher limit, or try later.")
    if reply.is_error:
        try:
            message = reply.json().get("message", "")
        except ValueError:
            message = ""
        raise GitHubError(f"GitHub answered {reply.status_code} {message}".strip() + ".")
    return reply.json() if reply.content else None


def find_repo(text: str) -> str | None:
    """'owner/name' from a GitHub link, or from a message that is just owner/name."""
    found = (re.search(r"github\.com/([\w-]+)/([\w.-]+)", text)
             or re.search(r"(?:^|\s)([\w-]+)/([\w.-]+)(?=\s|$)", text))
    return f"{found[1]}/{found[2].rstrip('.').removesuffix('.git')}" if found else None


def _public_repo(http: httpx.Client, repo: str) -> dict:
    info = _call(http, "GET", f"/repos/{repo}", missing_ok=True)
    if info is None:
        raise GitHubError(f"{repo} was not found, or it is private.")
    if info["private"]:  # its contents would be sent to the AI model
        raise GitHubError(f"{repo} is private. Only public repos are reviewed.")
    return info


def _file(http: httpx.Client, repo: str, path: str, ref: str) -> dict | None:
    """{'text', 'sha'} for a text file, or None if there isn't one."""
    data = _call(http, "GET", f"/repos/{repo}/contents/{quote(path)}", missing_ok=True, params={"ref": ref})
    if not isinstance(data, dict) or data.get("encoding") != "base64":
        return None
    return {"text": base64.b64decode(data["content"]).decode("utf-8", "replace"), "sha": data["sha"]}


_last: dict = {}  # the most recently downloaded repo, so a draft right after a review doesn't download it again


def files_at(repo: str, commit: str) -> dict:
    """{'commit', 'paths': every file, 'texts': {path: text}} of a public repo, never written to disk."""
    if _last.get("repo") != repo or _last.get("commit") != commit:
        _download(repo, commit)
    return dict(_last)


def _download(repo: str, commit: str) -> None:
    """Get the whole repo in one request, without a token: that works for public repos only, and has no hourly limit."""
    packed = bytearray()
    try:
        with _http(signed_in=False) as http, http.stream("GET", f"https://codeload.github.com/{repo}/tar.gz/{commit}") as reply:
            if reply.status_code == 404:
                raise GitHubError(f"{repo} was not found, it is private, or it has no files yet.")
            if reply.is_error:
                raise GitHubError(f"GitHub answered {reply.status_code} when downloading {repo}.")
            for part in reply.iter_bytes():
                packed += part
                if len(packed) > DOWNLOAD_LIMIT:
                    raise GitHubError(f"{repo} is too big to review (over {DOWNLOAD_LIMIT // 1_000_000} MB).")
    except httpx.HTTPError as error:
        raise GitHubError(f"Could not download {repo} ({type(error).__name__}).") from error
    paths, texts, unpacked = [], {}, 0
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r|gz") as tar:
        for entry in tar:
            unpacked += entry.size
            if unpacked > UNPACKED_LIMIT:
                raise GitHubError(f"{repo} is too big to review.")
            path = entry.name.partition("/")[2]  # GitHub puts everything in one top folder
            if not path or entry.isdir():
                continue
            paths.append(path)
            if entry.isfile() and entry.size <= TEXT_LIMIT:
                try:
                    texts[path] = tar.extractfile(entry).read().decode("utf-8")
                except UnicodeDecodeError:
                    pass  # a picture or another binary file
        commit = tar.pax_headers.get("comment", commit)  # git writes the commit's id here
    if not paths:
        raise GitHubError(f"{repo} has no files yet.")
    _last.clear()
    _last.update(repo=repo, commit=commit, paths=sorted(paths), texts=texts)


def read_repo(repo: str, commit: str = "HEAD") -> dict:
    """Read a public GitHub repo: its details, file list, README, dependency files and a set of code-made checks.

    Args:
        repo: owner/name, for example pallets/flask.
        commit: Leave this out to read the newest version.
    """
    try:
        with _http() as http:
            info = _public_repo(http, repo)
            repo = info["full_name"]
            has_release = bool(_call(http, "GET", f"/repos/{repo}/releases", params={"per_page": 1}))
    except LimitReached:  # the files can still be read, so go on without what only GitHub's API knows
        info, has_release = None, False
    if commit == "HEAD":
        _download(repo, commit)
        commit = _last["commit"]
    files = files_at(repo, commit)
    paths, texts = files["paths"], files["texts"]
    readme_path = next((p for p in sorted(paths, key=lambda p: (p.count("/"), p))
                        if re.fullmatch(r"(\.github/|docs/)?readme(\.\w+)?", p, re.I)), None)
    readme = texts.get(readme_path, "")
    manifests = [p for p in paths if p.count("/") <= 1 and p.split("/")[-1] in MANIFESTS and p in texts][:3]
    known = info or {}
    return {
        "repo": repo, "commit": commit, "description": known.get("description"), "homepage": known.get("homepage"),
        "topics": known.get("topics", []), "language": known.get("language") or main_language(paths),
        "licence": (known.get("license") or {}).get("spdx_id"),
        "checks": repo_checks(info, paths, texts, readme, readme_path, has_release),
        "files": paths[:200], "file_count": len(paths),
        "readme_path": readme_path, "readme": hide_secrets(readme[:README_LIMIT]), "readme_cut": len(readme) > README_LIMIT,
        "dependency_files": {p: hide_secrets(texts[p][:FILE_LIMIT]) for p in manifests},
    }


def _allowed(path: str) -> bool:
    """Only documents can be changed: never code, and never workflows, which could run commands."""
    parts = path.split("/")
    return (".." not in parts and "" not in parts and "\\" not in path
            and (path.lower().endswith(".md") or parts[-1] in ("README", "LICENSE", "CITATION.cff", ".gitignore")))


def make_draft(repo: str, title: str, reason: str, edits: list[dict]) -> dict:
    """Work out the exact new files for a change, without sending anything to GitHub.

    An edit is {'path', 'find', 'replace'}. An empty 'find' creates a new file.
    """
    if not edits:
        raise GitHubError("No edits were given.")
    files: dict[str, dict] = {}
    with _http() as http:
        info = _public_repo(http, repo)
        repo, branch = info["full_name"], info["default_branch"]
        for edit in edits:
            path, find, replace = edit["path"], edit["find"], edit["replace"]
            if not _allowed(path):
                raise GitHubError(f"{path} can't be changed. Only README and .md files, LICENSE, CITATION.cff and .gitignore can.")
            if path not in files:
                old = _file(http, repo, path, branch)
                files[path] = {"old": old and old["text"], "sha": old and old["sha"], "new": old and old["text"]}
            now = files[path]
            if not find:
                if now["new"] is not None:
                    raise GitHubError(f"{path} already exists, so give the text to find in it.")
                now["new"] = replace.rstrip("\n") + "\n"
                continue
            if now["new"] is None:
                raise GitHubError(f"{path} doesn't exist.")
            if "\r\n" in now["new"]:  # keep the file's own line endings
                find, replace = (t.replace("\r\n", "\n").replace("\n", "\r\n") for t in (find, replace))
            count = now["new"].count(find)
            if count != 1:
                raise GitHubError(f"The text to find is in {path} {count} times. It must be there exactly once.")
            now["new"] = now["new"].replace(find, replace)
    files = {p: f for p, f in files.items() if f["new"] != f["old"]}
    if not files:
        raise GitHubError("The edits don't change anything.")
    diff = "\n".join(
        line for path, f in files.items()
        for line in difflib.unified_diff((f["old"] or "").splitlines(), f["new"].splitlines(),
                                         f"a/{path}" if f["old"] is not None else "/dev/null", f"b/{path}", lineterm=""))
    draft = {"repo": repo, "title": title, "reason": reason, "diff": diff,
             "files": {p: {"sha": f["sha"], "new": f["new"]} for p, f in files.items()}}
    draft["id"] = _draft_id(draft)
    return draft


def _draft_id(draft: dict) -> str:
    """The approval code: any change to the draft gives a different one."""
    parts = [draft["repo"], draft["title"], draft["reason"], draft["diff"]]
    parts += [str(x) for path, f in sorted(draft["files"].items()) for x in (path, f["sha"], f["new"])]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:8]


def open_pull_request(draft: dict) -> str:
    """Open an approved draft as a pull request on a new branch, and return its address."""
    if _draft_id(draft) != draft["id"]:
        raise GitHubError("This draft is not the one that was approved.")
    if not os.environ.get("GITHUB_TOKEN"):
        raise GitHubError("Set GITHUB_TOKEN to open pull requests.")
    repo, new_branch = draft["repo"], f"repo-reviewer/{draft['id']}"
    with _http() as http:
        info = _public_repo(http, repo)
        if not info.get("permissions", {}).get("push"):
            raise GitHubError(f"This GITHUB_TOKEN can't write to {repo}.")
        base = info["default_branch"]
        for path, f in draft["files"].items():
            now = _file(http, repo, path, base)
            if (now and now["sha"]) != f["sha"]:
                raise GitHubError(f"{path} has changed since this draft was made. Ask for the change again.")
        head = _call(http, "GET", f"/repos/{repo}/git/ref/heads/{quote(base)}")["object"]["sha"]
        _call(http, "POST", f"/repos/{repo}/git/refs", json={"ref": f"refs/heads/{new_branch}", "sha": head})
        try:
            for path, f in draft["files"].items():
                body = {"message": draft["title"], "branch": new_branch,
                        "content": base64.b64encode(f["new"].encode()).decode()}
                _call(http, "PUT", f"/repos/{repo}/contents/{quote(path)}",
                      json=body | ({"sha": f["sha"]} if f["sha"] else {}))
                if (_file(http, repo, path, new_branch) or {}).get("text") != f["new"]:
                    raise GitHubError(f"{path} on GitHub doesn't match the approved draft.")
            pull = _call(http, "POST", f"/repos/{repo}/pulls",
                         json={"title": draft["title"], "body": draft["reason"], "head": new_branch, "base": base})
        except GitHubError:
            _call(http, "DELETE", f"/repos/{repo}/git/refs/heads/{new_branch}", missing_ok=True)
            raise
    return pull["html_url"]
