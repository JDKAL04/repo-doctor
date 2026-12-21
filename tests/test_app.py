"""The website's server, with a stand-in for GitHub and scripted answers in place of the AI model."""
import importlib
import json

import pytest
from fastapi.testclient import TestClient
from test_agents import SUGGESTION, Scripted, as_json, call

import app as website
from reviewer import agent as agents

COMMIT = "a" * 40


@pytest.fixture
def site(fake, monkeypatch):
    fake.commit = COMMIT
    return use(website, monkeypatch)


def use(module, monkeypatch):
    client = TestClient(module.app, base_url="http://localhost:8000")

    def post(path, body, headers=None, **scripts):
        for name, answers in scripts.items():
            monkeypatch.setattr(getattr(agents, name), "model", Scripted(answers=list(answers)))
        reply = client.post(path, json=body, headers=headers)
        return reply, [json.loads(line) for line in reply.text.splitlines()] if reply.is_success else None
    return post


def ask(**more):
    return {"repo": "me/demo", "commit": COMMIT, "text": "Draft suggestion number 1.",
            "suggestion": {k: SUGGESTION[k] for k in ("title", "problem", "change")} | {"seen": "x"}} | more


def edit(replace="A demo of drafts."):
    return [call("propose_change", title="Say more", reason="Clearer.", edits=[
        {"path": "README.md", "find": "A demo.", "replace": replace}]), "done"]


GENERAL = as_json(verdicts=[{"line": 1, "kind": "general", "quote": ""}])


def test_review_streams_steps_and_then_the_result(site):
    _, lines = site("/api/review", {"repo": "https://github.com/me/demo"},
                    analyst=[as_json(summary="A demo.", suggestions=[SUGGESTION])])
    assert [set(line) for line in lines] == [{"step"}, {"step"}, {"review"}]
    review = lines[-1]["review"]
    assert review["commit"] == COMMIT and review["suggestions"][0]["can_draft"]


def test_a_bad_link_is_explained(site):
    _, lines = site("/api/review", {"repo": "hello"})
    assert "doesn't look like" in lines[0]["error"]


def test_draft_then_approve(site, fake):
    _, lines = site("/api/draft", ask(), editor=edit(), claim_checker=[GENERAL])
    made = lines[-1]
    assert "+A demo of drafts." in made["draft"]["diff"] and fake.writes == []
    _, lines = site("/api/approve", {"chat": made["chat"], "draft": "00000000"})
    assert "No draft here" in lines[-1]["error"] and fake.writes == []
    _, lines = site("/api/approve", {"chat": made["chat"], "draft": made["draft"]["id"]})
    assert lines[-1] == {"opened": "https://github.com/me/demo/pull/1"}


def test_a_question_and_its_answer(site):
    _, lines = site("/api/draft", ask(), editor=["Which licence?"])
    assert lines[-1]["said"] == "Which licence?"
    talk = [{"who": "user", "said": "Draft suggestion number 1."}, {"who": "editor", "said": "Which licence?"}]
    _, lines = site("/api/draft", ask(talk=talk, text="MIT please"), editor=edit("Under MIT."), claim_checker=[GENERAL])
    assert lines[-1]["draft"]["mistakes"] == []  # the visitor chose MIT, so it isn't made up


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Host": "evil.example"}])
def test_other_websites_are_refused(site, headers):
    assert site("/api/review", {"repo": "me/demo"}, headers=headers)[0].status_code == 403


@pytest.mark.parametrize("change", [{"repo": "../x"}, {"commit": "main"}, {"text": "x" * 3000}, {"talk": [{"who": "system", "said": "x"}]}])
def test_odd_requests_are_refused(site, change):
    assert site("/api/draft", ask(**change))[0].status_code == 422


def test_the_public_site_cannot_open_pull_requests(fake, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    public = importlib.reload(website)
    try:
        fake.commit = COMMIT
        post = use(public, monkeypatch)
        _, lines = post("/api/draft", ask(), editor=edit(), claim_checker=[GENERAL])
        assert lines[-1]["draft"] and lines[-1]["chat"] is None
        assert post("/api/approve", {"chat": COMMIT, "draft": "00000000"})[0].status_code in (404, 405)
        assert post("/api/review", {"repo": "a/b"}, headers={"Origin": "https://evil.example"})[0].status_code == 403
        assert fake.writes == []
        codes = [post("/api/review", {"repo": "hello"}, headers={"X-Real-IP": "1.2.3.4"})[0].status_code for _ in range(12)]
        assert codes == [200] * 10 + [429] * 2
        assert post("/api/review", {"repo": "hello"}, headers={"X-Real-IP": "5.6.7.8"})[0].status_code == 200
    finally:
        monkeypatch.delenv("VERCEL")
        importlib.reload(website)
