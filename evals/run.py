"""Compare the search methods on 40 questions, each asked two ways: python evals/run.py [new]

"new" uses 15 questions that were written after the search was finished, and not used to change it.

A passage counts as right if its page (and section, when one is given) is on the question's list.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fastembed.rerank.cross_encoder import TextCrossEncoder  # noqa: E402
from reviewer import search  # noqa: E402

RERANKER = TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2")


def reranked(query: str, first_stage=search.merged) -> list[int]:
    """Tested and left out of the app: it reads the top 30 with a second, slower model."""
    top = first_stage(query)[:30]
    scores = list(RERANKER.rerank(query, [search.full_text(search.passages()[i]) for i in top]))
    return [i for _, i in sorted(zip(scores, top), key=lambda pair: -pair[0])]


FILE = "new_questions.json" if "new" in sys.argv else "questions.json"
QUESTIONS = json.loads((ROOT / "evals" / FILE).read_text(encoding="utf-8"))
METHODS = {"Keywords (BM25)": search.by_keyword, "Meaning (embeddings)": search.by_meaning,
           "Both, merged": search.merged, "Keywords, then re-ordered": lambda q: reranked(q, search.by_keyword),
           "Meaning, then re-ordered": lambda q: reranked(q, search.by_meaning),
           "Both, then re-ordered": reranked}


def is_right(passage: dict, accepted: list[str]) -> bool:
    page = passage["id"].split("#")[0]
    place = f"{passage['title']} > {passage['section']}".lower()
    return any(page == a.split(":")[0] and a.partition(":")[2].lower() in place for a in accepted)


def first_right(ranking: list[int], accepted: list[str]) -> int | None:
    return next((n for n, i in enumerate(ranking[:10], 1) if is_right(search.passages()[i], accepted)), None)


def main():
    for q in QUESTIONS:  # a label that matches nothing would quietly lower every score
        for a in q["accepted"]:
            assert any(is_right(p, [a]) for p in search.passages()), f"{q['everyday']}: no passage matches {a}"
    for wording in ("everyday", "technical"):
        print(f"\n{wording.capitalize()} wording\n\n| Method | Right answer first | In the top 4 | MRR@10 |\n|---|---|---|---|")
        for name, method in METHODS.items():
            places = [first_right(method(q[wording]), q["accepted"]) for q in QUESTIONS]
            n = len(places)
            print(f"| {name} | {sum(p == 1 for p in places)}/{n} | {sum(bool(p) and p <= 4 for p in places)}/{n} "
                  f"| {sum(1 / p for p in places if p) / n:.2f} |")
            if "-v" in sys.argv:
                print(*(f"    missed: {q[wording]}" for q, p in zip(QUESTIONS, places) if not p or p > 4), sep="\n")


if __name__ == "__main__":
    main()
