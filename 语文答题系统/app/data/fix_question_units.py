"""
数据修复脚本：将题目按年级标签重新分配到正确的单元
"""
import asyncio
from sqlalchemy import select, and_
from app.database import async_session_factory
from app.models import Question, Unit, Semester, Grade
from app.data.seed import UNIT_DATA, GRADE_SORT

# 年级名 → 年级枚举值
GRADE_NAMES = [
    "一年级", "二年级", "三年级", "四年级", "五年级", "六年级"
]

GRADE_CN_TO_NUM = {name: i+1 for i, name in enumerate(GRADE_NAMES)}


async def fix_units():
    """根据题目tags中的年级信息，重新分配unit_id"""
    async with async_session_factory() as session:
        # 1. 获取所有单元，建立 (年级名, 册次, 单元号) → Unit 映射
        from sqlalchemy.orm import selectinload
        stmt = (
            select(Unit)
            .options(
                selectinload(Unit.semester).selectinload(Semester.grade)
            )
        )
        result = await session.execute(stmt)
        all_units = result.unique().scalars().all()

        # 按年级建立映射：年级名 → 第一单元
        grade_first_unit = {}
        for u in all_units:
            grade_name = u.semester.grade.name
            if grade_name not in grade_first_unit:
                grade_first_unit[grade_name] = u

        print("年级 → 第一单元映射:")
        for gn, u in grade_first_unit.items():
            semester_name = u.semester.name
            print(f"  {gn}{semester_name} 第{u.unit_number}单元 (id={u.id})")

        # 2. 获取所有题目
        questions = (await session.execute(select(Question))).scalars().all()
        print(f"\n总题目数: {len(questions)}")

        # 3. 统计各单元原有分布
        from collections import Counter
        old_dist = Counter()
        for q in questions:
            old_dist[q.unit_id] += 1
        print("修复前各单元题目数:")
        for uid, cnt in old_dist.most_common(10):
            unit_info = next((u for u in all_units if u.id == uid), None)
            if unit_info:
                print(f"  {unit_info.semester.grade.name}{unit_info.semester.name} 第{unit_info.unit_number}单元: {cnt}")
            else:
                print(f"  unit_id={uid}: {cnt}")

        # 4. 重新分配：根据tags中的年级信息分配到对应年级第一单元
        fixed = 0
        skipped = 0
        grade_dist = Counter()

        for q in questions:
            tags = q.tags or []
            # 从tags中提取年级
            grade_name = None
            for tag in tags:
                if tag in GRADE_NAMES:
                    grade_name = tag
                    break

            if grade_name and grade_name in grade_first_unit:
                target_unit = grade_first_unit[grade_name]
                if q.unit_id != target_unit.id:
                    q.unit_id = target_unit.id
                    fixed += 1
                grade_dist[grade_name] += 1
            else:
                # 没有年级标签的题目保持不动
                grade_dist["未分类"] += 1
                skipped += 1

        print(f"\n修复: {fixed} 题重新分配, {skipped} 题未分类")
        print("修复后各年级题目分布:")
        for gn in GRADE_NAMES:
            print(f"  {gn}: {grade_dist.get(gn, 0)} 题")
        print(f"  未分类: {grade_dist.get('未分类', 0)} 题")

        await session.commit()
        print("\n✅ 数据修复完成！")


if __name__ == "__main__":
    asyncio.run(fix_units())
