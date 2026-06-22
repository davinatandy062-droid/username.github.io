#!/usr/bin/env python3
"""Generic JSON question importer — reads from given path"""
import json, asyncio, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from app.database import async_session_factory
from sqlalchemy import select
from app.models import Grade, QuestionType, DifficultyLevel, KnowledgeCategory, KnowledgePoint, Question, Unit

GD = {1: "low", 2: "low", 3: "mid", 4: "mid", 5: "high", 6: "high"}
DL = {"low": "低年级", "mid": "中年级", "high": "高年级"}
TM = {"选择题": "选择题", "填空题": "填空题", "判断题": "阅读客观题"}


async def main(json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    print(f"Read {len(data)} questions")

    async with async_session_factory() as s:
        grades = {g.sort_order: g for g in (await s.execute(select(Grade))).scalars().all()}
        qtypes = {qt.name: qt for qt in (await s.execute(select(QuestionType))).scalars().all()}
        diffs = {d.name: d for d in (await s.execute(select(DifficultyLevel))).scalars().all()}
        cats = {c.name: c for c in (await s.execute(select(KnowledgeCategory))).scalars().all()}
        kps = {(kp.content, kp.category.name): kp for kp in (await s.execute(select(KnowledgePoint))).scalars().all()}
        default_unit = (await s.execute(select(Unit).limit(1))).scalar_one()

        for cn in set(item["knowledge"].split("-", 1)[0] for item in data):
            if cn not in cats:
                kc = KnowledgeCategory(name=cn, sort_order=len(cats) + 1)
                s.add(kc)
                cats[cn] = kc
        await s.flush()

        n = 0
        for item in data:
            try:
                g = grades.get(item["grade"])
                diff_key = DL.get(GD.get(item["grade"], "mid"), "中年级")
                d = diffs.get(diff_key)
                q = qtypes.get(TM.get(item["type"], "选择题"))
                if not g or not d or not q:
                    continue
                kw = item["knowledge"].split("-", 1)
                cn = kw[0]
                kt = kw[1] if len(kw) > 1 else item["knowledge"]
                c = cats.get(cn)
                if not c:
                    continue
                kk = (kt, cn)
                if kk not in kps:
                    k = KnowledgePoint(unit_id=default_unit.id, category_id=c.id,
                                       content=kt, requirement_level="识记")
                    s.add(k)
                    await s.flush()
                    kps[kk] = k
                raw = item.get("options", [])
                if isinstance(raw, list) and len(raw) > 0:
                    opts = [{"label": chr(65 + i), "text": t} for i, t in enumerate(raw)]
                else:
                    opts = {"type": "true_false"} if item["type"] == "判断题" else {"type": "fill_blank"}
                qq = Question(
                    unit_id=default_unit.id, knowledge_point_id=kps[kk].id,
                    question_type_id=q.id, difficulty_level_id=d.id,
                    stem=item["question"], options=opts,
                    answer=str(item["answer"]), score=2.0,
                    is_subjective=False, tags=[cn, item["type"], g.name],
                )
                s.add(qq)
                n += 1
                if n % 50 == 0:
                    await s.flush()
                    print(f"  ... {n}")
            except Exception as e:
                print(f"  SKIP id={item['id']}: {e}")
        await s.commit()
        print(f"Done: {n} from {os.path.basename(json_path)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.data.import_json <path>")
        sys.exit(1)
    asyncio.run(main(sys.argv[1]))
