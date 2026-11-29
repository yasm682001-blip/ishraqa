import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.models import AuditLog, UserProfile
from app.schemas import LoginRequest, PendingUserOut, TokenOut, UserContactUpdate, UserCreate, UserOut
from app.services.guardian_linking import auto_link_parent_and_youth
from app.services.phone_normalization import normalize_phone

router = APIRouter(prefix="/api/auth", tags=["auth"])
compat_router = APIRouter(prefix="/auth", tags=["auth"])


def make_link_code(db: Session) -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(10):
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        if not db.scalar(select(UserProfile.id).where(UserProfile.link_code == code)):
            return code
    raise HTTPException(status_code=500, detail="تعذر إنشاء رمز ربط فريد")


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(request: Request, payload: UserCreate, db: Session = Depends(get_db)):
    if payload.password is None:
        raise HTTPException(status_code=422, detail="كلمة المرور مطلوبة عند إنشاء الحساب")
    email = payload.email.lower()
    if db.scalar(select(UserProfile.id).where(func.lower(UserProfile.email) == email)):
        raise HTTPException(status_code=409, detail="البريد الإلكتروني مستخدم")
    username = (payload.username or f"{email.split('@', 1)[0]}-{secrets.token_hex(3)}").lower()
    if db.scalar(select(UserProfile.id).where(func.lower(UserProfile.username) == username)):
        raise HTTPException(status_code=409, detail="اسم المستخدم مستخدم")
    is_first_user = db.scalar(select(func.count()).select_from(UserProfile)) == 0
    requested_role = payload.role or "youth"
    if not is_first_user and requested_role not in {"youth", "parent"}:
        raise HTTPException(status_code=403, detail="التسجيل العام متاح للشباب وأولياء الأمور فقط")
    role = "super_admin" if is_first_user else requested_role

    def build_user(user_role: str) -> UserProfile:
        return UserProfile(
            full_name=payload.full_name,
            email=email,
            username=username,
            phone=normalize_phone(payload.phone),
            guardian_phone=normalize_phone(payload.guardian_phone) if user_role == "youth" else None,
            password_hash=hash_password(payload.password),
            role=user_role,
            unit_id=None,
            stage_id=None,
            birth_date=payload.birth_date,
            stage=payload.stage,
            avatar_url=payload.avatar_url,
            link_code=make_link_code(db) if user_role == "youth" else None,
            status="active" if user_role == "super_admin" else "pending",
        )

    user = build_user(role)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        if db.scalar(select(UserProfile.id).where(func.lower(UserProfile.email) == email)):
            raise HTTPException(status_code=409, detail="البريد الإلكتروني مستخدم") from error
        if role != "super_admin" or db.scalar(select(UserProfile.id).where(UserProfile.role == "super_admin")) is None:
            raise
        user = build_user("youth")
        db.add(user)
        db.flush()
    db.add(AuditLog(
        user_id=user.id,
        action="register",
        target_table="user_profiles",
        target_id=user.id,
        created_by=user.id,
        device_id=request.headers.get("x-device-id", "")[:120] or None,
    ))
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id), user=user)


@router.post("/login", response_model=TokenOut)
@compat_router.post("/login", response_model=TokenOut)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    identifier = payload.identifier or payload.username or payload.email or ""
    if payload.email:
        user_query = func.lower(UserProfile.email) == payload.email.lower()
    elif "@" in identifier:
        user_query = func.lower(UserProfile.email) == identifier.lower()
    else:
        user_query = func.lower(UserProfile.username) == identifier.lower()
    user = db.scalar(select(UserProfile).where(user_query))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="البريد الإلكتروني أو كلمة المرور غير صحيحة")
    if user.status == "pending":
        raise HTTPException(status_code=403, detail="حسابك قيد مراجعة المشرف، وستتمكن من الدخول بعد اعتماده")
    if user.status != "active":
        raise HTTPException(status_code=401, detail="البريد الإلكتروني أو كلمة المرور غير صحيحة")
    return TokenOut(access_token=create_access_token(user.id), user=user)


@router.get("/me", response_model=UserOut)
@compat_router.get("/me", response_model=UserOut)
def me(user: UserProfile = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_my_contacts(
    payload: UserContactUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: UserProfile = Depends(get_current_user),
):
    changes = payload.model_dump(exclude_unset=True)
    if "guardian_phone" in changes and user.role != "youth":
        raise HTTPException(status_code=403, detail="رقم ولي الأمر متاح في الملف الشخصي للشاب فقط")
    for field in ("phone", "guardian_phone"):
        if field in changes:
            setattr(user, field, normalize_phone(changes[field]))
    auto_link_parent_and_youth(db, user, user.id)
    db.add(AuditLog(
        user_id=user.id,
        action="update_contacts",
        target_table="user_profiles",
        target_id=user.id,
        created_by=user.id,
        device_id=request.headers.get("x-device-id", "")[:120] or None,
    ))
    db.commit()
    db.refresh(user)
    return user
