import sys
with open('E:\\Ishraqa\\backend\\app\\seed.py', 'r', encoding='utf-8') as f:
    content = f.read()

marker = '        db.commit()\n        print("اكتملت البيانات التجريبية العربية.")'
replacement = '''        db.commit()

# ---- Phase 3: Academic Profiles ----
academic_profiles = [
    ("youth1", "الثانوية العامة", "علوم عامة", "التفوق والالتحاق بكلية الطب"),
    ("youth2", "جامعة الملك سعود", "هندسة مدنية", " becoming a civil engineer contributing to community projects"),
    ("youth3", "معهد ثانوي", "أدب وإنسانية", "إكمال الدراسة الجامعية في العلوم الإنسانية"),
    ("youth4", "جامعة أم القرى", "علوم الحاسب", "مبرمج وتطوير حلول تقنية للدعوة"),
]
for key, stage, major, goal in academic_profiles:
    exists = db.scalar(select(AcademicProfile.id).where(AcademicProfile.user_id == users[key].id))
    if not exists:
        db.add(AcademicProfile(
            user_id=users[key].id,
            school_name=stage,
            academic_stage=stage,
            major=major,
            goal_for_season=goal,
            exam_mode_active=(key in ["youth1", "youth2"]),
        ))

# ---- Phase 3: Exam Results ----
exam_results = [
    ("youth1", "Mathematics", "اختبار نهائي نهائي", 95.5, 100, date(2024, 6, 15), " ممتاز"),
    ("youth1", "Physics", "اختبار نهائي", 88.0, 100, date(2024, 6, 15), " جيد جداً"),
    ("youth2", "Mathematics", "اختبار نهائي", 82.0, 100, date(2024, 6, 15), " جيد"),
    ("youth2", "Physics", "اختبار نهائي", 78.0, 100, date(2024, 6, 15), " مقبول"),
    ("youth3", "Arabic Language", "اختبار نهائي", 75.0, 100, date(2024, 6, 15), " مقبول"),
    ("youth4", "Computer Science", "مشروع تخرُّج", 91.0, 100, date(2024, 6, 15), " ممتاز"),
]
for key, subject, exam_name, score, max_score, exam_date, notes in exam_results:
    exists = db.scalar(select(ExamResult.id).where(
        ExamResult.user_id == users[key].id,
        ExamResult.subject == subject,
        ExamResult.exam_date == exam_date,
    ))
    if not exists:
        db.add(ExamResult(
            user_id=users[key].id,
            subject=subject,
            exam_name=exam_name,
            score=score,
            max_score=max_score,
            exam_date=exam_date,
            notes=notes,
        ))

# ---- Phase 3: Weekly Study Plans ----
weekly_plans = [
    ("youth1", date(2024, 1, 1), {"mathematics": "2 hours", "physics": "1.5 hours", "quran": "1 hour"}),
    ("youth2", date(2024, 1, 1), {"engineering_math": "2 hours", "design": "1 hour", "physical_training": "1 hour"}),
    ("youth3", date(2024, 1, 1), {"arabic": "1 hour", "history": "1.5 hours", "personal_development": "1 hour"}),
    ("youth4", date(2024, 1, 1), {"programming": "2 hours", "database": "1 hour", "project_work": "1.5 hours"}),
]
for key, week_start, plan_json in weekly_plans:
    exists = db.scalar(select(WeeklyStudyPlan.id).where(
        WeeklyStudyPlan.user_id == users[key].id,
        WeeklyStudyPlan.week_start == week_start,
    ))
    if not exists:
        db.add(WeeklyStudyPlan(
            user_id=users[key].id,
            week_start=week_start,
            plan_json=str(plan_json),
            exam_mode_active=(key in ["youth1", "youth2"]),
        ))

# ---- Phase 3: Admin Roles & Tasks ----
admin_tasks = [
    ("youth1", "educator", "مسؤول متابعة", "متابعةAttendance والالتزام بالصلوات", date(2024, 2, 1), "in_progress", 85.0),
    ("youth2", "educator", "منسق مبادرة", "تنظيم مبادرة service_week", date(2024, 2, 15), "pending", None),
    ("youth3", "educator", "مسؤول تنظيم", "اللوجستية للرحلات الخارجية", date(2024, 3, 1), "pending", None),
    ("youth4", "educator", "مسؤول توثيق", "تسجيل وتقييم الأنشطة", date(2024, 3, 15), "completed", 92.0),
]
for key, assigned_by, role_title, task_desc, due_date, completion_status, discipline_score in admin_tasks:
    exists = db.scalar(select(AdminRolesTask.id).where(
        AdminRolesTask.youth_id == users[key].id,
        AdminRolesTask.role_title == role_title,
    ))
    if not exists:
        ab_id = users[assigned_by].id if assigned_by in users else None
        db.add(AdminRolesTask(
            youth_id=users[key].id,
            assigned_by=ab_id,
            role_title=role_title,
            task_description=task_desc,
            due_date=due_date,
            completion_status=completion_status,
            discipline_score=discipline_score,
        ))

# ---- Phase 3: Educator Followup Records ----
followup_records = [
    ("educator", "sector_supervisor", date(2024, 1, 15), "التوازن جيد pero يحتاج لتقدير أكبر للنقاط الروحية", "ورش عمل حول القيادة", "زيادة التواصل مع الآباء", "خطة شهرية لمتابعة التحصيل الدراسي"),
    ("educator", "branch_supervisor", date(2024, 2, 10), "التزام عالٍ بالصلاة لكن يحتاج لمراجعة دراسية", "تدريب على الإرشاد النفسي", "انشغال الشباب بمشاريع المجتمع", "جلسات فردية دورية كل أسبوعين"),
]
for key, supervisor_id, session_date, self_balance, training_needs, group_challenges, action_plan in followup_records:
    exists = db.scalar(select(EducatorFollowupRecord.id).where(
        EducatorFollowupRecord.educator_id == users["educator"].id,
        EducatorFollowupRecord.session_date == session_date,
    ))
    if not exists:
        db.add(EducatorFollowupRecord(
            educator_id=users["educator"].id,
            supervisor_id=users[supervisor_id].id if supervisor_id in users else "",
            session_date=session_date,
            self_balance_notes=self_balance,
            training_needs=training_needs,
            group_challenges=group_challenges,
            action_plan=action_plan,
        ))

db.commit()
print("اكتملت البيانات التجريبية للمرحلة الثالثة.")
'''

new_content = content.replace(marker, replacement)
with open('E:\\Ishraqa\\backend\\app\\seed.py', 'w', encoding='utf-8') as f:
    f.write(new_content)
print('Done!')