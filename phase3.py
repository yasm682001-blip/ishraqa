import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, can_manage_unit, ensure_can_manage_user, visible_unit_ids
from app.models import (
    Domain,
    EducationalResource,
    EducationalStage,
    OrganizationalUnit,
    PointsLedger,
    ReformerCompassLog,
    ReviewLog,
    UserProfile,
    ZadCompletion,
    ZadDailyItem,
    AcademicProfile,
    ExamResult,
    WeeklyStudyPlan,
    AdminRolesTask,
    EducatorFollowupRecord,
    YouthGrowthRecord,
)
from app.schemas_phase3 import (
    ReformerCompassLogCreate,
    ReformerCompassLogOut,
    AcademicProfileCreate,
    AcademicProfileUpdate,
    AcademicProfileOut,
    ExamResultCreate,
    ExamResultOut,
    WeeklyStudyPlanCreate,
    WeeklyStudyPlanUpdate,
    WeeklyStudyPlanOut,
    AdminRolesTaskCreate,
    AdminRolesTaskUpdate,
    AdminRolesTaskOut,
    YouthGrowthRecordCreate,
    YouthGrowthRecordUpdate,
    YouthGrowthRecordOut,
    EducatorFollowupRecordCreate,
    EducatorFollowupRecordUpdate,
    EducatorFollowupRecordOut,
    ResourceOut,
    ResourceCreate,
    ResourceUpdate,
    ReviewCreate,
    ReviewLogOut,
    ZadCompletionCreate,
    ZadCompletionOut,
    ZadDailyCreate,
    ZadDailyOut,
    ZadDailyUpdate,
)
from app.services.notification_service import notify_points_awarded

router = APIRouter(prefix="/api/v1", tags=["phase-3"])
CONTENT_ROLES = ADMIN_ROLES | {"content_editor"}
REVIEW_ROLES = ADMIN_ROLES | {"sharia_reviewer"}
MANAGER_ROLES = ADMIN_ROLES | {"sector_supervisor", "branch_supervisor", "educator"}
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads"
UPLOAD_LIMIT = 20 * 1024 * 1024
SAFE_PDF_KEY = re.compile(r"^[0-9a-f]{32}\.pdf$")


def fail(status_code: int, detail: str) -> None:
    raise HTTPException(status_code=status_code, detail=detail)


def require_role(actor: UserProfile, roles: set[str], message: str) -> None:
    if actor.role not in roles:
        fail(403, message)


def ensure_user_scope(db: Session, actor: UserProfile, user_id: str) -> UserProfile:
    target = db.get(UserProfile, user_id)
    if target is None:
        fail(404, "المستخدم غير موجود")
    if target.id == actor.id:
        return target
    if actor.role not in MANAGER_ROLES:
        fail(403, "لا تملك صلاحية الاطلاع على هذا المستخدم")
    ensure_can_manage_user(db, actor, target)
    return target


def validate_domain_stage(db: Session, domain_id: str, stage_id: str | None) -> None:
    if db.get(Domain, domain_id) is None:
        fail(422, "المجال التربوي غير موجود")
    if stage_id and db.get(EducationalStage, stage_id) is None:
        fail(422, "المرحلة التربوية غير موجودة")


def visible_item(item: ZadDailyItem | EducationalResource, actor: UserProfile) -> bool:
    if actor.role in CONTENT_ROLES | REVIEW_ROLES:
        return True
    status_value = item.status
    stage_id = item.stage_id
    if status_value not in {"approved", "scheduled"}:
        return False
    if isinstance(item, ZadDailyItem) and item.target_date > date.today():
        return False
    if actor.role in MANAGER_ROLES:
        return True
    return stage_id is None or stage_id == actor.stage_id


def resource_out(resource: EducationalResource) -> ResourceOut:
    return ResourceOut(
        id=resource.id,
        title=resource.title,
        description=resource.description,
        domain_id=resource.domain_id,
        stage_id=resource.stage_id,
        resource_type=resource.resource_type,
        external_url=resource.external_url,
        storage_key=resource.storage_key,
        file_url=f"/api/v1/resources/files/{resource.storage_key}" if resource.storage_key else None,
        author=resource.author,
        status=resource.status,
        created_at=resource.created_at,
        updated_at=resource.updated_at,
    )


def _ensure_item_editor(actor: UserProfile, item: ZadDailyItem | EducationalResource) -> None:
    require_role(actor, CONTENT_ROLES, "للمحرر أو المشرف العام فقط")
    editable_approved_ayah = (
        isinstance(item, ZadDailyItem)
        and item.content_type == "ayah"
        and item.status in {"approved", "scheduled"}
    )
    if item.status != "draft" and not editable_approved_ayah:
        fail(409, "لا يمكن تعديل مادة بعد إرسالها للمراجعة أو اعتمادها")


def _transition_review(
    db: Session,
    actor: UserProfile,
    target_type: str,
    target_id: str,
    payload: ReviewCreate,
) -> ZadDailyItem | EducationalResource:
    require_role(actor, REVIEW_ROLES, "مراجعة المحتوى للمراجع الشرعي أو المشرف العام فقط")
    model = ZadDailyItem if target_type == "zad_item" else EducationalResource
    item = db.get(model, target_id)
    if item is None:
        fail(404, "المادة غير موجودة")
    if item.status != "pending_review":
        fail(409, "المادة ليست في قائمة انتظار المراجعة")
    item.status = {
        "approved": "approved",
        "needs_revision": "draft",
        "rejected": "archived",
    }[payload.decision]
    item.updated_at = datetime.now(timezone.utc)
    db.add(ReviewLog(
        target_type=target_type,
        target_id=target_id,
        reviewer_id=actor.id,
        decision=payload.decision,
        notes=payload.notes,
    ))
    db.commit()
    db.refresh(item)
    return item


def upsert_zad_completion(
    db: Session,
    actor: UserProfile,
    payload: ZadCompletionCreate,
) -> tuple[ZadCompletion, bool]:
    if actor.role != "youth":
        fail(403, "تسجيل إتمام زاد الطريق متاح للشاب نفسه فقط")
    if payload.user_id and payload.user_id != actor.id:
        fail(403, "لا يمكن تسجيل إتمام لشاب آخر")
    item = db.get(ZadDailyItem, payload.zad_item_id)
    if (
        item is None
        or item.status not in {"approved", "scheduled"}
        or item.target_date > date.today()
        or (item.stage_id is not None and item.stage_id != actor.stage_id)
    ):
        fail(404, "مادة زاد غير متاحة لهذا الحساب")
    completion = db.get(ZadCompletion, payload.id) if payload.id else None
    if completion is None:
        completion = db.scalar(select(ZadCompletion).where(
            ZadCompletion.user_id == actor.id,
            ZadCompletion.zad_item_id == item.id,
        ))
    created = completion is None
    was_completed = completion.is_completed if completion is not None else False
    if completion is None:
        completion = ZadCompletion(
            id=payload.id or str(uuid.uuid4()),
            user_id=actor.id,
            zad_item_id=item.id,
            created_by=actor.id,
        )
        db.add(completion)
    elif completion.user_id != actor.id or completion.zad_item_id != item.id:
        fail(409, "معرّف الإتمام مرتبط ببيانات مختلفة")
    elif completion.educator_verified and (
        completion.reflection_answer != payload.reflection_answer
        or completion.challenge_note != payload.challenge_note
        or completion.share_with_educator != payload.share_with_educator
    ):
        completion.educator_verified = False
    completion.reflection_answer = payload.reflection_answer
    completion.share_with_educator = payload.share_with_educator
    completion.challenge_note = payload.challenge_note
    completion.is_favorite = payload.is_favorite
    completion.is_completed = was_completed or payload.is_completed
    if completion.is_completed and completion.completed_at is None:
        completion.completed_at = datetime.now(timezone.utc)
    db.flush()
    if completion.is_completed and not was_completed and item.points_reward > 0:
        existing_points = db.scalar(select(PointsLedger).where(PointsLedger.reference_id == completion.id))
        if existing_points is None:
            db.add(PointsLedger(
                user_id=actor.id,
                points=item.points_reward,
                track="quran_sciences",
                reason=f"إتمام زاد الطريق: {item.title[:180]}",
                reference_id=completion.id,
                created_by=actor.id,
            ))
            notify_points_awarded(
                db,
                actor,
                item.points_reward,
                f"إتمام زاد الطريق: {item.title[:180]}",
                actor.id,
            )
    return completion, created


@router.get("/zad/items", response_model=list[ZadDailyOut])
def list_zad_items(
    content_type: str | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(ZadDailyItem).order_by(ZadDailyItem.target_date.desc(), ZadDailyItem.created_at.desc())
    if actor.role not in CONTENT_ROLES | REVIEW_ROLES:
        query = query.where(
            ZadDailyItem.status.in_(["approved", "scheduled"]),
            or_(ZadDailyItem.target_date <= date.today(), ZadDailyItem.status == "scheduled"),
        )
        if actor.role not in MANAGER_ROLES:
            query = query.where(
                (ZadDailyItem.stage_id.is_(None)) | (ZadDailyItem.stage_id == actor.stage_id)
            )
    elif actor.role == "sharia_reviewer":
        query = query.where(ZadDailyItem.status == "pending_review")
    if content_type:
        query = query.where(ZadDailyItem.content_type == content_type)
    if from_date:
        query = query.where(ZadDailyItem.target_date >= from_date)
    if to_date:
        query = query.where(ZadDailyItem.target_date <= to_date)
    return db.scalars(query).all()


@router.post("/zad/items", response_model=ZadDailyOut, status_code=201)
def create_zad_item(
    payload: ZadDailyCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "إنشاء محتوى زاد للمحرر أو المشرف العام فقط")
    validate_domain_stage(db, payload.domain_id, payload.stage_id)
    item = ZadDailyItem(**payload.model_dump(exclude={"id"}), id=payload.id, created_by=actor.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/zad/items/{item_id}", response_model=ZadDailyOut)
def update_zad_item(
    item_id: str,
    payload: ZadDailyUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    item = db.get(ZadDailyItem, item_id)
    if item is None:
        fail(404, "مادة زاد غير موجودة")
    require_role(actor, CONTENT_ROLES, "للمحرر أو المشرف العام فقط")
    editable_approved_ayah = item.content_type == "ayah" and item.status in {"approved", "scheduled"}
    if item.status != "draft" and not editable_approved_ayah:
        fail(409, "لا يمكن تعديل مادة بعد إرسالها للمراجعة أو اعتمادها")
    changes = payload.model_dump(exclude_unset=True)
    if item.content_type == "ayah" and item.status in {"approved", "scheduled"}:
        if changes.get("content_type", item.content_type) != "ayah":
            fail(409, "لا يمكن تغيير نوع مادة الآية بعد اعتمادها")
        if changes.get("main_text", item.main_text) != item.main_text:
            fail(409, "نص الآية القرآنية مقفل بعد الاعتماد")
    validate_domain_stage(db, changes.get("domain_id", item.domain_id), changes.get("stage_id", item.stage_id))
    for key, value in changes.items():
        setattr(item, key, str(value) if key == "domain_id" and value is not None else value)
    item.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


@router.post("/zad/items/{item_id}/submit", response_model=ZadDailyOut)
def submit_zad_item(
    item_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "إرسال المحتوى للمراجعة للمحرر أو المشرف العام فقط")
    item = db.get(ZadDailyItem, item_id)
    if item is None:
        fail(404, "مادة زاد غير موجودة")
    if item.status != "draft":
        fail(409, "لا يمكن إرسال المادة للمراجعة من حالتها الحالية")
    item.status = "pending_review"
    item.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


@router.post("/zad/items/{item_id}/schedule", response_model=ZadDailyOut)
def schedule_zad_item(
    item_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "جدولة المحتوى للمحرر أو المشرف العام فقط")
    item = db.get(ZadDailyItem, item_id)
    if item is None:
        fail(404, "مادة زاد غير موجودة")
    if item.status != "approved":
        fail(409, "لا يمكن جدولة مادة غير معتمدة")
    item.status = "scheduled"
    item.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


@router.post("/zad/items/{item_id}/review", response_model=ZadDailyOut)
def review_zad_item(
    item_id: str,
    payload: ReviewCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    return _transition_review(db, actor, "zad_item", item_id, payload)


@router.post("/zad/items/{item_id}/archive", response_model=ZadDailyOut)
def archive_zad_item(
    item_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "أرشفة المحتوى للمحرر أو المشرف العام فقط")
    item = db.get(ZadDailyItem, item_id)
    if item is None:
        fail(404, "مادة زاد غير موجودة")
    item.status = "archived"
    item.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


@router.get("/zad/completions", response_model=list[ZadCompletionOut])
def list_zad_completions(
    user_id: str | None = Query(default=None),
    zad_item_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(ZadCompletion).where(ZadCompletion.status == "active").order_by(ZadCompletion.updated_at.desc())
    if actor.role == "youth":
        query = query.where(ZadCompletion.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        query = query.join(UserProfile, UserProfile.id == ZadCompletion.user_id).where(
            ZadCompletion.share_with_educator.is_(True)
        )
        scope = visible_unit_ids(db, actor)
        if scope is not None:
            query = query.where(UserProfile.unit_id.in_(scope))
    else:
        fail(403, "لا تملك صلاحية عرض إتمام زاد الطريق")
    if user_id:
        if actor.role == "youth" and user_id != actor.id:
            fail(403, "لا يمكن عرض إتمام شاب آخر")
        query = query.where(ZadCompletion.user_id == user_id)
    if zad_item_id:
        query = query.where(ZadCompletion.zad_item_id == zad_item_id)
    return db.scalars(query).all()


@router.post("/zad/completions", response_model=ZadCompletionOut, status_code=201)
def create_zad_completion(
    payload: ZadCompletionCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    completion, _ = upsert_zad_completion(db, actor, payload)
    db.commit()
    db.refresh(completion)
    return completion


@router.patch("/zad/completions/{completion_id}/verify", response_model=ZadCompletionOut)
def verify_zad_completion(
    completion_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "التحقق من الإتمام للمربي أو المشرف فقط")
    completion = db.get(ZadCompletion, completion_id)
    if completion is None:
        fail(404, "سجل الإتمام غير موجود")
    youth = db.get(UserProfile, completion.user_id)
    if youth is None or not can_manage_unit(db, actor, youth.unit_id):
        fail(403, "الشاب خارج نطاق صلاحيتك")
    if not completion.share_with_educator:
        fail(403, "لم يشارك الشاب تأمله مع المربي")
    completion.educator_verified = True
    completion.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(completion)
    return completion


@router.get("/resources", response_model=list[ResourceOut])
def list_resources(
    resource_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(EducationalResource).order_by(EducationalResource.created_at.desc())
    if actor.role not in CONTENT_ROLES | REVIEW_ROLES:
        query = query.where(
            EducationalResource.status.in_(["approved", "scheduled"]),
        )
        if actor.role not in MANAGER_ROLES:
            query = query.where(
                (EducationalResource.stage_id.is_(None)) | (EducationalResource.stage_id == actor.stage_id)
            )
    elif actor.role == "sharia_reviewer":
        query = query.where(EducationalResource.status == "pending_review")
    if resource_type:
        query = query.where(EducationalResource.resource_type == resource_type)
    return [resource_out(resource) for resource in db.scalars(query).all()]


@router.post("/resources", response_model=ResourceOut, status_code=201)
def create_resource(
    payload: ResourceCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "إنشاء موارد المكتبة للمحرر أو المشرف العام فقط")
    if not payload.external_url and not payload.storage_key:
        fail(422, "أضف رابطًا خارجيًا أو ملف PDF مرفوعًا")
    validate_domain_stage(db, payload.domain_id, payload.stage_id)
    if payload.storage_key and not (UPLOAD_ROOT / payload.storage_key).is_file():
        fail(422, "الملف المرفوع غير موجود")
    values = payload.model_dump(exclude={"id"})
    if values["external_url"] is not None:
        values["external_url"] = str(values["external_url"])
    resource = EducationalResource(**values, id=payload.id, created_by=actor.id)
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource_out(resource)


@router.patch("/resources/{resource_id}", response_model=ResourceOut)
def update_resource(
    resource_id: str,
    payload: ResourceUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    resource = db.get(EducationalResource, resource_id)
    if resource is None:
        fail(404, "المورد التربوي غير موجود")
    _ensure_item_editor(actor, resource)
    changes = payload.model_dump(exclude_unset=True)
    if "external_url" in changes and changes["external_url"] is not None:
        changes["external_url"] = str(changes["external_url"])
    validate_domain_stage(db, changes.get("domain_id", resource.domain_id), changes.get("stage_id", resource.stage_id))
    if changes.get("storage_key") and not (UPLOAD_ROOT / changes["storage_key"]).is_file():
        fail(422, "الملف المرفوع غير موجود")
    for key, value in changes.items():
        setattr(resource, key, value)
    resource.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(resource)
    return resource_out(resource)


@router.post("/resources/{resource_id}/submit", response_model=ResourceOut)
def submit_resource(
    resource_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "إرسال المورد للمراجعة للمحرر أو المشرف العام فقط")
    resource = db.get(EducationalResource, resource_id)
    if resource is None:
        fail(404, "المورد التربوي غير موجود")
    if resource.status != "draft":
        fail(409, "لا يمكن إرسال المورد للمراجعة من حالته الحالية")
    resource.status = "pending_review"
    resource.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(resource)
    return resource_out(resource)


@router.post("/resources/{resource_id}/review", response_model=ResourceOut)
def review_resource(
    resource_id: str,
    payload: ReviewCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    return resource_out(_transition_review(db, actor, "resource", resource_id, payload))


@router.post("/resources/{resource_id}/schedule", response_model=ResourceOut)
def schedule_resource(
    resource_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "جدولة المورد للمحرر أو المشرف العام فقط")
    resource = db.get(EducationalResource, resource_id)
    if resource is None:
        fail(404, "المورد التربوي غير موجود")
    if resource.status != "approved":
        fail(409, "لا يمكن جدولة مورد غير معتمد")
    resource.status = "scheduled"
    resource.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(resource)
    return resource_out(resource)


@router.post("/resources/upload")
async def upload_resource_file(
    file: UploadFile = File(...),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "رفع الملفات للمحرر أو المشرف العام فقط")
    if file.content_type != "application/pdf":
        fail(415, "يُسمح برفع ملفات PDF فقط")
    content = await file.read(UPLOAD_LIMIT + 1)
    if len(content) > UPLOAD_LIMIT:
        fail(413, "حجم الملف يتجاوز الحد المسموح (20 ميغابايت)")
    if not content.startswith(b"%PDF-"):
        fail(415, "محتوى الملف ليس ملف PDF صالحًا")
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    storage_key = f"{uuid.uuid4().hex}.pdf"
    destination = (UPLOAD_ROOT / storage_key).resolve()
    if destination.parent != UPLOAD_ROOT.resolve():
        fail(400, "مسار الملف غير صالح")
    temporary = destination.with_suffix(".tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(destination)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="تعذر حفظ الملف المرفوع") from error
    return {"storage_key": storage_key, "file_url": f"/api/v1/resources/files/{storage_key}"}


@router.get("/resources/files/{storage_key}")
def download_resource_file(
    storage_key: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if not SAFE_PDF_KEY.fullmatch(storage_key):
        fail(404, "الملف غير موجود")
    resource = db.scalar(select(EducationalResource).where(EducationalResource.storage_key == storage_key))
    if resource is None:
        fail(404, "الملف غير موجود")
    if not visible_item(resource, actor):
        fail(404, "الملف غير موجود")
    path = (UPLOAD_ROOT / storage_key).resolve()
    if path.parent != UPLOAD_ROOT.resolve() or not path.is_file():
        fail(404, "الملف غير موجود")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"ishraqa-resource-{resource.id}.pdf",
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/resources/{resource_id}/archive", response_model=ResourceOut)
def archive_resource(
    resource_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES, "أرشفة الموارد للمحرر أو المشرف العام فقط")
    resource = db.get(EducationalResource, resource_id)
    if resource is None:
        fail(404, "المورد التربوي غير موجود")
    resource.status = "archived"
    resource.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(resource)
    return resource_out(resource)


@router.get("/reviews", response_model=list[ReviewLogOut])
def list_reviews(
    target_type: str = Query(pattern="^(zad_item|resource)$"),
    target_id: str = Query(min_length=1, max_length=36),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, CONTENT_ROLES | REVIEW_ROLES, "سجل المراجعة متاح لفريق المحتوى والمراجعة")
    return db.scalars(
        select(ReviewLog)
        .where(ReviewLog.target_type == target_type, ReviewLog.target_id == target_id)
        .order_by(ReviewLog.created_at.desc())
    ).all()


# ---- Reformer's Compass endpoints ----

@router.post("/reformers-compass", response_model=ReformerCompassLogOut, status_code=201)
def create_reformer_compass_log(
    payload: ReformerCompassLogCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "youth":
        fail(403, "تسجيل بوصلة المصلح متاح للشاب نفسه فقط")
    if payload.user_id != actor.id:
        fail(403, "يمكنك تسجيل مبادراتك فقط")
    log_entry = db.get(ReformerCompassLog, payload.id) if payload.id else None
    if log_entry is not None and log_entry.user_id != actor.id:
        fail(409, "معرّف المبادرة مرتبط بحساب آخر")
    if log_entry is None:
        log_entry = db.scalar(select(ReformerCompassLog).where(
            ReformerCompassLog.user_id == actor.id,
            ReformerCompassLog.log_date == payload.log_date,
            ReformerCompassLog.title == payload.title,
        ))
    if log_entry is None:
        log_entry = ReformerCompassLog(
            id=payload.id or str(uuid.uuid4()),
            user_id=actor.id,
            created_by=actor.id,
        )
        db.add(log_entry)
    log_entry.log_date = payload.log_date
    log_entry.pillar = payload.pillar
    log_entry.category = payload.category
    log_entry.title = payload.title
    log_entry.impact_details = payload.impact_details
    log_entry.verified_by = None
    log_entry.sync_version = (log_entry.sync_version or 0) + 1
    log_entry.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(log_entry)
    return log_entry


@router.get("/reformers-compass", response_model=list[ReformerCompassLogOut])
def list_reformer_compass_logs(
    user_id: str | None = Query(default=None),
    pillar: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """عرض سجل مبادرات بوصلة المصلح"""
    query = select(ReformerCompassLog).where(ReformerCompassLog.status == "active")
    target_id = user_id or actor.id
    ensure_user_scope(db, actor, target_id)
    query = query.where(ReformerCompassLog.user_id == target_id)
    
    if pillar:
        valid_pillars = ["self_righteousness", "reforming_others"]
        if pillar not in valid_pillars:
            fail(422, "قطب غير صالح")
        query = query.where(ReformerCompassLog.pillar == pillar)
    
    return db.scalars(query.order_by(ReformerCompassLog.log_date.desc())).all()


@router.post("/reformers-compass/{log_id}/verify", response_model=ReformerCompassLogOut)
def verify_reformer_compass_log(
    log_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, MANAGER_ROLES, "اعتماد المبادرات متاح للمربي أو المشرف")
    record = db.get(ReformerCompassLog, log_id)
    if record is None or record.status != "active":
        fail(404, "المبادرة غير موجودة")
    youth = ensure_user_scope(db, actor, record.user_id)
    if record.verified_by is None:
        record.verified_by = actor.id
        record.sync_version += 1
        record.updated_at = datetime.now(timezone.utc)
        reference_id = f"reformer-compass:{record.id}"
        if db.scalar(select(PointsLedger.id).where(PointsLedger.reference_id == reference_id)) is None:
            reason = "اعتماد مبادرة إصلاح وأثر"
            db.add(PointsLedger(
                user_id=youth.id,
                points=3,
                track="brotherhood_compass",
                reason=reason,
                reference_id=reference_id,
                created_by=actor.id,
            ))
            notify_points_awarded(db, youth, 3, reason, actor.id)
        db.commit()
        db.refresh(record)
    return record


# ---- Academic Profile endpoints ----

@router.get("/academic-profiles", response_model=list[AcademicProfileOut])
def list_academic_profiles(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if user_id:
        ensure_user_scope(db, actor, user_id)
        query = select(AcademicProfile).where(AcademicProfile.user_id == user_id)
    elif actor.role == "youth":
        query = select(AcademicProfile).where(AcademicProfile.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        query = select(AcademicProfile).join(UserProfile, UserProfile.id == AcademicProfile.user_id)
        if unit_ids is not None:
            query = query.where(UserProfile.unit_id.in_(unit_ids)) if unit_ids else query.where(False)
    else:
        fail(403, "لا تملك صلاحية عرض الملفات الدراسية")
    return db.scalars(query.order_by(AcademicProfile.updated_at.desc())).all()


@router.post("/academic-profiles", response_model=AcademicProfileOut, status_code=201)
def upsert_academic_profile(
    payload: AcademicProfileCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    target = ensure_user_scope(db, actor, payload.user_id)
    if target.role != "youth":
        fail(422, "الملف الدراسي مخصص للشباب")
    profile = db.scalar(select(AcademicProfile).where(AcademicProfile.user_id == target.id))
    values = payload.model_dump(exclude={"id", "user_id"})
    if profile is None:
        profile = AcademicProfile(
            id=payload.id or str(uuid.uuid4()),
            user_id=target.id,
            created_by=actor.id,
            **values,
        )
        db.add(profile)
    elif payload.id and profile.id != payload.id:
        fail(409, "معرّف الملف الدراسي لا يطابق الملف الحالي")
    else:
        for key, value in values.items():
            setattr(profile, key, value)
        profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/academic-profiles/{user_id}", response_model=AcademicProfileOut)
def get_academic_profile(
    user_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_user_scope(db, actor, user_id)
    profile = db.scalar(select(AcademicProfile).where(AcademicProfile.user_id == user_id))
    if profile is None:
        fail(404, "ملف دراسي غير موجود")
    return profile


@router.patch("/academic-profiles/{user_id}", response_model=AcademicProfileOut)
def update_academic_profile(
    user_id: str,
    payload: AcademicProfileUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_user_scope(db, actor, user_id)
    profile = db.scalar(select(AcademicProfile).where(AcademicProfile.user_id == user_id))
    if profile is None:
        fail(404, "ملف دراسي غير موجود")
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(profile, key, value)
    
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return profile


# ---- Exam Results endpoints ----

@router.post("/exam-results", response_model=ExamResultOut, status_code=201)
def create_exam_result(
    payload: ExamResultCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """تسجيل نتيجة اختبار للشاب"""
    if actor.role != "youth":
        fail(403, "تسجيل النتائج متاح للشاب نفسه فقط")
    
    if payload.user_id and payload.user_id != actor.id:
        fail(403, "لا يمكن تسجيل نتيجة لآخر")
    user_id = payload.user_id or actor.id
    exam_result = db.get(ExamResult, payload.id) if payload.id else None
    if exam_result is not None and exam_result.user_id != user_id:
        fail(409, "معرّف النتيجة مرتبط بحساب آخر")
    if exam_result is None:
        exam_result = db.scalar(select(ExamResult).where(
            ExamResult.user_id == user_id,
            ExamResult.subject == payload.subject,
            ExamResult.exam_date == payload.exam_date,
        ))
    if exam_result is None:
        exam_result = ExamResult(
            id=payload.id or str(uuid.uuid4()), user_id=user_id, created_by=actor.id
        )
        db.add(exam_result)
    for key in ("subject", "exam_name", "score", "max_score", "exam_date", "notes"):
        setattr(exam_result, key, getattr(payload, key))
    exam_result.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(exam_result)
    return exam_result


@router.get("/exam-results", response_model=list[ExamResultOut])
def list_exam_results(
    user_id: str | None = Query(default=None),
    subject: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """عرض سجل نتائج الاختبارات"""
    query = select(ExamResult).where(ExamResult.status == "active")
    if user_id:
        ensure_user_scope(db, actor, user_id)
        query = query.where(ExamResult.user_id == user_id)
    elif actor.role == "youth":
        query = query.where(ExamResult.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        query = query.join(UserProfile, UserProfile.id == ExamResult.user_id)
        if unit_ids is not None:
            query = query.where(UserProfile.unit_id.in_(unit_ids)) if unit_ids else query.where(False)
    else:
        fail(403, "لا تملك صلاحية عرض نتائج الاختبارات")
    if subject:
        query = query.where(ExamResult.subject == subject)
    return db.scalars(query.order_by(ExamResult.exam_date.desc())).all()


# ---- Weekly Study Plan endpoints ----

@router.post("/weekly-study-plans", response_model=WeeklyStudyPlanOut, status_code=201)
def create_weekly_study_plan(
    payload: WeeklyStudyPlanCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """إنشاء خطة مذاكرة أسبوعية"""
    if actor.role != "youth":
        fail(403, "خطة المذاكرة الأسبوعية متاحة للشاب نفسه فقط")
    
    if payload.user_id != actor.id:
        fail(403, "لا يمكن إنشاء خطة لآخر")
    user_id = actor.id
    plan = db.get(WeeklyStudyPlan, payload.id) if payload.id else None
    if plan is not None and plan.user_id != user_id:
        fail(409, "معرّف الخطة مرتبط بحساب آخر")
    if plan is None:
        plan = db.scalar(select(WeeklyStudyPlan).where(
            WeeklyStudyPlan.user_id == user_id,
            WeeklyStudyPlan.week_start == payload.week_start,
        ))
    if plan is None:
        plan = WeeklyStudyPlan(id=payload.id or str(uuid.uuid4()), user_id=user_id, created_by=actor.id)
        db.add(plan)
    plan.week_start = payload.week_start
    plan.plan_json = payload.plan_json
    plan.exam_mode_active = payload.exam_mode_active
    plan.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(plan)
    return plan


@router.patch("/weekly-study-plans/{plan_id}", response_model=WeeklyStudyPlanOut)
def update_weekly_study_plan(
    plan_id: str,
    payload: WeeklyStudyPlanUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """تحديث خطة المذاكرة الأسبوعية"""
    plan = db.get(WeeklyStudyPlan, plan_id)
    if plan is None:
        fail(404, "خطة المذاكرة غير موجودة")
    
    if actor.role == "youth" and plan.user_id != actor.id:
        fail(403, "يمكنك تحديث خططك فقط")
    
    if actor.role not in MANAGER_ROLES and actor.role != "youth":
        fail(403, "لا تملك صلاحية تحديث خطط الآخرين")
    if actor.role in MANAGER_ROLES:
        ensure_user_scope(db, actor, plan.user_id)
    
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(plan, key, value)
    
    plan.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(plan)
    return plan


@router.get("/weekly-study-plans", response_model=list[WeeklyStudyPlanOut])
def list_weekly_study_plans(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """عرض خطط المذاكرة الأسبوعية"""
    query = select(WeeklyStudyPlan).where(WeeklyStudyPlan.status == "active")
    if user_id:
        ensure_user_scope(db, actor, user_id)
        query = query.where(WeeklyStudyPlan.user_id == user_id)
    elif actor.role == "youth":
        query = query.where(WeeklyStudyPlan.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        query = query.join(UserProfile, UserProfile.id == WeeklyStudyPlan.user_id)
        if unit_ids is not None:
            query = query.where(UserProfile.unit_id.in_(unit_ids)) if unit_ids else query.where(False)
    else:
        fail(403, "لا تملك صلاحية عرض خطط المذاكرة")
    return db.scalars(query.order_by(WeeklyStudyPlan.week_start.desc())).all()


# ---- Admin Roles & Tasks endpoints ----

@router.post("/admin-roles-tasks", response_model=AdminRolesTaskOut, status_code=201)
def create_admin_role_task(
    payload: AdminRolesTaskCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "مهام الإدارة assignated من قبل المربين أو supervisors فقط")
    youth = ensure_user_scope(db, actor, payload.youth_id)
    if youth.role != "youth":
        fail(422, "المهام الإدارية تُسند إلى الشباب فقط")
    task = db.get(AdminRolesTask, payload.id) if payload.id else None
    if task is not None and task.youth_id != youth.id:
        fail(409, "معرّف المهمة مرتبط بشاب آخر")
    if task is None:
        task = AdminRolesTask(
            id=payload.id or str(uuid.uuid4()),
            youth_id=youth.id,
            assigned_by=actor.id,
            created_by=actor.id,
        )
        db.add(task)
    task.role_title = payload.role_title
    task.task_description = payload.task_description
    task.due_date = payload.due_date
    task.completion_status = payload.completion_status
    task.discipline_score = payload.discipline_score
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


@router.get("/admin-roles-tasks", response_model=list[AdminRolesTaskOut])
def list_admin_role_tasks(
    youth_id: str | None = Query(default=None),
    role_title: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """عرض المهام والأدوار الإدارية"""
    query = select(AdminRolesTask).where(AdminRolesTask.status == "active")
    if youth_id:
        ensure_user_scope(db, actor, youth_id)
        query = query.where(AdminRolesTask.youth_id == youth_id)
    elif actor.role == "youth":
        query = query.where(AdminRolesTask.youth_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        query = query.join(UserProfile, UserProfile.id == AdminRolesTask.youth_id)
        if unit_ids is not None:
            query = query.where(UserProfile.unit_id.in_(unit_ids)) if unit_ids else query.where(False)
    else:
        fail(403, "لا تملك صلاحية عرض المهام الإدارية")
    if role_title:
        query = query.where(AdminRolesTask.role_title == role_title)
    return db.scalars(query.order_by(AdminRolesTask.created_at.desc())).all()


@router.patch("/admin-roles-tasks/{task_id}", response_model=AdminRolesTaskOut)
def update_admin_role_task(
    task_id: str,
    payload: AdminRolesTaskUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """تحديث حالة مهمة إدارية"""
    task = db.get(AdminRolesTask, task_id)
    if task is None:
        fail(404, "المهمة الإدارية غير موجودة")
    
    if actor.role not in MANAGER_ROLES | {"youth"}:
        fail(403, "لا تملك صلاحية تحديث المهمة")
    ensure_user_scope(db, actor, task.youth_id)
    update_data = payload.model_dump(exclude_unset=True)
    if actor.role == "youth" and set(update_data) - {"completion_status"}:
        fail(403, "يمكنك تحديث حالة مهامك فقط")
    for key, value in update_data.items():
        setattr(task, key, value)
    
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


# ---- Youth growth records ----

@router.post("/youth-growth-records", response_model=YouthGrowthRecordOut, status_code=201)
def create_youth_growth_record(
    payload: YouthGrowthRecordCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    youth = ensure_user_scope(db, actor, payload.youth_id)
    if youth.role != "youth":
        fail(422, "سجلات التطور مخصصة للشباب")
    record = db.get(YouthGrowthRecord, payload.id) if payload.id else None
    if record is not None and record.youth_id != youth.id:
        fail(409, "معرّف التطور مرتبط بحساب آخر")
    if record is None:
        record = YouthGrowthRecord(
            id=payload.id or str(uuid.uuid4()),
            youth_id=youth.id,
            created_by=actor.id,
        )
        db.add(record)
    record.track = payload.track
    record.title = payload.title
    record.details = payload.details
    record.achieved_on = payload.achieved_on
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


@router.get("/youth-growth-records", response_model=list[YouthGrowthRecordOut])
def list_youth_growth_records(
    youth_id: str | None = Query(default=None),
    track: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(YouthGrowthRecord).where(YouthGrowthRecord.status == "active")
    if youth_id:
        ensure_user_scope(db, actor, youth_id)
        query = query.where(YouthGrowthRecord.youth_id == youth_id)
    elif actor.role == "youth":
        query = query.where(YouthGrowthRecord.youth_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        query = query.join(UserProfile, UserProfile.id == YouthGrowthRecord.youth_id)
        if unit_ids is not None:
            query = query.where(UserProfile.unit_id.in_(unit_ids)) if unit_ids else query.where(False)
    else:
        fail(403, "لا تملك صلاحية عرض سجلات التطور")
    if track:
        query = query.where(YouthGrowthRecord.track == track)
    return db.scalars(query.order_by(YouthGrowthRecord.achieved_on.desc())).all()


@router.patch("/youth-growth-records/{record_id}", response_model=YouthGrowthRecordOut)
def update_youth_growth_record(
    record_id: str,
    payload: YouthGrowthRecordUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record = db.get(YouthGrowthRecord, record_id)
    if record is None or record.status != "active":
        fail(404, "سجل التطور غير موجود")
    ensure_user_scope(db, actor, record.youth_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, key, value)
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


# ---- Educator Followup Record endpoints ----

@router.post("/educator-followup", response_model=EducatorFollowupRecordOut, status_code=201)
def create_educator_followup(
    payload: EducatorFollowupRecordCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "تسجيل متابعة للمربين أو supervisors فقط")
    educator = ensure_user_scope(db, actor, payload.educator_id)
    if educator.role != "educator":
        fail(422, "سجل المتابعة مخصص للمربين")
    followup = db.get(EducatorFollowupRecord, payload.id) if payload.id else None
    if followup is not None and (
        followup.educator_id != educator.id or followup.supervisor_id != actor.id
    ):
        fail(409, "معرّف المتابعة مرتبط بسجل آخر")
    if followup is None:
        followup = EducatorFollowupRecord(
            id=payload.id or str(uuid.uuid4()),
            educator_id=educator.id,
            supervisor_id=actor.id,
            created_by=actor.id,
        )
        db.add(followup)
    followup.session_date = payload.session_date
    followup.self_balance_notes = payload.self_balance_notes
    followup.training_needs = payload.training_needs
    followup.group_challenges = payload.group_challenges
    followup.action_plan = payload.action_plan
    followup.confidentiality_level = payload.confidentiality_level
    followup.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(followup)
    return followup


@router.patch("/educator-followup/{record_id}", response_model=EducatorFollowupRecordOut)
def update_educator_followup(
    record_id: str,
    payload: EducatorFollowupRecordUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    require_role(actor, MANAGER_ROLES, "تحديث المتابعة متاح للمشرفين")
    followup = db.get(EducatorFollowupRecord, record_id)
    if followup is None or followup.status != "active":
        fail(404, "سجل المتابعة غير موجود")
    ensure_user_scope(db, actor, followup.educator_id)
    if actor.role not in ADMIN_ROLES and followup.supervisor_id != actor.id:
        fail(403, "لا تملك صلاحية تعديل هذه المتابعة")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(followup, key, value)
    followup.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(followup)
    return followup


@router.get("/educator-followup", response_model=list[EducatorFollowupRecordOut])
def list_educator_followup(
    educator_id: str | None = Query(default=None),
    supervisor_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """عرض سجلات متابعة المربي"""
    query = select(EducatorFollowupRecord).where(EducatorFollowupRecord.status == "active")
    if educator_id:
        ensure_user_scope(db, actor, educator_id)
        query = query.where(EducatorFollowupRecord.educator_id == educator_id)
    if supervisor_id:
        if actor.role not in ADMIN_ROLES and supervisor_id != actor.id:
            fail(403, "لا تملك صلاحية عرض سجلات هذا المشرف")
        query = query.where(EducatorFollowupRecord.supervisor_id == supervisor_id)
    if actor.role in ADMIN_ROLES:
        pass
    elif actor.role == "educator":
        query = query.where(
            EducatorFollowupRecord.educator_id == actor.id,
            EducatorFollowupRecord.confidentiality_level == "shared",
        )
    elif actor.role in MANAGER_ROLES:
        query = query.where(EducatorFollowupRecord.supervisor_id == actor.id)
    else:
        fail(403, "لا تملك صلاحية عرض سجلات متابعة المربين")
    return db.scalars(query.order_by(EducatorFollowupRecord.session_date.desc())).all()
