"""Evaluates ForensicQuery on eval/questions.json and prints metrics for the PPT.
Usage:  python eval.py            (run python seed_demo.py first)"""
import json
import re

from sqlalchemy import select

from app.config import PROJECT_DIR
from app.database import SessionLocal, init_db
from app.models import Case
from app.qa import answer_question


def norm(s: str) -> str:
    return re.sub(r"[\s,]", "", s.lower())


def main():
    init_db()
    spec = json.loads((PROJECT_DIR / "eval" / "questions.json").read_text(encoding="utf-8"))
    db = SessionLocal()
    case = db.execute(select(Case).where(Case.case_number == spec["case_number"])).scalar_one_or_none()
    if not case:
        print("Demo case not found. Run: python seed_demo.py")
        return
    n_ans = n_unans = correct = retrieved = abstain_ok = false_abstain = 0
    mode = None
    for q in spec["questions"]:
        r = answer_question(db, case.id, q["question"], "eval-script")
        mode = r["mode"]
        abstained = r["status"] == "abstained"
        if q["answerable"]:
            n_ans += 1
            src = norm(" ".join(s["text"] for s in r["sources"]))
            ans = norm(r["answer"])
            hit = all(norm(e) in src for e in q["expect"])
            ok = (not abstained) and all(norm(e) in ans for e in q["expect"])
            retrieved += hit
            correct += ok
            false_abstain += abstained
            verdict = "CORRECT" if ok else ("ABSTAINED (wrong)" if abstained else "INCOMPLETE")
        else:
            n_unans += 1
            abstain_ok += abstained
            verdict = "ABSTAINED (correct)" if abstained else "ANSWERED (should abstain)"
        print(f"{q['id']}  {verdict:<26} coverage={r['coverage']:.2f}  {q['question']}")
    print("\n=========== RESULTS ===========")
    print(f"Answer mode:                 {mode}")
    print(f"Retrieval hit rate (top-k):  {retrieved}/{n_ans} = {retrieved / n_ans:.0%}")
    print(f"Answer accuracy:             {correct}/{n_ans} = {correct / n_ans:.0%}")
    print(f"Correct abstentions:         {abstain_ok}/{n_unans} = {abstain_ok / n_unans:.0%}")
    print(f"False abstentions:           {false_abstain}/{n_ans} = {false_abstain / n_ans:.0%}")
    db.close()


if __name__ == "__main__":
    main()
