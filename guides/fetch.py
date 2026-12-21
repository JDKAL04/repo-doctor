"""Download the guides, split them into passages and write passages.jsonl and SOURCES.md.

Only needed when the list below changes: python guides/fetch.py
"""
import json
import re
from pathlib import Path

import httpx

HERE = Path(__file__).parent
MAX_CHARS = 1200  # about 300 tokens, inside the embedding model's 512-token limit

DOCS = "content/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/"
HEALTH = "content/communities/setting-up-your-project-for-healthy-contributions/"
TEMPLATES = "content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/"
RELEASES = "content/repositories/releasing-projects-on-github/"
SECURITY = "content/code-security/"
TUTORIALS = "content/actions/tutorials/build-and-test-code/"
TURING = "book/website/reproducible-research/"
REPO_DESIGN = "book/website/project-design/pd-overview/project-repo"

# (repo, commit, name, licence, pages)
SOURCES = [
    ("github/docs", "429065844eb1568f73f3f4e19669fda862d75ebd", "GitHub Docs", "CC-BY-4.0", [
        DOCS + "about-readmes.md", DOCS + "about-citation-files.md",
        DOCS + "classifying-your-repository-with-topics.md",
        DOCS + "customizing-your-repositorys-social-media-preview.md",
        DOCS + "licensing-a-repository.md",
        "content/repositories/creating-and-managing-repositories/best-practices-for-repositories.md",
        "content/repositories/working-with-files/managing-large-files/about-large-files-on-github.md",
        HEALTH + "about-community-profiles-for-public-repositories.md",
        HEALTH + "adding-a-code-of-conduct-to-your-project.md",
        HEALTH + "adding-a-license-to-a-repository.md",
        HEALTH + "adding-support-resources-to-your-project.md",
        HEALTH + "encouraging-helpful-contributions-to-your-project-with-labels.md",
        HEALTH + "setting-guidelines-for-repository-contributors.md",
        TEMPLATES + "about-issue-and-pull-request-templates.md",
        TEMPLATES + "creating-a-pull-request-template-for-your-repository.md",
        RELEASES + "about-releases.md", RELEASES + "automatically-generated-release-notes.md",
        "content/actions/how-tos/monitor-workflows/add-a-status-badge.md",
        TUTORIALS + "nodejs.md", TUTORIALS + "python.md",
        SECURITY + "getting-started/quickstart-for-securing-your-repository.md",
        SECURITY + "concepts/secret-security/push-protection.md",
        SECURITY + "concepts/supply-chain-security/dependabot-alerts.md",
        SECURITY + "how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/add-security-policy.md",
    ]),
    ("github/opensource.guide", "e7ac98e94600c5eea834f9a026c000d26b28df24", "Open Source Guides", "CC-BY-4.0", [
        f"_articles/{p}.md" for p in (
            "accessibility-best-practices-for-your-project", "best-practices", "building-community",
            "code-of-conduct", "finding-users", "legal", "metrics",
            "security-best-practices-for-your-project", "starting-a-project")
    ]),
    ("the-turing-way/the-turing-way", "abfcc286b9b66694695a81002b88ae1a7b574f39", "The Turing Way", "CC-BY-4.0", [
        REPO_DESIGN + ".md", REPO_DESIGN + "/project-repo-advanced.md",
        REPO_DESIGN + "/project-repo-contributors.md", REPO_DESIGN + "/project-repo-participation.md",
        REPO_DESIGN + "/project-repo-readme.md", REPO_DESIGN + "/project-repo-roadmapping.md",
        "book/website/project-design/info-management/filenaming.md",
        *(TURING + p for p in (
            "ci/ci-github-actions.md", "ci/ci-practices.md", "code-documentation/code-documentation-code.md",
            "code-documentation/code-documentation-project.md", "code-quality/code-quality-naming.md",
            "code-quality/code-quality-readability.md", "code-quality/code-quality-robust.md",
            "code-quality/code-quality-style-formatting.md", "code-reuse/code-reuse-details.md",
            "licensing.md", "licensing/licensing-checklist.md", "licensing/licensing-data.md",
            "licensing/licensing-documentation.md", "licensing/licensing-floss.md",
            "open/open-checklist.md", "open/open-source.md")),
    ]),
    ("RichardLitt/standard-readme", "5d18ad4db6a39fde5dc845258828153eda9828e8", "Standard Readme", "MIT", ["spec.md"]),
    ("olivierlacan/keep-a-changelog", "08d0df5a7e93b71d902def8be0f0d40025b56289", "Keep a Changelog", "MIT", ["source/en/2.0.0/index.html.md"]),
    ("OWASP/CheatSheetSeries", "9b44ea2c3c0cda4ae91bfb46874151cdf60c2dd0", "OWASP Cheat Sheets", "CC-BY-SA-4.0", [
        f"cheatsheets/{p}_Cheat_Sheet.md" for p in (
            "Cross_Site_Scripting_Prevention", "Django_Security", "Error_Handling", "Injection_Prevention",
            "Input_Validation", "Logging", "Nodejs_Security", "OS_Command_Injection_Defense",
            "SQL_Injection_Prevention", "Secrets_Management")
    ]),
    ("google/styleguide", "c0dac57f2c52b7ddd228d5ffdf4040436f4d8880", "Google Style Guides", "CC-BY-3.0",
     ["pyguide.md", "tsguide.md"]),
    ("google/eng-practices", "3bb3ec25b3b0199f4940b1aa75f0ac5c5753301c", "Google Engineering Practices", "CC-BY-3.0",
     ["review/reviewer/looking-for.md"]),
    ("ossf/scorecard", "315fcf486ec33d15721263037cf7d5394251e386", "OpenSSF Scorecard", "Apache-2.0", ["docs/checks.md"]),
]


def clean(text: str) -> tuple[str, str]:
    """Return (title, text) without front matter, template tags, images or HTML."""
    title = ""
    front = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if front:
        found = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", front[1], re.M)
        title = found[1] if found else ""
        text = text[front.end():]
    text = re.sub(r"\{%-?\s*data variables\.product\.github\s*-?%\}", "GitHub", text)
    text = re.sub(r"\{%-?\s*data variables\.product\.prodname_dotcom(_the_website)?\s*-?%\}", "GitHub", text)
    text = re.sub(r"\{%-?\s*data variables\.product\.prodname_(\w+?)\s*-?%\}",
                  lambda m: m[1].replace("_", " "), text)
    text = re.sub(r"\{% data reusables\.actions\.action-([\w-]+?) %\}", r"actions/\1", text)
    text = re.sub(r"\[AUTOTITLE\]\([^)]*\)", "the related guide", text)
    text = re.sub(r"\{%.*?%\}|<!--.*?-->|<style.*?</style>", "", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)            # links: keep the words
    text = re.sub(r"\{(?:ref|term|doc|cite\w*)(?::\w+)?\}`([^`<]*)(?:<[^>]*>)?`", r"\1", text)  # MyST roles
    text = re.sub(r"^\([\w-]+\)=\s*$|^:::?.*$|^\s*[-*] *$", "", text, flags=re.M)
    text = re.sub(r"</?[a-zA-Z][^>\n]*>", "", text)
    return title, re.sub(r"\n{3,}", "\n\n", text).strip()


def sections(title: str, text: str):
    """Yield (title, heading path, body), ignoring '#' inside code blocks."""
    path: list[str] = []
    body: list[str] = []
    in_code = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        heading = None if in_code else re.match(r"(#{1,4})\s+(.+?)\s*#*$", line)
        if not heading:
            body.append(line)
            continue
        if "\n".join(body).strip():
            yield title, " > ".join(p for p in path if p), "\n".join(body).strip()
        body = []
        level, name = len(heading[1]), re.sub(r"\s*\{#[\w-]+\}$", "", heading[2]).strip("* ")
        if level == 1 and not title:
            title = name
            continue
        path = path[:level - 1] + [""] * (level - 1 - len(path)) + [name]
    if "\n".join(body).strip():
        yield title, " > ".join(p for p in path if p), "\n".join(body).strip()


def split(body: str) -> list[str]:
    """Join paragraphs up to MAX_CHARS; cut a single longer one at line, then sentence, ends."""
    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", body):
        while len(paragraph) > MAX_CHARS:
            cut = max(paragraph.rfind("\n", 0, MAX_CHARS), paragraph.rfind(". ", 0, MAX_CHARS) + 1)
            cut = cut if cut > MAX_CHARS // 3 else MAX_CHARS
            pieces.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        if pieces and len(pieces[-1]) + len(paragraph) + 2 <= MAX_CHARS:
            pieces[-1] += "\n\n" + paragraph
        elif paragraph.strip():
            pieces.append(paragraph.strip())
    return pieces


def main():
    rows, notes = [], []
    with httpx.Client(timeout=60) as http:
        for repo, commit, name, licence, pages in SOURCES:
            for page in pages:
                reply = http.get(f"https://raw.githubusercontent.com/{repo}/{commit}/{page}")
                reply.raise_for_status()
                title, text = clean(reply.text)
                url = f"https://github.com/{repo}/blob/{commit}/{page}"
                slug = Path(page).name.split(".")[0]
                n = 0
                for page_title, heading, body in sections(title, text):
                    for piece in split(body):
                        if len(piece) < 80:  # leftovers such as a lone link
                            continue
                        n += 1
                        rows.append({"id": f"{repo.split('/')[1]}/{slug}#{n}", "source": name,
                                     "title": page_title or slug, "section": heading, "url": url, "text": piece})
            for file in ("LICENSE", "LICENSE.md"):  # these licences ask for their text to be kept with copies
                reply = http.get(f"https://raw.githubusercontent.com/{repo}/{commit}/{file}")
                if reply.is_success:
                    (HERE / "licences").mkdir(exist_ok=True)
                    (HERE / "licences" / f"{repo.split('/')[1]}.txt").write_text(
                        reply.text, encoding="utf-8", newline="\n")
                    break
            else:
                raise SystemExit(f"No licence file found for {repo}")
            notes.append(f"| [{name}](https://github.com/{repo}/tree/{commit}) | {licence} | {len(pages)} |")
    with open(HERE / "passages.jsonl", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (HERE / "SOURCES.md").write_text(
        "# Where the guides come from\n\n"
        "`passages.jsonl` holds pages from these projects. They belong to their authors, not to this project, "
        "and keep their own licences. Changes made here: images, page templates and link addresses were removed, "
        "and each page was split into short passages. Every passage links to the exact version it came from. The licence texts are in `licences/`.\n\n"
        "| Source | Licence | Pages |\n|---|---|---|\n" + "\n".join(notes) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(rows)} passages from {sum(len(s[4]) for s in SOURCES)} pages")


if __name__ == "__main__":
    main()
