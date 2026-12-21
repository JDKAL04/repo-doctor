"""Read a public GitHub repo, prepare changes to it, and open an approved change as a pull request."""
import base64
import difflib
import hashlib
import os
import re
from urllib.parse import quote, unquote

import httpx

README_LIMIT = 16_000
FILE_LIMIT = 3_000
MANIFESTS = ("package.json", "pyproject.toml", "requirements.txt", "setup.py", "Cargo.toml", "go.mod", "pom.xml")
JUNK = re.compile(r"(^|/)(node_modules|__pycache__|\.venv|venv)/|\.(pyc|class|exe|dll)$")
SECRET_FILES = re.compile(r"(^|/)(\.env(\.(local|production))?|id_rsa|[^/]+\.pem)$")
TESTS = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]+\.py$|[._]test\.\w+$|\.spec\.\w+$")


class GitHubError(Exception):
    """A problem the user can be told about in these words."""


def _http() -> httpx.Client:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "repo-reviewer"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(base_url="https://api.github.com", headers=headers, timeout=30, follow_redirects=True)


def _call(http: httpx.Client, method: str, path: str, missing_ok=False, **kwargs):
    try:
        reply = http.request(method, path, **kwargs)
    except httpx.HTTPError as error:
        raise GitHubError(f"Could not reach GitHub ({type(error).__name__}).") from error
    if reply.status_code == 404 and missing_ok:
        return None
    if reply.status_code in (403, 429) and reply.headers.get("x-ratelimit-remaining") == "0":
        raise GitHubError("GitHub's hourly limit is used up. Set GITHUB_TOKEN for a higher limit, or try later.")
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


def broken_links(markdown: str, paths: list[str]) -> list[str]:
    """Links and images in a top-level README that point to files the repo doesn't have."""
    known = set(paths) | {"/".join(p.split("/")[:n]) for p in paths for n in range(1, p.count("/") + 1)}
    text = re.sub(r"```.*?```|`[^`\n]*`", "", markdown, flags=re.S)
    targets = re.findall(r"\]\(\s*<?([^)\s>]+)", text) + re.findall(r"(?:src|href)=[\"']([^\"']+)", text)
    broken = []
    for target in targets:
        if re.match(r"[a-z][a-z0-9+.-]*:|//|#", target, re.I) or target.startswith("../"):
            continue  # other sites, sections of the page, and GitHub's own pages such as ../../issues
        path = unquote(re.split(r"[#?]", target)[0]).removeprefix("./").strip("/")
        if path and path not in known and target not in broken:
            broken.append(target)
    return broken


def checks(info: dict, paths: list[str], readme: str, readme_path: str | None, releases: int) -> list[dict]:
    """Facts worked out by code, so the AI doesn't have to guess them."""
    headings = " ".join(re.findall(r"^#+\s*(.+)$", readme, re.M)).lower()
    secret = [p for p in paths if SECRET_FILES.search(p)]
    junk = [p for p in paths if JUNK.search(p)]
    broken = broken_links(readme, paths) if readme_path and "/" not in readme_path else []

    def has(pattern: str) -> bool:
        return any(re.search(pattern, p, re.I) for p in paths)

    return [{"check": name, "ok": ok, **({"detail": detail} if detail else {})} for name, ok, detail in [
        ("Has a README", bool(readme), ""),
        ("README has install or run steps", bool(re.search(r"install|setup|set up|getting started|run|quick ?start|download", headings)), ""),
        ("README has a picture", bool(re.search(r"!\[|<img", readme)), ""),
        ("README links to files that exist", not broken, ", ".join(broken[:10])),
        ("Has a repo description", bool(info.get("description")), ""),
        ("Has topics", bool(info.get("topics")), ""),
        ("Has a licence", bool(info.get("license")) or has(r"^(licen[cs]e|copying)"), ""),
        ("Has tests", any(TESTS.search(p) for p in paths), ""),
        ("Runs checks automatically", has(r"^\.github/workflows/.+\.ya?ml$"), ""),
        ("Lists its dependencies", any(p.split("/")[-1] in MANIFESTS for p in paths), ""),
        ("Has a contributing guide", has(r"^(docs/|\.github/)?contributing"), ""),
        ("Has a security policy", has(r"^(docs/|\.github/)?security\."), ""),
        ("Has a release", releases > 0, ""),
        ("No secret files", not secret, ", ".join(secret[:10])),
        ("No installed packages or built files", not junk, f"{len(junk)} files, such as {junk[0]}" if junk else ""),
    ]]


def read_repo(repo: str) -> dict:
    """Read a public GitHub repo: its details, file list, README, dependency files and a set of code-made checks.

    Args:
        repo: owner/name, for example pallets/flask.
    """
    with _http() as http:
        info = _public_repo(http, repo)
        repo, branch = info["full_name"], info["default_branch"]
        tree = _call(http, "GET", f"/repos/{repo}/git/trees/{quote(branch, safe='')}", missing_ok=True,
                     params={"recursive": "1"}) if info["size"] else None
        paths = [f["path"] for f in (tree or {}).get("tree", []) if f["type"] == "blob"]
        if not paths:
            raise GitHubError(f"{repo} has no files yet.")
        readme_path = next((p for p in sorted(paths, key=lambda p: (p.count("/"), p))
                            if re.fullmatch(r"(\.github/|docs/)?readme(\.\w+)?", p, re.I)), None)
        readme = (_file(http, repo, readme_path, branch) or {}).get("text", "") if readme_path else ""
        manifests = {}
        for path in [p for p in paths if p.count("/") <= 1 and p.split("/")[-1] in MANIFESTS][:3]:
            if found := _file(http, repo, path, branch):
                manifests[path] = found["text"][:FILE_LIMIT]
        releases = _call(http, "GET", f"/repos/{repo}/releases", params={"per_page": 1})
    return {
        "repo": repo, "description": info["description"], "homepage": info["homepage"],
        "topics": info["topics"], "language": info["language"],
        "licence": (info["license"] or {}).get("spdx_id"),
        "checks": checks(info, paths, readme, readme_path, len(releases)),
        "files": paths[:200], "file_count": len(paths), "file_list_cut": len(paths) > 200 or bool(tree.get("truncated")),
        "readme_path": readme_path, "readme": readme[:README_LIMIT], "readme_cut": len(readme) > README_LIMIT,
        "dependency_files": manifests,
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
