from datetime import date, timedelta
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, visible_unit_ids
from app.models import OrganizationalUnit, UserProfile
from app.schemas_phase3 import ReportRow
from app.services.reports_service import build_report, create_pdf, create_xlsx

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
REPORT_ROLES = ADMIN_ROLES | {"sector_supervisor", "branch_supervisor", "educator"}


def get_report_scope(db: Session, actor: UserProfile, unit_id: str | None) -> set[str]:
    if actor.role not in REPORT_ROLES:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية عرض التقارير")
    scope = visible_unit_ids(db, actor)
    if unit_id is None:
        return set(scope) if scope is not None else {
            unit.id for unit in db.query(OrganizationalUnit).filter(OrganizationalUnit.status == "active").all()
        }
    if scope is not None and unit_id not in scope:
        raise HTTPException(status_code=403, detail="الوحدة خارج نطاق صلاحيتك")
    selected = db.get(OrganizationalUnit, unit_id)
    if selected is None or selected.status != "active":
        raise HTTPException(status_code=404, detail="الوحدة غير موجودة")
    children: dict[str, list[str]] = {}
    units = db.query(OrganizationalUnit).filter(OrganizationalUnit.status == "active").all()
    for unit in units:
        if unit.parent_id:
            children.setdefault(unit.parent_id, []).append(unit.id)
    descendants = {unit_id}
    frontier = [unit_id]
    while frontier:
        parent = frontier.pop()
        for child in children.get(parent, []):
            if child not in descendants:
                descendants.add(child)
                frontier.append(child)
    return descendants


def date_range(from_date: date, to_date: date) -> None:
    if from_date > to_date:
        raise HTTPException(status_code=422, detail="تاريخ البداية يجب أن يسبق تاريخ النهاية")
    if (to_date - from_date).days > 3660:
        raise HTTPException(status_code=422, detail="الفترة المحددة طويلة جدًا")


@router.get("/summary", response_model=list[ReportRow])
def report_summary(
    unit_id: str | None = Query(default=None),
    from_date: date = Query(default_factory=lambda: date.today() - timedelta(days=30)),
    to_date: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    date_range(from_date, to_date)
    scope = get_report_scope(db, actor, unit_id)
    return build_report(db, from_date, to_date, scope)


def _export_response(
    content: BytesIO,
    media_type: str,
    filename: str,
) -> StreamingResponse:
    return StreamingResponse(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export")
def export_report(
    format: str = Query(pattern="^(xlsx|pdf)$"),
    unit_id: str | None = Query(default=None),
    from_date: date = Query(default_factory=lambda: date.today() - timedelta(days=30)),
    to_date: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    date_range(from_date, to_date)
    rows = build_report(db, from_date, to_date, get_report_scope(db, actor, unit_id))
    if format == "xlsx":
        return _export_response(
            create_xlsx(rows, from_date, to_date),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "ishraqa-report.xlsx",
        )
    try:
        pdf = create_pdf(rows, from_date, to_date)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return _export_response(pdf, "application/pdf", "ishraqa-report.pdf")
