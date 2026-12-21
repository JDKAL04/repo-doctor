# Repo Reviewer

Paste a public GitHub link and get a short list of fixes that would make the repo easier to understand, trust and run. Each fix links to the published guide it is based on. Ask for one to be drafted, check the exact diff, and approve it to open a pull request.

![A review in the chat page](docs/review.png)

## What makes it different

- **The AI can't write to GitHub.** No agent has a tool for it. A pull request is opened by ordinary code, and only when you type `approve` and the code shown under a draft. That code is a fingerprint of the draft, so any change to the draft needs a new approval.
- **Suggestions are checked before you see them.** Each must point to a failed check or quote the README, and cite a guide passage that fits its topic. Code verifies both and leaves out the rest.
- **Facts come from code.** Whether a repo has tests, a licence, broken links or leaked key files is worked out by code, not guessed by the AI.
- **Drafts are checked for made-up claims.** A second agent lists claims the repo doesn't support. Code also catches two mistakes it can prove: naming a licence the repo doesn't have, and linking to missing files.

## How it works

```mermaid
flowchart LR
    U[You] --> A{"approve + code?"}
    A -- yes --> PR[Open the pull request]
    A -- no --> C[Coordinator]
    C --> R[Read the repo and run checks] --> G[Look up guides] --> AN[Analyst] --> V[Confirm quotes and sources] --> U
    C --> E[Editor] --> CC[Claim checker] --> D[Show the exact diff] --> U
    classDef ai fill:#ede9fe,stroke:#7c3aed,color:#111
    class C,AN,E,CC ai
```

The purple boxes use AI (Gemini, through Google's Agent Development Kit). The rest is ordinary code.

## Install

You need Python 3.12 or newer and a free [Gemini API key](https://aistudio.google.com/apikey).

```
python -m venv .venv
.venv\Scripts\activate          # Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and put your key in it.

## Use

```
adk web
```

Open http://localhost:8000, choose **reviewer**, and paste a link such as `https://github.com/owner/name`. Then try "draft number 1".

The first review takes a few minutes, because it downloads a small search model and indexes the guides. Later ones usually take under half a minute.

To open pull requests, add a GitHub token to `.env`. Use a [fine-grained token](https://github.com/settings/personal-access-tokens) limited to the repos you choose, with "Contents" and "Pull requests" set to read and write. Without a token you can still review and draft, up to GitHub's limit of 60 requests an hour. One review uses about six.

### In other AI apps

`python mcp_server.py` offers the repo reader and the guide search to any app that supports MCP. It has no tool that writes.

## Search

The guides are 639 passages from 59 pages by GitHub, Open Source Guides, The Turing Way, OpenSSF, Standard Readme and Keep a Changelog. See [guides/SOURCES.md](guides/SOURCES.md) for versions and licences.

I tested six ways of searching them on 40 questions. Each was asked in everyday words ("I pushed an API key by mistake") and in technical ones ("leaked secrets committed to repository").

| Method | Everyday: right answer first | in top 4 | Technical: right answer first | in top 4 |
|---|---|---|---|---|
| Keywords (BM25) | 12/40 | 19/40 | 35/40 | 39/40 |
| Meaning (embeddings) | 17/40 | 26/40 | 34/40 | 40/40 |
| **Both, merged (used)** | 16/40 | 26/40 | **37/40** | **40/40** |
| Keywords, then re-ordered | 18/40 | 25/40 | 34/40 | 37/40 |
| Meaning, then re-ordered | 20/40 | 26/40 | 34/40 | 38/40 |
| Both, then re-ordered | 20/40 | 26/40 | 34/40 | 38/40 |

An earlier version re-ordered results with a second model. It helped with everyday wording, but not with the technical wording this app searches with, and it was slower, so it was removed. The test is small: a gap of two or three questions could be chance, and the questions and accepted answers were written while building the app, not by independent people.

Run it with `python evals/run.py`. To add a question, add a line to `evals/questions.json` with both wordings and the pages (or `page:section`) that would answer it.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

They use a stand-in for GitHub and scripted AI answers, so they need no keys. They cover the approval rules, refused files, outdated drafts and clean-up after a failure.

## Limits

- It reviews public repos only, because the text is sent to Google's Gemini. Google's [terms](https://ai.google.dev/gemini-api/terms) say how text sent on the free tier may be used.
- It reads the README, file names and dependency files. It does not review the code.
- It can change only README and `.md` files, `LICENSE`, `CITATION.cff` and `.gitignore`.
- The claim checker is AI and misses things. Read the diff before approving.
- A suggestion with a real quote and a fitting source can still be poor advice.

## Licence

[MIT](LICENSE) for the code. The guides in `guides/` keep their own licences.
