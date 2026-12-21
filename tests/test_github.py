import pytest

from reviewer import github
from reviewer.checks import broken_links
from reviewer.github import GitHubError, find_repo, make_draft, open_pull_request, read_repo

EDIT = {"path": "README.md", "find": "A demo.", "replace": "A demo of drafts."}


@pytest.mark.parametrize("text, repo", [
    ("https://github.com/pallets/flask", "pallets/flask"),
    ("look at github.com/pallets/flask/tree/main/docs please", "pallets/flask"),
    ("https://github.com/me/site.github.io.git", "me/site.github.io"),
    ("review me/demo.", "me/demo"),
    ("draft number 1", None),
])
def test_find_repo(text, repo):
    assert find_repo(text) == repo


def test_broken_links():
    readme = ("[ok](docs/a.md) [dir](docs) ![gone](img/x.png) [web](https://x.y) [part](#use) "
              "[space](my%20file.md#top) [issues](../../issues) `[code](nope.md)` <img src=\"img/y.png\">")
    assert broken_links(readme, ["docs/a.md", "my file.md"]) == ["img/x.png", "img/y.png"]


def test_checks(fake):
    fake.branches["main"] |= {".env": "KEY=1", "node_modules/a/index.js": "", "tests/test_a.py": ""}
    result = {c["check"]: c["ok"] for c in read_repo("me/demo")["checks"]}
    assert result["README has install or run steps"] and result["Has tests"]
    assert not result["No secret files"] and not result["No installed packages or built files"] and not result["Has a licence"]


def test_binary_and_huge_files_are_listed_but_not_read(fake, monkeypatch):
    monkeypatch.setattr(github, "TEXT_LIMIT", 50)
    fake.branches["main"] |= {"photo.png": b"\x89PNG\xff\xfe", "data.csv": "1,2\n" * 100, "a.py": "x = 1\n"}
    files = github.files_at("me/demo", "abc")
    assert {"photo.png", "data.csv", "a.py"} <= set(files["paths"])
    assert "a.py" in files["texts"] and not {"photo.png", "data.csv"} & set(files["texts"])


def test_too_big_repo_is_refused(fake, monkeypatch):
    monkeypatch.setattr(github, "UNPACKED_LIMIT", 10)
    with pytest.raises(GitHubError, match="too big"):
        read_repo("me/demo")


def test_private_repo_is_refused(fake):
    fake.private = True
    with pytest.raises(GitHubError, match="private"):
        read_repo("me/demo")


@pytest.mark.parametrize("path", [".github/workflows/x.yml", "src/app.py", "../README.md", "/etc/a.md", "a\\b.md", "x.md/run.sh"])
def test_only_documents_can_change(fake, path):
    with pytest.raises(GitHubError, match="can't be changed"):
        make_draft("me/demo", "t", "r", [{"path": path, "find": "", "replace": "x"}])


@pytest.mark.parametrize("edit, message", [
    (EDIT | {"find": "not there"}, "0 times"),
    (EDIT | {"find": "demo"}, "exactly once|1 times"),
    (EDIT | {"find": ""}, "already exists"),
    (EDIT | {"replace": "A demo."}, "don't change anything"),
    ({"path": "NEW.md", "find": "x", "replace": "y"}, "doesn't exist"),
])
def test_bad_edits(fake, edit, message):
    fake.branches["main"]["README.md"] = "A demo.\nAnother demo.\n"
    with pytest.raises(GitHubError, match=message):
        make_draft("me/demo", "t", "r", [edit])


def test_windows_line_endings_are_kept(fake):
    fake.branches["main"]["README.md"] = "one\r\ntwo\r\nthree\r\n"
    draft = make_draft("me/demo", "t", "r", [{"path": "README.md", "find": "one\ntwo", "replace": "1\n2"}])
    assert draft["files"]["README.md"]["new"] == "1\r\n2\r\nthree\r\n"


def test_drafting_sends_nothing(fake):
    make_draft("me/demo", "t", "r", [EDIT])
    assert fake.writes == []


def test_approved_draft_becomes_a_pull_request(fake):
    before = dict(fake.branches["main"])
    draft = make_draft("me/demo", "Say more", "r", [EDIT, {"path": "LICENSE", "find": "", "replace": "MIT"}])
    assert open_pull_request(draft).endswith("/pull/1")
    branch = f"repo-reviewer/{draft['id']}"
    assert "A demo of drafts." in fake.branches[branch]["README.md"] and fake.branches[branch]["LICENSE"] == "MIT\n"
    assert fake.branches["main"] == before
    assert fake.pulls == [{"title": "Say more", "body": "r", "head": branch, "base": "main"}]


@pytest.mark.parametrize("change", [
    lambda d: d.update(title="Other"), lambda d: d["files"]["README.md"].update(new="bad"), lambda d: d.update(repo="me/x")])
def test_altered_draft_is_refused(fake, change):
    draft = make_draft("me/demo", "t", "r", [EDIT])
    change(draft)
    with pytest.raises(GitHubError, match="not the one"):
        open_pull_request(draft)
    assert fake.writes == []


def test_stale_draft_is_refused(fake):
    draft = make_draft("me/demo", "t", "r", [EDIT])
    fake.branches["main"]["README.md"] += "newer\n"
    with pytest.raises(GitHubError, match="has changed"):
        open_pull_request(draft)
    assert fake.writes == []


def test_no_write_access(fake):
    draft = make_draft("me/demo", "t", "r", [EDIT])
    fake.can_push = False
    with pytest.raises(GitHubError, match="can't write"):
        open_pull_request(draft)
    assert fake.writes == []


def test_failure_leaves_no_branch_behind(fake):
    draft = make_draft("me/demo", "t", "r", [EDIT])
    fake.fail_on_pull = True
    with pytest.raises(GitHubError, match="Validation Failed"):
        open_pull_request(draft)
    assert list(fake.branches) == ["main"]


def test_a_repo_can_be_read_when_githubs_limit_is_reached(fake):
    fake.limit_reached = True
    names = {c["check"] for c in read_repo("me/demo")["checks"]}
    assert "Has a README" in names and "Has topics" not in names


def test_downloads_never_carry_the_token(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    with github._http(signed_in=False) as http:
        assert "Authorization" not in http.headers


def test_the_token_is_only_sent_to_github(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    with github._http() as http:
        assert http.base_url.host == "api.github.com" and http.headers["Authorization"] == "Bearer secret"
