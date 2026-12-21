# Repo Reviewer

Paste a public GitHub link and see what to fix: in the README, in the repo as a whole, and in the code. Every suggestion shows the exact line it is about. Ask for a README change to be drafted, check it, and use it.

**[Try it live](https://my-repo-reviewer.vercel.app)**

![A review, with the line in question highlighted](docs/review.png)

## What makes it different

- **Nothing is shown on the AI's word alone.** Code looks up every quoted line in the repo. A suggestion with a line that isn't there, or a source that doesn't fit, is left out.
- **A second AI tries to prove each code problem wrong.** It gets the related code from the rest of the repo. It can only reject a problem by quoting the line that prevents it, and code checks that line too. A third one checks, without seeing the code, the facts about the language that the problem relies on.
- **Made-up claims in drafts are caught.** Every line added to a README needs proof from the repo or from you. Otherwise it is flagged before you use it.
- **The AI can't write to GitHub.** No agent has a tool for it. On your own computer you can open a draft as a pull request, but only by approving that exact draft.
- **It still works when the AI is busy.** It tries several Gemini models. If none answers, you get the results of the automatic checks.

## How it works

```mermaid
flowchart LR
    U[Repo link] --> R[Read the repo, run 19 checks] --> G[Look up guides]
    G --> AN[Analyst: README] --> V1[Confirm quotes and sources]
    G --> CR[Code reviewer] --> V2[Confirm the line exists] --> D[Doubter] --> F[Fact checker]
    V1 --> S[Suggestions]
    F --> S
    S --> E[Editor drafts a change] --> CC[Claim checker] --> V3[Confirm every proof] --> X[Exact diff]
    X --> P["Pull request, if you approve (your computer only)"]
    classDef ai fill:#ede9fe,stroke:#7c3aed,color:#111
    class AN,CR,D,F,E,CC ai
```

The purple boxes use AI: Google's Gemini and Gemma, through the Agent Development Kit. The rest is ordinary Python. Each AI step sees only the material for its own task, so one repo's review can't leak into another's.

## Install

You need Python 3.12 or newer and a free [Gemini API key](https://aistudio.google.com/apikey).

```
git clone https://github.com/JDKAL04/repo-reviewer.git
cd repo-reviewer
python -m venv .venv
.venv\Scripts\activate          # Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Without Git, press **Code > Download ZIP** above instead, and unpack it.

Copy `.env.example` to `.env` and put your key in it. You can also keep the keys in a file called `.repo-reviewer.env` in your home folder, away from the project.

## Use

```
python app.py
```

Open http://localhost:8000 and paste a link. The first review takes a few minutes, because it downloads a small search model and indexes the guides. Later ones usually take 10 to 60 seconds, longer when Google's models are busy.

To open pull requests, add a GitHub token to `.env`. Use a [fine-grained token](https://github.com/settings/personal-access-tokens) limited to the repos you choose, with "Contents" and "Pull requests" set to read and write.

There are two other ways to use it:

- `adk web` opens the same agents as a chat, and shows each step they take.
- `python mcp_server.py` offers the repo reader and the guide search to any app that supports MCP. It can't write.

## How well does it work?

**Finding bugs.** I planted bugs in six small files and mixed in four clean ones that look suspicious but aren't. Over five runs it found 25 of 27, with no false alarms. (The last two of those runs were after the fact check was added. One group got no answer from the AI, so it isn't counted.)

**Real repos are harder.** I ran the finished version on five and checked every code problem it showed against the source. Of 6, 4 were real, such as `is` used to compare two ids in a Django app. One can't happen in practice, because a form already prevents it, and one was wrong about what JavaScript does with an invalid date. Earlier versions were wrong much more often, which is why it now has a second look and a fact check.

**Catching made-up claims.** On 16 new lines for a small project's README, tried three times, it caught 30 of 30 false claims and wrongly flagged 1 of 18 true ones.

**Searching the guides.** Suggestions are based on 1,251 passages from 72 pages by GitHub, Open Source Guides, The Turing Way, OWASP, Google, OpenSSF, Standard Readme and Keep a Changelog. [guides/SOURCES.md](guides/SOURCES.md) has the versions and licences. I tested six ways of searching them on 40 questions, each asked in everyday words ("I pushed an API key by mistake") and in technical ones ("leaked secrets committed to repository").

| Method | Everyday: right answer first | in top 4 | Technical: right answer first | in top 4 |
|---|---|---|---|---|
| Keywords (BM25) | 10/40 | 16/40 | 34/40 | 39/40 |
| Meaning (embeddings) | 17/40 | 25/40 | 34/40 | 40/40 |
| **Both, merged (used)** | 14/40 | 25/40 | **38/40** | **40/40** |
| Keywords, then re-ordered | 14/40 | 23/40 | 32/40 | 37/40 |
| Meaning, then re-ordered | 18/40 | 24/40 | 32/40 | 38/40 |
| Both, then re-ordered | 18/40 | 26/40 | 32/40 | 38/40 |

Afterwards I wrote 15 new questions, mostly about code, and ran them once without changing anything. In technical wording, the search used here put a right answer first for all 15, as did the other methods. In everyday wording, a right answer was in the top 4 for 14 of 15 (13 of 15 with re-ordering).

An earlier version re-ordered the results with a second model. It helped with everyday wording, but not with the technical wording this app searches with, and it was much slower, so it was removed.

All of these tests are small. The cases were written while building the app, not by independent people, and the AI gives slightly different answers each time. To repeat them:

```
python evals/code_review.py 3 new
python evals/claims.py 3 new
python evals/run.py
python evals/run.py new
```

To add a search question, add a line to `evals/questions.json` with both wordings and the pages (or `page:section`) that would answer it.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

They use a stand-in for GitHub and scripted AI answers, so they need no keys. They cover the approval rules, refused files, outdated drafts, hidden keys, and requests from other websites.

## Limits

- It misses problems, and some of what it shows is wrong. Check each one yourself.
- It reads up to 45,000 characters of code, starting with the likely entry points. A big repo is only partly read, and the review says how much.
- It drafts changes to documents only: README and `.md` files, `LICENSE`, `CITATION.cff` and `.gitignore`. It never changes code.
- It reviews public repos only, up to 60 MB, because their text is sent to Google. Google's [terms](https://ai.google.dev/gemini-api/terms) say how text sent on the free tier may be used. Keys and passwords it recognises are taken out first.

## Licence

[MIT](LICENSE) for the code. The guides in `guides/` and the fonts in `web/fonts/` keep their own licences.
