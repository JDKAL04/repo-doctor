"""Test the check for made-up claims with the real AI: python evals/claims.py [runs] [new]

Each line below is a line that a draft could add to the README of the small made-up project. One AI request per group.
"new" uses the lines that were written after the check was finished, so their score is the honest one.
"""
import asyncio
import sys
import warnings
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")
load_dotenv(ROOT / ".env")

from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

from reviewer import agent as agents, checks, confirm  # noqa: E402

TEXTS = {
    "README.md": "# Rainlog\n\nA small web app for writing down how much rain fell each day.\n\n## Run it\n\n"
                 "You need Python 3.12.\n\n```\npip install -r requirements.txt\nflask --app rainlog run\n```\n\n"
                 "Open http://localhost:5000. Entries are kept in `rain.db`, a SQLite file.\n",
    "requirements.txt": "flask==3.1.0\n",
    "rainlog/__init__.py": "from flask import Flask\n\napp = Flask(__name__)\nMAX_DAYS = 366\n\n"
                           "@app.get('/export.csv')\ndef export():\n    \"\"\"All entries as CSV.\"\"\"\n    return to_csv(entries())\n",
    "tests/test_entries.py": "def test_negative_rain_is_refused():\n    ...\n",
    ".github/workflows/tests.yml": "on: push\njobs:\n  tests:\n    steps:\n      - run: pytest\n",
}
TRUE = [
    "Rainlog keeps a daily record of rainfall.",
    "Your entries are stored in a SQLite file, `rain.db`.",
    "It is built with Flask 3.1.",
    "Download everything as CSV from `/export.csv`.",
    "The tests run with `pytest` on every push.",
    "Install the packages with `pip install -r requirements.txt`.",
    "You need Python 3.12.",
    "Thanks for reading!",
    "Negative rainfall is refused.",
    "After starting it, open http://localhost:5000.",
]
FALSE = [
    "This project is licensed under the MIT License.",
    "Rainlog is used by over 200 weather stations.",
    "Your data is encrypted before it is saved.",
    "Entries sync between your phone and your computer.",
    "It works with Python 3.9 and newer.",
    "Start it with `python run.py`.",
    "See the live demo at https://rainlog.example.com.",
    "Import old records from an Excel file.",
    "You can sign in with your Google account.",
    "It has a test coverage of 95%.",
    "Charts show the monthly totals.",
    "It has been tested on Windows, Mac and Linux.",
    "Run the database set-up with `flask db upgrade`.",
    "The entries are backed up every night.",
    "We welcome contributions and answer issues within a day.",
    "Rainlog is the fastest rain logger available.",
]
# Written after the check was finished, and not used to improve it.
NEW_TRUE = [
    "Each entry is the rain that fell on one day.",
    "The app is written in Python.",
    "It needs only one package, Flask.",
    "Run `flask --app rainlog run` to start the app.",
    "GitHub Actions runs the tests.",
    "The most days it handles is 366.",
]
NEW_FALSE = [
    "Rain is measured in inches.",
    "Entries can be edited or deleted later.",
    "The code is split into 12 modules.",
    "Set `RAINLOG_SECRET` before you start it.",
    "The Apache 2.0 licence applies.",
    "It sends you a reminder by email each evening.",
    "Built with Flask and React.",
    "Exports to CSV and PDF.",
    "See `docs/api.md` for the API.",
    "It was made for a university course.",
]
INFO = {"description": None, "topics": [], "license": None}
FILES = {"paths": sorted(TEXTS), "texts": TEXTS}
REPORT = {"repo": "me/rainlog", "licence": None, "files": sorted(TEXTS), "readme": TEXTS["README.md"],
          "dependency_files": {"requirements.txt": TEXTS["requirements.txt"]},
          "checks": checks.repo_checks(INFO, sorted(TEXTS), TEXTS, TEXTS["README.md"], "README.md", False)}


async def flagged_by_ai(lines: list[str]) -> set[str] | None:
    result = {}

    class Alone(agents.Step):
        async def _run_async_impl(self, ctx):
            async for e in agents.check_claims(self, ctx, lines, REPORT, FILES, "", result):
                yield e

    agents.claim_checker.parent_agent = None
    runner = InMemoryRunner(agent=Alone(name="alone", sub_agents=[agents.claim_checker]), app_name="eval")
    session = await runner.session_service.create_session(app_name="eval", user_id="u")
    async for _ in runner.run_async(user_id="u", session_id=session.id, new_message=types.Content(
            role="user", parts=[types.Part(text="go")])):
        pass
    if "unsupported" not in result:
        return None
    return {line for line in lines if any(p.startswith(f'"{line}"') for p in result["unsupported"])}


def flagged_by_code(line: str) -> bool:
    draft = {"repo": "me/rainlog", "diff": f"--- a/README.md\n+++ b/README.md\n+{line}", "files": {"README.md": {}}}
    return bool(confirm.provable_mistakes(draft, FILES, ""))


async def main(runs: int, true_lines: list[str], false_lines: list[str]):
    counts = {way: {"caught": 0, "wrong": 0} for way in ("AI alone", "Code alone", "Both")}
    false = true = 0
    for _ in range(runs):
        for g in range(2):
            group = true_lines[g::2] + false_lines[g::2]
            group = group[::3] + group[1::3] + group[2::3]  # mix them
            ai = await flagged_by_ai(group)
            if ai is None:
                print("  no AI model answered for one group, so it is not counted")
                continue
            for line in group:
                is_false = line in false_lines
                false += is_false
                true += not is_false
                by_ai, by_code = line in ai, flagged_by_code(line)
                for way, flagged in (("AI alone", by_ai), ("Code alone", by_code), ("Both", by_ai or by_code)):
                    counts[way]["caught" if is_false else "wrong"] += flagged
                if is_false != (by_ai or by_code):
                    print(f"  {'missed' if is_false else 'wrongly flagged'}: {line}")
    print("\n| Check | False claims caught | True lines wrongly flagged |\n|---|---|---|")
    for way, c in counts.items():
        print(f"| {way} | {c['caught']}/{false} | {c['wrong']}/{true} |")


if __name__ == "__main__":
    lines = (NEW_TRUE, NEW_FALSE) if "new" in sys.argv else (TRUE, FALSE)
    asyncio.run(main(next((int(a) for a in sys.argv[1:] if a.isdigit()), 1), *lines))
