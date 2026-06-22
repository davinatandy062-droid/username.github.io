"""Full end-to-end API flow test with error handling"""
import httpx, json, asyncio

CORRECT_ANSWERS = {
    "选择题": "A",
    "填空题": "标准答案",
    "默写题": "相关古诗文内容",
    "阅读客观题": "TRUE",
    "阅读主观题": "测试答案",
    "习作题": "测试作文内容",
    "口语交际": "测试口语表达",
}


async def full_flow():
    async with httpx.AsyncClient(base_url="http://localhost:8001", timeout=30) as c:
        # Step 1: Generate exam
        print("=== Step 1: Generate Exam ===")
        r = await c.post("/api/exams/generate", json={
            "grade": "三年级", "semester": "上册", "unit_numbers": [1],
            "distribution": [
                {"category": "字词", "ratio": 0.2},
                {"category": "阅读", "ratio": 0.5},
                {"category": "习作", "ratio": 0.3},
            ],
            "total_score": 100, "question_count": 4,
            "title": "Grade 3 Unit 1 Test",
        })
        if r.status_code != 200:
            print(f"FAIL: GET /generate -> {r.status_code}: {r.text}")
            return
        exam = r.json()
        print(f"OK: Exam ID={exam['id']}, QCount={len(exam['exam_questions'])}")
        for eq in exam["exam_questions"]:
            q = eq["question"]
            qt = q.get("question_type", {})
            print(f"  Q{eq['question_number']} [{qt.get('name','?')} {eq['score']}pts] {q.get('stem','')[:50]}")

        # Step 2: Submit answers
        print("\n=== Step 2: Submit & Auto-Grade ===")
        answers = []
        for eq in exam["exam_questions"]:
            qt_name = eq["question"].get("question_type", {}).get("name", "选择题")
            # First 2 questions: submit correct answer
            ans = CORRECT_ANSWERS.get(qt_name, "test")
            if eq["question_number"] > 2:
                ans = "wrong_answer"
            answers.append({"exam_question_id": eq["id"], "student_answer": ans})

        r2 = await c.post("/api/submissions/submit", json={
            "student_name": "XiaoMing",
            "answers": answers,
        })
        if r2.status_code != 200:
            print(f"FAIL: POST /submit -> {r2.status_code}: {r2.text}")
            return
        sub = r2.json()
        print(f"OK: Sub ID={sub['id']}, Status={sub['status']}")
        print(f"  ObjScore={sub['objective_score']}, Total={sub['total_score']}")
        for a in sub["answers"]:
            st = "OK" if a["is_correct"] else ("REV" if a["needs_review"] else "ERR")
            print(f"  Q{a['exam_question_id']}: {st} score={a['score']}")

        # Step 3: Knowledge trace
        print("\n=== Step 3: Knowledge Trace ===")
        r3 = await c.get(f"/api/knowledge/trace/{sub['id']}")
        if r3.status_code != 200:
            print(f"FAIL: GET /trace -> {r3.status_code}: {r3.text}")
            return
        trace = r3.json()
        s = trace["summary"]
        print(f"OK: Wrong={s['wrong_count']}, Accuracy={s['accuracy']}%")
        print(f"  Recommendation: {s['recommendation'][:80]}")
        for w in s.get("weakest_knowledge_points", [])[:3]:
            print(f"  Weak: {w['point'][:40]} ({w['error_count']}x)")

    print("\n=== ALL E2E TESTS PASSED ===")


asyncio.run(full_flow())
