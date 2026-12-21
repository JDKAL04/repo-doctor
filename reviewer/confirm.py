"""Check what the AI says against the repo and the guides, using ordinary code."""
import heapq
import re
from collections import Counter

from . import search
from .checks import CODE, NOT_OWN_CODE, TESTS, broken_links, hide_secrets, own_code

CODE_LIMIT = 45_000       # characters of code sent to the AI for one review
CODE_FILE_LIMIT = 10_000  # and at most this much of one file
STARTING_POINTS = re.compile(
    r"(^|/)(main|app|index|server|cli|manage|views|routes|models|api|auth|settings|__init__)\.\w+$", re.I)


def squash(text: str) -> str:
    """For comparing quotes: ignore spacing, case, and quote or code marks."""
    return re.sub(r"[\s`*_\"']+", " ", text).strip().lower()


def fitting_sources(ids: list[str], shown: list[str], topic: str) -> list[dict]:
    """The cited passages that the AI was really shown and that come up when searching for the topic."""
    about = {p["id"]: p for p in search.search(topic, 25)}
    return [{k: about[i][k] for k in ("id", "source", "title", "section", "url")}
            for i in dict.fromkeys(ids) if i in shown and i in about]


def _place(path: str, text: str, number: int, around: int = 2) -> dict:
    """Where something is, with a few lines around it to show."""
    lines = text.splitlines()
    first = max(1, number - around)
    return {"path": path, "number": number,
            "context": [[n, lines[n - 1][:300]] for n in range(first, min(len(lines), number + around) + 1)]}


def place_of(detail: str | None, files: dict) -> dict | None:
    """The first "path:line" that a check reported, with the lines around it and any secret hidden."""
    path, _, number = (detail or "").split(", ")[0].split(" and ")[0].rpartition(":")
    if path in files["texts"] and number.isdigit():
        return _place(path, hide_secrets(files["texts"][path]), int(number))
    return None


def suggestion(s: dict, report: dict, shown: list[str]) -> dict | None:
    """A README or repo suggestion, if it quotes the repo or names a failed check, and its sources fit."""
    failed = {squash(c["check"]): c["check"] for c in report["checks"] if not c["ok"]}
    text = squash(" ".join([report["readme"], report["description"] or "", *report["dependency_files"].values()]))
    quote = squash(s["evidence"])
    check = next((name for key, name in failed.items() if quote.startswith(key)), None)  # the AI may add ": false"
    sources = fitting_sources(s["sources"], shown, f"{s['title']}. {s['change']}")
    if sources and (check or (len(quote) >= 8 and quote in text)):
        if check:
            return s | {"sources": sources, "check": check, "seen": f"Check that failed: {check}", "place": None}
        first = squash(s["evidence"].strip().splitlines()[0])  # the quote may run over several lines
        number = next((n for n, line in enumerate(report["readme"].splitlines(), 1)
                       if squash(line) and (first in squash(line) or squash(line) in first)), None)
        place = _place(report["readme_path"], report["readme"], number) if number else None
        return s | {"sources": sources, "check": None, "seen": f"In the README: \"{s['evidence']}\"", "place": place}
    return None


def code_issue(s: dict, code: dict[str, str], shown: list[str]) -> dict | None:
    """A code issue, if the quoted line is really in that file. Finds the line number, and drops sources that don't fit."""
    quote = squash(s["line"])
    if len(quote) < 6 or s["path"] not in code:
        return None
    number = next((n for n, line in enumerate(code[s["path"]].splitlines(), 1) if quote in squash(line)), None)
    sources = fitting_sources(s["sources"], shown, f"{s['title']}. {s['problem']} {s['change']}")
    if number:
        return s | {"sources": sources, "check": None, "seen": f"In `{s['path']}`, line {number}: `{s['line'].strip()}`",
                    "place": _place(s["path"], code[s["path"]], number)}
    return None


def related_code(issue: dict, files: dict, most: int = 8) -> list[str]:
    """Parts of other files that use the same names as a reported problem, such as where a value is made or checked."""
    def names(text: str) -> set[str]:
        words = re.findall(r"[A-Za-z_]\w{3,}", text)
        return {part.lower() for w in words for part in [w, *re.findall(r"[A-Z]?[a-z]{4,}", w)]}

    wanted = names(f"{issue['line']} {issue['title']} {issue['problem']}")
    code = {p: t.splitlines() for p, t in files["texts"].items() if CODE.search(p) and not NOT_OWN_CODE.search(p) and not TESTS.search(p)}
    uses = Counter(w for lines in code.values() for line in lines for w in names(line) & wanted)
    scored = [(sum(1 / uses[w] ** 0.5 for w in names(line) & wanted), path, n)
              for path, lines in code.items() if path != issue["path"] for n, line in enumerate(lines) if names(line) & wanted]
    parts, covered = [], set()
    for _, path, n in heapq.nlargest(most * 3, scored):
        if (path, n) not in covered and len(parts) < most:
            near = range(max(0, n - 3), min(len(code[path]), n + 4))
            covered |= {(path, i) for i in near}
            parts.append(hide_secrets("\n".join([f"# {path}, line {near[0] + 1}", *(code[path][i][:200] for i in near)])))
    return parts


def files_beside(paths: set[str], files: dict, limit: int = 25_000) -> dict[str, str]:
    """The other code files in the same folders, smallest first: often where a value is created or checked."""
    folders = {p.rpartition("/")[0] for p in paths}
    beside = [p for p in files["texts"] if own_code(p) and p not in paths and p.rpartition("/")[0] in folders]
    found, left = {}, limit
    for path in sorted(beside, key=lambda p: len(files["texts"][p])):
        text = hide_secrets(files["texts"][path])
        if text.strip() and len(text) <= left:
            found[path] = text
            left -= len(text)
    return found


def survives(verdict: str, handled_by: str, code: str) -> bool:
    """Whether a reported problem stays. "Can't happen" only counts with a real line of the repo as proof."""
    if verdict == "can't happen":
        return len(squash(handled_by)) < 6 or squash(handled_by) not in squash(code)
    return verdict == "happens"


def pick_code(texts: dict[str, str]) -> dict[str, str]:
    """The files most worth reading, up to CODE_LIMIT: likely starting points first, then the biggest."""
    files = [p for p, t in texts.items() if own_code(p) and len(t) > 150 and max(map(len, t.splitlines())) < 2000]
    files.sort(key=lambda p: (not STARTING_POINTS.search(p), -min(len(texts[p]), CODE_FILE_LIMIT), p))
    picked, left = {}, CODE_LIMIT
    for path in files:
        text = texts[path]
        if len(text) > CODE_FILE_LIMIT:
            text = text[:text.rfind("\n", 0, CODE_FILE_LIMIT)] + "\n... the rest of this file was not read"
        if len(text) <= left:
            picked[path] = hide_secrets(text)
            left -= len(text)
    return picked


# --- Drafts -----------------------------------------------------------------------------------------

LICENCE_NAMES = re.compile(r"\b(MIT|Apache|A?GPL|LGPL|BSD|MPL|Unlicense|CC0)\b")
FACTS = [  # things that either appear in the repo or don't
    ("address", re.compile(r"(https?://[^\s)>\"'`\]]+)")),
    ("command", re.compile(r"(?:npm run|pnpm run|yarn|manage\.py|make) +(?!install\b|run\b|add\b|test\b|sure\b)([\w:.-]+)")),
    ("file", re.compile(r"(?<![\w./-])(\.?[\w-]+(?:/[\w.-]+)*\.(?:py|js|ts|tsx|json|toml|ya?ml|sh|txt|cfg|ini|env|example))\b(?!\()")),
    ("number", re.compile(r"(?<![\w.#/-])(\d[\d,]+(?:\.\d+)*|\d+(?:\.\d+)+)(?![\w/-])")),
]


COMMON_COMMANDS = re.compile(r"(git|cd|cp|copy|mkdir|source|python -m venv|python3 -m venv|\.venv|pip install|npm (ci|install|i|test|start|run))\b")  # npm run is checked above
LOCK_FILES = re.compile(r"(^|/)([^/]+\.lock|package-lock\.json|pnpm-lock\.yaml|[^/]+\.(svg|csv|ipynb|map))$")


def nearby_lines(lines: list[str], files: dict, each: int = 4) -> dict[str, list[str]]:
    """For each added line, the repo's own lines that share the most uncommon words with it."""
    split = re.compile(r"[a-z]{4,}|\d[\d.]*")
    repo = [(f"{path}: {hide_secrets(line.strip())[:200]}", set(split.findall(f"{path} {line}".lower())))
            for path, text in files["texts"].items() if not NOT_OWN_CODE.search(path) and not LOCK_FILES.search(path)
            for line in text.splitlines() if line.strip()]
    uses = Counter(word for _, words in repo for word in words)
    found = {}
    for n, line in enumerate(lines, 1):
        wanted = set(split.findall(line.lower())) & uses.keys()
        scored = [(sum(1 / uses[w] ** 0.5 for w in wanted & words), text) for text, words in repo if wanted & words]
        if scored:
            found[str(n)] = [text for _, text in heapq.nlargest(each, scored, key=lambda pair: pair[0])]
    return found


def added_lines(diff: str) -> list[str]:
    return [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++ b/")]


def provable_mistakes(draft: dict, files: dict, user_said: str) -> list[str]:
    """Claims in a draft that code can check: licence names, links, files, commands, addresses and numbers."""
    text = "\n".join(added_lines(draft["diff"]))
    removed = "\n".join(line[1:] for line in draft["diff"].splitlines() if line.startswith("-"))
    known = "\n".join([*files["paths"], *(t for p, t in files["texts"].items() if not NOT_OWN_CODE.search(p)),
                       user_said, removed, f"https://github.com/{draft['repo']}", *draft["files"]]).lower()
    found = []
    paths = [*files["paths"], *draft["files"]]
    name = LICENCE_NAMES.search(text)
    if name and name[0].lower() not in user_said.lower() and not any(re.match(r"licen[cs]e|copying", p, re.I) for p in paths):
        found.append(f"It names the {name[0]} licence, but the repo has no licence file.")
    found += [f"It links to {link}, which is not in the repo." for link in broken_links(text, paths)]
    for kind, pattern in FACTS:
        for match in pattern.finditer(text):
            fact = match[1].rstrip(".,:;/")
            if not re.search(rf"(?<!\w){re.escape(fact.lower())}(?!\w)", known):
                found.append(f"The {kind} `{fact}` appears nowhere in the repo.")
    for command in re.findall(r"`([a-z][\w.-]* [^`\n]+)`", text):  # a whole command, such as `flask db upgrade`
        if command.lower() not in known and not COMMON_COMMANDS.match(command):
            found.append(f"The command `{command}` appears nowhere in the repo.")
    return list(dict.fromkeys(found))


def unsupported_lines(lines: list[str], verdicts: list[dict], files: dict, user_said: str) -> list[str]:
    """Added lines the claim checker called unsupported, gave a made-up quote for, or skipped."""
    known = squash("\n".join([*files["paths"], *files["texts"].values(), user_said]))
    by_line = {v["line"]: v for v in verdicts}
    problems = []
    for n, line in enumerate(lines, 1):
        if not re.search(r"\w{2}", line) or re.match(r"\s*(#+ |```)", line):  # blank lines, headings and code fences
            continue
        verdict, shown = by_line.get(n), f"\"{line.strip()}\""
        if verdict is None:
            problems.append(f"{shown} (not checked)")
        elif verdict["kind"] == "unsupported":
            problems.append(shown)
        elif verdict["kind"] == "supported" and (not squash(verdict["quote"]) or squash(verdict["quote"]) not in known):
            problems.append(f"{shown} (the proof given isn't in the repo)")
    return problems
