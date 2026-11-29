import os
import json
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    AcademicProfile,
    AdminRolesTask,
    Badge,
    BrotherhoodInteraction,
    CurriculumCourse,
    CurriculumLesson,
    DailyWorshipLog,
    Domain,
    EducatorFollowupRecord,
    EducationalStage,
    ExamResult,
    OrganizationalUnit,
    ParentStudentLink,
    PointsLedger,
    ReformerCompassLog,
    RewardItem,
    RewardRedemption,
    ScheduleEvent,
    ShariaQABank,
    UserProfile,
    UserBadge,
    UnitSupervisorAssignment,
    WeeklyStudyPlan,
    ZadDailyItem,
)

DEMO_PASSWORD = os.getenv("ISHRAQA_DEMO_PASSWORD", "IshraqaDemo!2026")
DOMAINS = [
    "الإيماني والشرعي", "التعليم الأكاديمي", "الثقافة والفكر", "التنمية والمهارات",
    "الوعي الاقتصادي وريادة الأعمال", "الاجتماعي والقيادي", "النشاط الرياضي",
]
STAGES = [
    ("تمهيدي", "المرحلة التمهيدية", "preparatory"),
    ("ثانوي", "المرحلة الثانوية", "secondary"),
    ("جامعي", "المرحلة الجامعية", "university"),
    ("خريجون", "مرحلة الخريجين", "graduate"),
]
COURSES = [
    ("aqeedah", "مدخل إلى العقيدة", "أسس الإيمان ومعانيه"),
    ("seerah", "من هدي السيرة", "مواقف تربوية من السيرة النبوية"),
    ("fiqh", "فقه العبادات", "أحكام العبادات وآدابها"),
    ("tafseer", "مفاتيح التدبر", "مدخل تربوي إلى تدبر القرآن"),
    ("hadith", "جوامع الكلم", "أحاديث جامعة لبناء السلوك"),
    ("intellectual_cultural", "وعي وفكر", "قراءة واعية للواقع والثقافة"),
    ("transactions_acumen", "فقه التعامل", "مهارات التعامل والفطنة"),
    ("personal_skills", "مهارات القائد", "التخطيط والتواصل والمسؤولية"),
]


def _new_id() -> str:
    return str(uuid4())


def seed() -> None:
    with SessionLocal() as db:
        domain_by_name = {item.name: item for item in db.scalars(select(Domain)).all()}
        for index, name in enumerate(DOMAINS, start=1):
            if name not in domain_by_name:
                item = Domain(name=name, order_index=index)
                db.add(item)
                domain_by_name[name] = item

        stage_by_key: dict[str, EducationalStage] = {}
        existing_stages = {item.name: item for item in db.scalars(select(EducationalStage)).all()}
        for index, (name, description, key) in enumerate(STAGES, start=1):
            stage = existing_stages.get(name)
            if stage is None:
                stage = EducationalStage(name=name, description=description, order_index=index)
                db.add(stage)
            stage_by_key[key] = stage

        sector = db.scalar(select(OrganizationalUnit).where(
            OrganizationalUnit.name == "قطاع النور", OrganizationalUnit.unit_type == "sector"
        )) or OrganizationalUnit(id=_new_id(), name="قطاع النور", unit_type="sector")
        sector.parent_id = None
        sector.status = "active"
        db.add(sector)
        db.flush()
        branch = db.scalar(select(OrganizationalUnit).where(
            OrganizationalUnit.name == "شعبة الارتقاء", OrganizationalUnit.unit_type == "branch"
        )) or OrganizationalUnit(id=_new_id(), name="شعبة الارتقاء", unit_type="branch", parent_id=sector.id)
        branch.parent_id = sector.id
        branch.status = "active"
        db.add(branch)
        db.flush()
        second_branch = db.scalar(select(OrganizationalUnit).where(
            OrganizationalUnit.name == "شعبة البناء", OrganizationalUnit.unit_type == "branch"
        )) or OrganizationalUnit(
            id=_new_id(), name="شعبة البناء", unit_type="branch", parent_id=sector.id
        )
        second_branch.parent_id = sector.id
        second_branch.status = "active"
        db.add(second_branch)
        db.flush()
        group = db.scalar(select(OrganizationalUnit).where(
            OrganizationalUnit.name == "مجموعة الفاروق", OrganizationalUnit.unit_type == "group"
        )) or OrganizationalUnit(id=_new_id(), name="مجموعة الفاروق", unit_type="group", parent_id=branch.id)
        group.parent_id = branch.id
        group.status = "active"
        db.add(group)
        db.flush()
        group_names = [
            "مجموعة الفاروق", "مجموعة الصديق", "مجموعة النور", "مجموعة الهدى",
            "مجموعة الإحسان", "مجموعة البصيرة", "مجموعة الريادة", "مجموعة الأثر",
        ]
        groups = [group]
        for index, group_name in enumerate(group_names[1:], start=2):
            parent_branch = branch if index <= 5 else second_branch
            extra_group = db.scalar(select(OrganizationalUnit).where(
                OrganizationalUnit.name == group_name,
                OrganizationalUnit.unit_type == "group",
            ))
            if extra_group is None:
                extra_group = OrganizationalUnit(
                    id=_new_id(), name=group_name, unit_type="group", parent_id=parent_branch.id,
                )
            extra_group.parent_id = parent_branch.id
            extra_group.status = "active"
            db.add(extra_group)
            groups.append(extra_group)
        db.flush()
        sector_id, branch_id, group_id = sector.id, branch.id, group.id

        accounts = [
            ("general", "أحمد عبد الرحمن", "general_supervisor", None, None, "general@ishraqa-demo.com"),
            ("sector", "محمود إبراهيم", "sector_supervisor", sector_id, None, "sector@ishraqa-demo.com"),
            ("branch", "إبراهيم ناصر", "branch_supervisor", branch_id, None, "branch@ishraqa-demo.com"),
            ("branch2", "سامي فؤاد", "branch_supervisor", second_branch.id, None, "branch2@ishraqa-demo.com"),
            ("educator", "يوسف خالد", "educator", group_id, None, "educator@ishraqa-demo.com"),
            ("youth1", "عمر محمود", "youth", group_id, "preparatory", "omar@ishraqa-demo.com"),
            ("youth2", "عبدالله سامي", "youth", group_id, "secondary", "abdullah@ishraqa-demo.com"),
            ("youth3", "يحيى حسن", "youth", group_id, "university", "yahya@ishraqa-demo.com"),
            ("youth4", "سلمان فؤاد", "youth", group_id, "graduate", "salman@ishraqa-demo.com"),
            ("parent", "خالد محمود", "parent", None, None, "parent@ishraqa-demo.com"),
            ("reviewer", "عبدالرحمن علي", "sharia_reviewer", None, None, "reviewer@ishraqa-demo.com"),
        ]
        if not db.scalar(select(UserProfile.id).where(
            UserProfile.role == "super_admin"
        )):
            accounts.append(("admin", "إدارة إشراقة", "super_admin", None, None, "admin@ishraqa-demo.com"))
        for index, extra_group in enumerate(groups[1:], start=2):
            accounts.append((
                f"educator{index}",
                f"مربي {extra_group.name}",
                "educator",
                extra_group.id,
                None,
                f"educator{index}@ishraqa-demo.com",
            ))
        users: dict[str, UserProfile] = {}
        for username, full_name, role, unit_id, stage_key, email in accounts:
            user = db.scalar(select(UserProfile).where(UserProfile.username == username))
            if user is None:
                user = UserProfile(
                    id=_new_id(),
                    full_name=full_name,
                    username=username,
                    email=email,
                    phone="201000000000" if username == "parent" else None,
                    password_hash=hash_password(DEMO_PASSWORD),
                    role=role,
                    unit_id=unit_id,
                    stage=stage_key,
                    stage_id=stage_by_key[stage_key].id if stage_key else None,
                    link_code=_new_id()[:8].upper() if role == "youth" else None,
                )
                db.add(user)
            elif user.email.endswith("@example.test"):
                user.email = email
            users[username] = user
        db.flush()

        users["parent"].phone = users["parent"].phone or "201000000000"
        pending_youth = db.scalar(
            select(UserProfile).where(UserProfile.username == "pending_youth")
        )
        if pending_youth is None:
            pending_youth = UserProfile(
                id=_new_id(),
                full_name="مروان خالد",
                username="pending_youth",
                email="pending_youth@ishraqa-demo.com",
                phone=None,
                guardian_phone=users["parent"].phone,
                password_hash=hash_password(DEMO_PASSWORD),
                role="youth",
                unit_id=group_id,
                stage="secondary",
                stage_id=stage_by_key["secondary"].id,
                link_code=_new_id()[:8].upper(),
                status="pending",
            )
            db.add(pending_youth)
        elif pending_youth.status == "pending":
            pending_youth.guardian_phone = users["parent"].phone
        users["pending_youth"] = pending_youth
        db.flush()

        sector.supervisor_id = users["sector"].id
        branch.supervisor_id = users["branch"].id
        second_branch.supervisor_id = users["branch2"].id
        group.educator_id = users["educator"].id
        group.supervisor_id = users["educator"].id
        for index, extra_group in enumerate(groups[1:], start=2):
            extra_group.educator_id = users[f"educator{index}"].id
            extra_group.supervisor_id = users[f"educator{index}"].id
        assignment_groups = [
            (extra_group, users["branch"])
            for extra_group in groups[:5]
        ] + [
            (extra_group, users["branch2"])
            for extra_group in groups[5:]
        ]
        for assigned_unit, supervisor in assignment_groups:
            assignment = db.scalar(select(UnitSupervisorAssignment).where(
                UnitSupervisorAssignment.unit_id == assigned_unit.id,
                UnitSupervisorAssignment.user_id == supervisor.id,
            ))
            if assignment is None:
                db.add(UnitSupervisorAssignment(
                    id=f"seed-{supervisor.username}-{assigned_unit.id}"[:36],
                    unit_id=assigned_unit.id,
                    user_id=supervisor.id,
                    created_by=users["general"].id,
                ))
        for key in ("youth1", "youth2", "youth3", "youth4"):
            link = db.scalar(select(ParentStudentLink).where(
                ParentStudentLink.parent_id == users["parent"].id,
                ParentStudentLink.student_id == users[key].id,
            ))
            if link is None:
                db.add(ParentStudentLink(
                    parent_id=users["parent"].id,
                    student_id=users[key].id,
                    link_code=users[key].link_code or "",
                    relationship="ولي أمر",
                    status="active",
                    visibility_settings_json='{"attendance":true,"worship":false,"academic":true,"quran":true,"mutun":true,"compass":true,"brotherhood":true}',
                ))

        track_lessons = [
            "مفهوم وأثر", "تطبيق عملي", "أسئلة للمراجعة",
        ]
        for order, (track, title, description) in enumerate(COURSES, start=1):
            course = db.scalar(select(CurriculumCourse).where(CurriculumCourse.track == track))
            if course is None:
                course = CurriculumCourse(
                    title=title, track=track, description=description,
                    stage_id=stage_by_key["secondary"].id, order_index=order,
                    educator_guide_json='{"مدة_مقترحة":"30 دقيقة","أسلوب":"حوار ومشاركة"}',
                )
                db.add(course)
            else:
                course.title = title
                course.description = description
                course.order_index = order
                course.educator_guide_json = '{"مدة_مقترحة":"30 دقيقة","أسلوب":"حوار ومشاركة"}'
            db.flush()
            for lesson_order, lesson_title in enumerate(track_lessons, start=1):
                full_title = f"{title}: {lesson_title}"
                lesson = db.scalar(select(CurriculumLesson).where(
                    CurriculumLesson.course_id == course.id,
                    CurriculumLesson.title == full_title,
                ))
                if lesson is None:
                    lesson = CurriculumLesson(course_id=course.id, title=full_title)
                    db.add(lesson)
                lesson.description = description
                lesson.daily_benefit = "اختر خطوة عملية صغيرة تطبق معنى الدرس اليوم."
                lesson.content = lesson.content or description
                lesson.order_index = lesson_order
                lesson.educator_guide_json = json.dumps({
                    "افتتاح": "سؤال تمهيدي",
                    "سؤال_نقاش": "كيف نترجم الفكرة إلى سلوك؟",
                    "إسقاط_عملي": "اتفقوا على تطبيق عملي ومراجعته في اللقاء القادم.",
                }, ensure_ascii=False)

        today = date.today()
        domain = domain_by_name[DOMAINS[0]]
        daily_materials = [
            (
                "نية اليوم وأثره", "educational_benefit",
                "اختر اليوم عملًا صغيرًا نافعًا، وأتمّه بإتقان.",
                "الاستمرار على الخطوات الصغيرة يعين على بناء العادات النافعة.",
                "اكتب عملًا واحدًا ستنجزه اليوم، ثم راجع أثره مساءً.",
            ),
            (
                "وقفة للتأمل", "reflection_question",
                "ما الأثر الطيب الذي تستطيع أن تتركه اليوم في أسرتك أو مجموعتك؟",
                "التأمل يحول المعاني إلى خطوات عملية قريبة.",
                "اختر شخصًا واحدًا واسأله كيف يمكنك مساعدته هذا الأسبوع.",
            ),
        ]
        for title, content_type, main_text, explanation, application in daily_materials:
            item = db.scalar(select(ZadDailyItem).where(
                ZadDailyItem.target_date == today,
                ZadDailyItem.title == title,
            ))
            if item is None:
                db.add(ZadDailyItem(
                    target_date=today,
                    domain_id=domain.id,
                    content_type=content_type,
                    title=title,
                    main_text=main_text,
                    explanation=explanation,
                    practical_application=application,
                    verified_source="مادة تربوية تجريبية لإشراقة",
                    points_reward=2 if content_type == "educational_benefit" else 1,
                    status="approved",
                ))

        now = datetime.now(timezone.utc)
        upcoming_event = db.scalar(select(ScheduleEvent.id).where(
            ScheduleEvent.title == "لقاء إشراقة الأسبوعي",
            ScheduleEvent.status == "active",
            ScheduleEvent.end_time >= now,
        ))
        if not upcoming_event:
            db.add(ScheduleEvent(
                org_unit_id=group.id,
                title="لقاء إشراقة الأسبوعي",
                event_type="weekly_meeting",
                start_time=now + timedelta(days=2),
                end_time=now + timedelta(days=2, hours=2),
                required_tools_json='["المصحف","الدفتر","القلم"]',
            ))
        seeded_badges = {}
        for track, name, description in [
            ("worship_mosque", "ثبات اليوم", "مواظبة متوازنة على العبادات والمسجد."),
            ("academic_admin", "همة منضبطة", "الالتزام بالمواعيد والمسؤوليات."),
            ("quran_sciences", "طالب علم", "المداومة على القرآن والمتون والمراجعة."),
            ("brotherhood_compass", "صاحب أثر", "مبادرة نافعة وإحسان إلى الآخرين."),
        ]:
            badge = db.scalar(select(Badge).where(Badge.name == name))
            if badge is None:
                badge = Badge(name=name, track=track, description=description, threshold_points=10)
                db.add(badge)
            seeded_badges[name] = badge

        reward_examples = [
            ("أولوية اختيار نشاط", "اختر نشاطًا مناسبًا لمجموعتك بمرافقة المربي.", "امتياز معنوي", 5, None),
            ("كتاب تربوي", "كتاب مختار يدعم القراءة والتفكير المتوازن.", "كتاب", 10, 8),
            ("أداة دراسية", "أداة تساعدك على تنظيم المذاكرة أو المبادرة.", "أداة تعليمية", 15, 6),
            ("شهادة تميز", "شهادة تقدير عند اعتماد المربي أو المشرف.", "تكريم", 20, None),
        ]
        for title, description, category, point_cost, stock in reward_examples:
            reward = db.scalar(select(RewardItem).where(RewardItem.title == title))
            if reward is None:
                db.add(RewardItem(
                    title=title, description=description, category=category,
                    point_cost=point_cost, stock_remaining=stock,
                ))

        point_examples = [
            ("youth1", "worship_mosque", "ثبات اليوم", "worship_mosque"),
            ("youth2", "quran_sciences", "مراجعة المتون", "quran_sciences"),
            ("youth3", "academic_admin", "إنجاز دراسي", "academic_admin"),
            ("youth4", "brotherhood_compass", "أثر أخوي", "brotherhood_compass"),
        ]
        for key, reference_suffix, reason, track in point_examples:
            reference = f"seed-demo-{reference_suffix}"
            point = db.scalar(select(PointsLedger).where(PointsLedger.reference_id == reference))
            if point is None:
                point = PointsLedger(
                    user_id=users[key].id,
                    points=12,
                    track=track,
                    reason=reason,
                    reference_id=reference,
                    created_by=users["educator"].id,
                )
                db.add(point)
            badge_name = {
                "worship_mosque": "ثبات اليوم",
                "quran_sciences": "طالب علم",
                "academic_admin": "همة منضبطة",
                "brotherhood_compass": "صاحب أثر",
            }[track]
            db.flush()
            badge = seeded_badges[badge_name]
            user_badge = db.scalar(select(UserBadge).where(
                UserBadge.user_id == users[key].id,
                UserBadge.badge_id == badge.id,
            ))
            if user_badge is None:
                db.add(UserBadge(user_id=users[key].id, badge_id=badge.id, awarded_by=users["educator"].id))

        interaction_examples = [
            ("youth1", "youth2", "dua", "أسأل الله أن يبارك في وقتك ويشرح صدرك."),
            ("youth2", "educator", "check_in", "أطمئن على المجموعة قبل لقاء هذا الأسبوع."),
            ("youth3", "educator", "support_request", "أمر بضغط دراسي وأحتاج إلى من يسمعني."),
            ("educator", "youth4", "congrats", "مبارك إنجازك في المشروع، نفع الله بك."),
        ]
        for sender_key, receiver_key, interaction_type, message in interaction_examples:
            exists = db.scalar(select(BrotherhoodInteraction.id).where(
                BrotherhoodInteraction.sender_id == users[sender_key].id,
                BrotherhoodInteraction.receiver_id == users[receiver_key].id,
                BrotherhoodInteraction.interaction_type == interaction_type,
                BrotherhoodInteraction.message == message,
            ))
            if exists is None:
                db.add(BrotherhoodInteraction(
                    sender_id=users[sender_key].id,
                    receiver_id=users[receiver_key].id,
                    interaction_type=interaction_type,
                    message=message,
                    created_by=users[sender_key].id,
                ))

        qa_examples = [
            (
                "كيف أوازن بين وردي اليومي والدراسة وقت الامتحانات؟",
                "اختر وردًا يسيرًا ثابتًا، ونظّم وقت الدراسة والراحة، واستعن بالمربي عند الحاجة.",
                "approved", "youth1",
            ),
            (
                "ما أفضل طريقة للتعامل مع خلاف بين صديقين؟",
                None, "pending_review", "educator",
            ),
        ]
        for question, answer, review_status, submitter_key in qa_examples:
            entry = db.scalar(select(ShariaQABank).where(ShariaQABank.question == question))
            if entry is None:
                db.add(ShariaQABank(
                    question=question,
                    answer=answer,
                    submitted_by=users[submitter_key].id,
                    review_status=review_status,
                    reviewed_by=users["reviewer"].id if review_status == "approved" else None,
                    domain_id=domain.id,
                ))

        redemption_reward = db.scalar(select(RewardItem).where(RewardItem.title == "أولوية اختيار نشاط"))
        if redemption_reward is not None and db.scalar(select(RewardRedemption.id).where(
            RewardRedemption.id == "seed-redemption-youth1",
        )) is None:
            db.add(RewardRedemption(
                id="seed-redemption-youth1",
                user_id=users["youth1"].id,
                reward_id=redemption_reward.id,
                point_cost=redemption_reward.point_cost,
                request_note="أود المساعدة في اختيار نشاط نافع للمجموعة.",
                created_by=users["youth1"].id,
            ))

        for key in ("youth1", "youth2", "youth3", "youth4"):
            worship = db.scalar(select(DailyWorshipLog.id).where(
                DailyWorshipLog.user_id == users[key].id, DailyWorshipLog.log_date == today
            ))
            if not worship:
                db.add(DailyWorshipLog(
                    user_id=users[key].id,
                    log_date=today,
                    fajr="mosque", dhuhr="on_time", asr="on_time", maghrib="missed", isha="missed",
                    duha=(key == "youth1"), rawatib=True, witr_qiyam=False,
                    morning_adhkar=True, evening_adhkar=False, quran_wird="صفحتان",
                    created_by=users["educator"].id,
                ))
        compass_examples = [
            ("youth1", "self_righteousness", "helping_peer", "مراجعة ورد القرآن", "ثبت على ورد يومي قصير."),
            ("youth2", "reforming_others", "helping_peer", "مساندة زميل", "ساعد زميلًا على تنظيم خطة مذاكرته."),
        ]
        for key, pillar, category, title, impact in compass_examples:
            exists = db.scalar(select(ReformerCompassLog.id).where(
                ReformerCompassLog.user_id == users[key].id,
                ReformerCompassLog.log_date == today,
                ReformerCompassLog.title == title,
            ))
            if not exists:
                db.add(ReformerCompassLog(
                    user_id=users[key].id, log_date=today, pillar=pillar,
                    category=category, title=title, impact_details=impact,
                ))
        db.commit()

        seed_phase_three()
        print(f"كلمة المرور الموحدة: {DEMO_PASSWORD}")
        print("الحسابات: admin, general, sector, branch, branch2, educator, educator2–educator8, youth1–youth4, pending_youth, parent, reviewer")


def seed_phase_three() -> None:
    with SessionLocal() as db:
        users = {
            user.username: user
            for user in db.scalars(select(UserProfile)).all()
            if user.username in {
                "general", "sector", "branch", "educator",
                "youth1", "youth2", "youth3", "youth4", "parent", "reviewer",
            }
        }
        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        profiles = [
            ("youth1", "الثانوية العامة", "علمي علوم / طب", "التفوق والالتحاق بكلية الطب", True),
            ("youth2", "الثانوية العامة", "علمي رياضة / هندسة", "التفوق في الرياضيات والهندسة", True),
            ("youth3", "المرحلة الجامعية", "العلوم الإنسانية", "إكمال الدراسة الجامعية بأثر مجتمعي", False),
            ("youth4", "المرحلة الجامعية", "علوم الحاسب", "تطوير حلول تقنية نافعة", False),
        ]
        for key, stage, major, goal, exam_mode in profiles:
            user = users.get(key)
            if user is None:
                continue
            profile = db.scalar(select(AcademicProfile).where(AcademicProfile.user_id == user.id))
            if profile is None:
                db.add(AcademicProfile(
                    user_id=user.id,
                    school_name=stage,
                    academic_stage=stage,
                    major=major,
                    goal_for_season=goal,
                    exam_mode_active=exam_mode,
                ))
            else:
                profile.school_name = profile.school_name or stage
                profile.major = profile.major or major
                profile.goal_for_season = profile.goal_for_season or goal
                profile.exam_mode_active = exam_mode

        exam_results = [
            ("youth1", "الرياضيات", "اختبار شهري", 95, 100, "أداء متميز في حل المسائل"),
            ("youth1", "الفيزياء", "اختبار شهري", 88, 100, "مراجعة قوانين الحركة"),
            ("youth2", "الرياضيات", "اختبار شهري", 82, 100, "تحسن في الجبر"),
            ("youth2", "الفيزياء", "اختبار شهري", 78, 100, "خطة مراجعة أسبوعية"),
            ("youth3", "اللغة العربية", "تقييم فصلي", 75, 100, "التركيز على الكتابة"),
            ("youth4", "علوم الحاسب", "مشروع تطبيقي", 91, 100, "مشروع متميز"),
        ]
        for key, subject, exam_name, score, max_score, notes in exam_results:
            user = users.get(key)
            if user is None:
                continue
            if db.scalar(select(ExamResult.id).where(
                ExamResult.user_id == user.id,
                ExamResult.subject == subject,
                ExamResult.exam_date == today,
            )) is None:
                db.add(ExamResult(
                    user_id=user.id, subject=subject, exam_name=exam_name,
                    score=score, max_score=max_score, exam_date=today, notes=notes,
                ))

        study_plans = [
            ("youth1", {"الرياضيات": {"planned_hours": 4, "actual_hours": 2, "completed": False}, "الفيزياء": {"planned_hours": 3, "actual_hours": 2, "completed": False}}),
            ("youth2", {"الرياضيات": {"planned_hours": 4, "actual_hours": 3, "completed": False}, "الفيزياء": {"planned_hours": 3, "actual_hours": 1, "completed": False}}),
            ("youth3", {"اللغة العربية": {"planned_hours": 2, "actual_hours": 2, "completed": True}, "التاريخ": {"planned_hours": 2, "actual_hours": 1, "completed": False}}),
            ("youth4", {"البرمجة": {"planned_hours": 4, "actual_hours": 3, "completed": False}, "قواعد البيانات": {"planned_hours": 2, "actual_hours": 2, "completed": True}}),
        ]
        for key, plan in study_plans:
            user = users.get(key)
            if user is not None and db.scalar(select(WeeklyStudyPlan.id).where(
                WeeklyStudyPlan.user_id == user.id, WeeklyStudyPlan.week_start == week_start
            )) is None:
                db.add(WeeklyStudyPlan(
                    user_id=user.id,
                    week_start=week_start,
                    plan_json=json.dumps(plan, ensure_ascii=False),
                    exam_mode_active=key in {"youth1", "youth2"},
                ))

        admin_tasks = [
            ("youth1", "مسؤول متابعة", "متابعة حضور المجموعة وتذكير الزملاء", 2),
            ("youth2", "منسق مبادرة", "تنظيم مبادرة خدمة المجتمع وتوثيق أثرها", 5),
            ("youth3", "مسؤول تنظيم", "تجهيز أدوات اللقاء الأسبوعي", 7),
            ("youth4", "مسؤول توثيق", "إعداد ملخص وتقرير النشاط", 10),
        ]
        educator = users.get("educator")
        for key, role_title, task_description, due_days in admin_tasks:
            youth = users.get(key)
            if youth is not None and educator is not None and db.scalar(select(AdminRolesTask.id).where(
                AdminRolesTask.youth_id == youth.id,
                AdminRolesTask.role_title == role_title,
            )) is None:
                db.add(AdminRolesTask(
                    youth_id=youth.id,
                    assigned_by=educator.id,
                    role_title=role_title,
                    task_description=task_description,
                    due_date=today + timedelta(days=due_days),
                    completion_status="in_progress" if key == "youth1" else "pending",
                ))

        if educator is not None:
            supervisor = users.get("branch") or users.get("general")
            if supervisor is not None and db.scalar(select(EducatorFollowupRecord.id).where(
                EducatorFollowupRecord.educator_id == educator.id,
                EducatorFollowupRecord.session_date == today,
            )) is None:
                db.add(EducatorFollowupRecord(
                    educator_id=educator.id,
                    supervisor_id=supervisor.id,
                    session_date=today,
                    self_balance_notes="توازن جيد مع الحرص على تثبيت الورد اليومي.",
                    training_needs="تأهيل في الدعم النفسي والتوجيه الدراسي.",
                    group_challenges="تفاوت مستويات التحصيل الدراسي بين أفراد المجموعة.",
                    action_plan="جلسة متابعة فردية أسبوعية وخطة مذاكرة مشتركة.",
                    confidentiality_level="supervisor",
                ))
        db.commit()
        print("اكتملت البيانات التجريبية للمرحلة الثالثة.")


if __name__ == "__main__":
    seed()
