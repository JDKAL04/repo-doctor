"""Facts about a repo that code can work out, so the AI doesn't have to guess them."""
import ast
import re
import sys
import warnings
from urllib.parse import unquote

CODE = re.compile(r"\.(py|js|jsx|mjs|cjs|ts|tsx|java|kt|go|rs|rb|php|cs|c|cc|cpp|h|hpp|swift|scala|sh|vue|svelte)$", re.I)
TESTS = re.compile(r"(^|/)(tests?|__tests__|spec|e2e|fixtures?)/|(^|/)(test_[^/]+|conftest)\.py$|[._-]tests?\.\w+$|\.spec\.\w+$")
# Code that somebody else wrote, or that a tool made.
NOT_OWN_CODE = re.compile(r"(^|/)(node_modules|vendor|third_party|dist|build|\.venv|venv|site-packages|migrations|generated)/"
                          r"|\.min\.|\.d\.ts$|\.config\.\w+$|(^|/)(jquery|bootstrap)[^/]*$", re.I)
JUNK = re.compile(r"(^|/)(node_modules|__pycache__|\.venv|venv)/|\.(pyc|class|exe|dll)$")
SECRET_FILES = re.compile(r"(^|/)(\.env(\.(local|production))?|id_rsa|[^/]+\.pem)$")

KNOWN_KEYS = re.compile(
    r"\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_\w{30,}|\bAIza[\w-]{35}|\bsk-[\w-]{30,}"
    r"|\bxox[abprs]-[\w-]{10,}|\bsk_live_\w{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
NAMED_SECRET = re.compile(
    r"""(?ix)\b[\w-]*(?:password|passwd|secret(?:_?key)?|api_?key|access_?token|auth_?token)["']?\s*[:=]\s*["']([^"'\s]{8,})["']""")
PLACEHOLDER = re.compile(r"(?i)your|example|change|placeholder|dummy|test|demo|sample|xxx|\*\*\*|insecure|<|\$\{|\{\{|process\.env|^[a-z_.-]+$")
LOCAL_PATH = re.compile(r"[A-Za-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)\w+|(?<![\w.])/(?:Users|home)/(?!runner\b|user\b|app\b|node\b)\w+/")
EMPTY_CATCH = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}")


def own_code(path: str) -> bool:
    return bool(CODE.search(path)) and not NOT_OWN_CODE.search(path) and not TESTS.search(path)


def is_secret(line: str) -> bool:
    named = NAMED_SECRET.search(line)
    return bool(KNOWN_KEYS.search(line)) or bool(named and not PLACEHOLDER.search(named[1]))


def hide_secrets(text: str) -> str:
    """Take out anything that looks like a key or password, so it is never sent to an AI model or shown."""
    text = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", "[hidden]", text, flags=re.S)
    text = KNOWN_KEYS.sub("[hidden]", text)
    return NAMED_SECRET.sub(lambda m: m[0] if PLACEHOLDER.search(m[1]) else m[0].replace(m[1], "[hidden]"), text)


def _swallowed_and_debug(path: str, text: str) -> tuple[list[int], list[int]]:
    """Lines where any error is caught and nothing is done about it, and lines that switch debug mode on."""
    if not path.endswith(".py"):
        return [text.count("\n", 0, m.start()) + 1 for m in EMPTY_CATCH.finditer(text)], []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return [], []
    swallowed, debug = [], []

    def is_true(node) -> bool:
        return isinstance(node, ast.Constant) and node.value is True

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            anything = node.type is None or getattr(node.type, "id", "") in ("Exception", "BaseException")
            if anything and all(isinstance(n, ast.Pass) for n in node.body):
                swallowed.append(node.lineno)
        elif isinstance(node, ast.Assign) and is_true(node.value):
            if any(getattr(t, "id", "") == "DEBUG" for t in node.targets):
                debug.append(node.lineno)
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "run":
            if any(k.arg == "debug" and is_true(k.value) for k in node.keywords):
                debug.append(node.lineno)
    return swallowed, debug


def code_checks(texts: dict[str, str]) -> list[tuple[str, list[str]]]:
    """(check, ["path:line", ...] where it fails) for the repo's own code, not its tests."""
    secrets, local, swallowed, debug = [], [], [], []
    for path, text in texts.items():
        if not own_code(path):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if len(line) > 1000:
                continue
            if is_secret(line):
                secrets.append(f"{path}:{n}")
            if LOCAL_PATH.search(line) and not line.lstrip().startswith(("#", "//", "*")):
                local.append(f"{path}:{n}")
        for found, lines in zip((swallowed, debug), _swallowed_and_debug(path, text)):
            found += [f"{path}:{n}" for n in lines]
    return [("No keys or passwords in the code", secrets), ("No paths from one person's computer", local),
            ("Errors are not silently ignored", swallowed), ("Debug mode is not switched on", debug)]


def needs_packages(paths: list[str], texts: dict[str, str]) -> bool:
    """Whether the repo's Python code imports anything that Python doesn't come with. Assumed for other languages."""
    code = {p: t for p, t in texts.items() if CODE.search(p) and not NOT_OWN_CODE.search(p)}
    if not code or any(not p.endswith(".py") for p in code):
        return bool(code)
    own = {part.removesuffix(".py") for p in paths for part in p.split("/")}
    for text in code.values():
        for name in re.findall(r"^\s*(?:from|import)\s+(\w+)", text, re.M):
            if name not in sys.stdlib_module_names and name not in own:
                return True
    return False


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


def main_language(paths: list[str]) -> str | None:
    """The three languages that the guides have special advice for."""
    counts = {name: sum(p.endswith(ends) and not NOT_OWN_CODE.search(p) for p in paths) for name, ends in {
        "Python": (".py",), "JavaScript": (".js", ".jsx", ".mjs"), "TypeScript": (".ts", ".tsx")}.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def repo_checks(info: dict | None, paths: list[str], texts: dict[str, str], readme: str, readme_path: str | None,
                has_release: bool) -> list[dict]:
    headings = " ".join(re.findall(r"^#+\s*(.+)$", readme, re.M)).lower()
    secret = [p for p in paths if SECRET_FILES.search(p) and not TESTS.search(p)]
    junk = [p for p in paths if JUNK.search(p)]
    broken = broken_links(readme, paths) if readme_path and "/" not in readme_path else []

    def has(pattern: str) -> bool:
        return any(re.search(pattern, p, re.I) for p in paths)

    only_api_knows = info is None  # GitHub's limit was reached, so these can't be checked now
    info = info or {}
    results = [
        ("Has a README", bool(readme), ""),
        ("README has install or run steps", bool(re.search(r"install|setup|set up|getting started|run|quick ?start|download", headings)), ""),
        ("README has a picture", bool(re.search(r"!\[|<img", readme)), ""),
        ("README links to files that exist", not broken, ", ".join(broken[:10])),
        ("Has a repo description", bool(info.get("description")), ""),
        ("Has topics", bool(info.get("topics")), ""),
        ("Has a licence", bool(info.get("license")) or has(r"^(licen[cs]e|copying)"), ""),
        ("Has tests", any(TESTS.search(p) for p in paths), ""),
        ("Runs checks automatically", has(r"^\.github/workflows/.+\.ya?ml$"), ""),
        ("Lists its dependencies", not needs_packages(paths, texts) or has(r"(^|/)(package\.json|pyproject\.toml|requirements[^/]*\.txt|setup\.py|environment\.ya?ml"
                                       r"|Pipfile|Cargo\.toml|go\.mod|pom\.xml|build\.gradle(\.kts)?|Gemfile|composer\.json|[^/]+\.csproj)$"), ""),
        ("Has a contributing guide", has(r"^(docs/|\.github/)?contributing"), ""),
        ("Has a security policy", has(r"^(docs/|\.github/)?security\."), ""),
        ("Has a release", has_release, ""),
        ("No secret files", not secret, ", ".join(secret[:10])),
        ("No installed packages or built files", not junk, f"{len(junk)} files, such as {junk[0]}" if junk else ""),
    ]
    results += [(name, not places, ", ".join(places[:5]) + (f" and {len(places) - 5} more" if len(places) > 5 else ""))
                for name, places in code_checks(texts)]
    if only_api_knows:
        results = [r for r in results if r[0] not in ("Has a repo description", "Has topics", "Has a release")]
    return [{"check": name, "ok": ok, **({"detail": detail} if detail else {})} for name, ok, detail in results]
