from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone
from io import BytesIO
from pathlib import Path
import os
import html

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import (
    AttendanceRecord,
    DropoutAlert,
    Evaluation,
    OrganizationalUnit,
    SessionMeeting,
    UserProfile,
    ZadCompletion,
    ZadDailyItem,
)
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session


def build_report(
    db: Session,
    from_date: date,
    to_date: date,
    unit_ids: set[str],
) -> list[dict[str, object]]:
    if not unit_ids:
        return []
    groups = db.scalars(
        select(OrganizationalUnit)
        .where(
            OrganizationalUnit.id.in_(unit_ids),
            OrganizationalUnit.unit_type == "group",
            OrganizationalUnit.status == "active",
        )
        .order_by(OrganizationalUnit.name)
    ).all()
    group_ids = [group.id for group in groups]
    if not group_ids:
        return []

    youth_counts: Counter[str] = Counter()
    youth_by_stage: dict[str, Counter[str | None]] = defaultdict(Counter)
    youth_rows = db.execute(
        select(UserProfile.unit_id, UserProfile.stage_id, func.count(UserProfile.id))
        .where(
            UserProfile.unit_id.in_(group_ids),
            UserProfile.role == "youth",
            UserProfile.status == "active",
        )
        .group_by(UserProfile.unit_id, UserProfile.stage_id)
    ).all()
    for unit_id, stage_id, count in youth_rows:
        youth_counts[unit_id] += count
        youth_by_stage[unit_id][stage_id] += count

    attendance_stats: dict[str, tuple[int, int]] = {}
    attendance_rows = db.execute(
        select(
            UserProfile.unit_id,
            func.count(AttendanceRecord.id),
            func.sum(case((AttendanceRecord.attendance_status.in_(["present", "late"]), 1), else_=0)),
        )
        .join(AttendanceRecord, AttendanceRecord.user_id == UserProfile.id)
        .join(SessionMeeting, SessionMeeting.id == AttendanceRecord.session_id)
        .where(
            UserProfile.unit_id.in_(group_ids),
            UserProfile.status == "active",
            SessionMeeting.meeting_date.between(from_date, to_date),
            SessionMeeting.status == "active",
            AttendanceRecord.status == "active",
        )
        .group_by(UserProfile.unit_id)
    ).all()
    for unit_id, total, attended in attendance_rows:
        attendance_stats[unit_id] = (total, attended or 0)

    eligible_items: Counter[str | None] = Counter()
    item_rows = db.execute(
        select(ZadDailyItem.stage_id, func.count(ZadDailyItem.id))
        .where(
            ZadDailyItem.target_date.between(from_date, to_date),
            ZadDailyItem.status.in_(["approved", "scheduled"]),
        )
        .group_by(ZadDailyItem.stage_id)
    ).all()
    eligible_items.update({stage_id: count for stage_id, count in item_rows})

    completion_counts: Counter[str] = Counter()
    completion_rows = db.execute(
        select(UserProfile.unit_id, func.count(ZadCompletion.id))
        .join(ZadCompletion, ZadCompletion.user_id == UserProfile.id)
        .join(ZadDailyItem, ZadDailyItem.id == ZadCompletion.zad_item_id)
        .where(
            UserProfile.unit_id.in_(group_ids),
            UserProfile.role == "youth",
            UserProfile.status == "active",
            ZadCompletion.status == "active",
            ZadCompletion.is_completed.is_(True),
            ZadDailyItem.target_date.between(from_date, to_date),
            ZadDailyItem.status.in_(["approved", "scheduled"]),
        )
        .group_by(UserProfile.unit_id)
    ).all()
    completion_counts.update({unit_id: count for unit_id, count in completion_rows})

    evaluation_averages = dict(db.execute(
        select(UserProfile.unit_id, func.avg(Evaluation.score))
        .join(Evaluation, Evaluation.user_id == UserProfile.id)
        .where(
            UserProfile.unit_id.in_(group_ids),
            UserProfile.role == "youth",
            UserProfile.status == "active",
            Evaluation.status == "active",
            Evaluation.evaluated_at >= datetime.combine(from_date, time.min, timezone.utc),
            Evaluation.evaluated_at <= datetime.combine(to_date, time.max, timezone.utc),
        )
        .group_by(UserProfile.unit_id)
    ).all())

    dropout_counts = dict(db.execute(
        select(UserProfile.unit_id, func.count(DropoutAlert.id))
        .join(DropoutAlert, DropoutAlert.user_id == UserProfile.id)
        .where(
            UserProfile.unit_id.in_(group_ids),
            UserProfile.role == "youth",
            UserProfile.status == "active",
            DropoutAlert.status.in_(["new", "contacted"]),
            DropoutAlert.created_at >= datetime.combine(from_date, time.min, timezone.utc),
            DropoutAlert.created_at <= datetime.combine(to_date, time.max, timezone.utc),
        )
        .group_by(UserProfile.unit_id)
    ).all())

    results: list[dict[str, object]] = []
    for group in groups:
        total, attended = attendance_stats.get(group.id, (0, 0))
        denominator = sum(
            youth_count * (
                eligible_items[None] + (eligible_items[stage_id] if stage_id is not None else 0)
            )
            for stage_id, youth_count in youth_by_stage[group.id].items()
        )
        results.append({
            "unit_id": group.id,
            "unit_name": group.name,
            "youth_count": youth_counts[group.id],
            "attendance_records": total,
            "attendance_rate": round(attended * 100 / total, 2) if total else 0.0,
            "zad_completions": completion_counts[group.id],
            "zad_completion_rate": round(completion_counts[group.id] * 100 / denominator, 2) if denominator else 0.0,
            "average_evaluation": round(float(evaluation_averages[group.id]), 2)
            if evaluation_averages.get(group.id) is not None else None,
            "dropout_alerts": dropout_counts.get(group.id, 0),
        })
    return results


HEADERS = [
    "المجموعة", "عدد الشباب", "سجلات الحضور", "نسبة الحضور ٪",
    "إتمام زاد الطريق", "نسبة الإتمام ٪", "متوسط التقييم / 10", "تنبيهات الانقطاع",
]
ROW_KEYS = [
    "unit_name", "youth_count", "attendance_records", "attendance_rate",
    "zad_completions", "zad_completion_rate", "average_evaluation", "dropout_alerts",
]


def create_xlsx(rows: list[dict[str, object]], from_date: date, to_date: date) -> BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "التقارير"
    sheet.sheet_view.rightToLeft = True
    sheet.append(["تقارير إشراقة", f"الفترة: {from_date.isoformat()} - {to_date.isoformat()}"])
    sheet.append(HEADERS)
    for row in rows:
        sheet.append([row[key] for key in ROW_KEYS])
    for cell in sheet[2]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="059669")
        cell.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
    for row in sheet.iter_rows(min_row=3):
        for cell in row:
            cell.alignment = Alignment(horizontal="right", vertical="center")
    for column, width in zip("ABCDEFGH", [28, 15, 17, 18, 19, 18, 21, 20]):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A3"
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def _arabic_font() -> str:
    configured = os.environ.get("ARABIC_FONT_PATH")
    candidates = [
        configured,
        str(Path(__file__).resolve().parents[1] / "assets" / "fonts" / "Cairo-Regular.ttf"),
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    font_path = next((path for path in candidates if path and Path(path).is_file()), None)
    if font_path is None:
        raise RuntimeError("لم يُعثر على خط عربي لـPDF؛ عيّن ARABIC_FONT_PATH إلى ملف TTF يدعم العربية")
    if "IshraqaArabic" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("IshraqaArabic", font_path))
    return "IshraqaArabic"


def _shape_arabic(text: object) -> str:
    import arabic_reshaper
    from bidi.algorithm import get_display

    return get_display(arabic_reshaper.reshape(str(text)))


def create_pdf(rows: list[dict[str, object]], from_date: date, to_date: date) -> BytesIO:
    font_name = _arabic_font()
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=landscape(A4), rightMargin=12 * mm, leftMargin=12 * mm,
        topMargin=13 * mm, bottomMargin=13 * mm, title="تقارير إشراقة",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "IshraqaTitle", parent=styles["Title"], fontName=font_name,
        fontSize=17, leading=24, alignment=TA_RIGHT,
    )
    text_style = ParagraphStyle(
        "IshraqaCell", parent=styles["Normal"], fontName=font_name,
        fontSize=8, leading=12, alignment=TA_RIGHT,
    )
    pdf_headers = list(reversed(HEADERS))
    data = [[Paragraph(html.escape(_shape_arabic(value)), text_style) for value in pdf_headers]]
    for row in rows:
        data.append([
            Paragraph(html.escape(_shape_arabic(row[key] if row[key] is not None else "—")), text_style)
            for key in reversed(ROW_KEYS)
        ])
    if not rows:
        data.append([""] * (len(HEADERS) - 1) + [Paragraph(_shape_arabic("لا توجد بيانات للفترة المحددة"), text_style)])
    table = Table(data, repeatRows=1, colWidths=list(reversed([35 * mm, 24 * mm, 25 * mm, 24 * mm, 27 * mm, 25 * mm, 32 * mm, 29 * mm])))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#059669")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, -1), font_name),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#DCE8E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3FAF6")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story = [
        Paragraph(_shape_arabic("تقارير إشراقة"), title_style),
        Paragraph(_shape_arabic(f"الفترة: {from_date.isoformat()} — {to_date.isoformat()}"), text_style),
        Spacer(1, 8 * mm),
        table,
    ]
    document.build(story)
    output.seek(0)
    return output
