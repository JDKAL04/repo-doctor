"""Test the code review with the real AI on files with planted bugs and clean files: python evals/code_review.py [runs] [new]

"new" uses the cases that were written after the prompts were finished, so their score is the honest one.
Uses about 6 AI requests a run. The files are shown in groups, the way a small repo would be.
"""
import asyncio
import sys
import warnings
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "evals")]
warnings.filterwarnings("ignore")
load_dotenv(ROOT / ".env")

from code_cases import CASES, HELD_OUT  # noqa: E402
from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

from reviewer import agent as agents  # noqa: E402


async def review(files: dict[str, str]) -> tuple[list[dict], list[dict]] | None:
    """(problems reported and confirmed by code, problems the doubter kept). None if the AI did not answer."""
    result = {}

    class Alone(agents.Step):
        async def _run_async_impl(self, ctx):
            async for e in agents.review_code(self, ctx, files, {"paths": sorted(files), "texts": files},
                                                 {"language": "Python", "dependency_files": {}}, [], result):
                yield e

    for a in (agents.code_reviewer, agents.doubter, agents.fact_checker):
        a.parent_agent = None
    runner = InMemoryRunner(agent=Alone(name="alone", sub_agents=[agents.code_reviewer, agents.doubter,
                                                                      agents.fact_checker]), app_name="eval")
    session = await runner.session_service.create_session(app_name="eval", user_id="u")
    async for _ in runner.run_async(user_id="u", session_id=session.id, new_message=types.Content(
            role="user", parts=[types.Part(text="go")])):
        pass
    return (result["confirmed"], result["kept"]) if "kept" in result else None


def is_the_bug(issue: dict, case: dict) -> bool:
    return bool(case["bug"]) and any(b in issue["line"] or issue["line"].strip() in b for b in [case["bug"], *case.get("also", [])])


async def main(runs: int, cases: list[dict], groups: int):
    totals = {"found": 0, "kept": 0, "false": 0, "false kept": 0}
    planted = 0
    for _ in range(runs):
        for g in range(groups):
            group = cases[g::groups]
            answer = await review({c["path"]: c["code"].lstrip() for c in group})
            if not answer:
                print("  no AI model answered for one group, so it is not counted")
                continue
            confirmed, kept = answer
            planted += sum(bool(c["bug"]) for c in group)
            for c in group:
                here = [i for i in confirmed if i["path"] == c["path"]]
                left = [i for i in kept if i["path"] == c["path"]]
                right, right_left = (any(is_the_bug(i, c) for i in issues) for issues in (here, left))
                totals["found"] += right
                totals["kept"] += right_left
                totals["false"] += sum(not is_the_bug(i, c) for i in here)
                totals["false kept"] += sum(not is_the_bug(i, c) for i in left)
                if c["bug"] and not right_left:
                    print(f"  missed    {c['path']}" + (" (found, then rejected)" if right else ""))
                for i in left:
                    if not is_the_bug(i, c):
                        print(f"  not planted  {c['path']}: {i['title']} | {i['line'].strip()} | {i['problem']}")
    print(f"\nPlanted bugs found: {totals['found']} of {planted}, still there after the second look: {totals['kept']}")
    print(f"Other problems reported: {totals['false']}, still there after the second look: {totals['false kept']}")


if __name__ == "__main__":
    new = "new" in sys.argv
    asyncio.run(main(next((int(a) for a in sys.argv[1:] if a.isdigit()), 1), HELD_OUT if new else CASES, 2 if new else 3))
