import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models import AuditLog, Domain, UserProfile
from app.routers import admin, auth, hierarchy, phase1, phase2, phase3, phase4, reports
from app.services.dropout_service import scan_dropout_alerts

DOMAIN_NAMES = [
    "الإيماني والشرعي",
    "التعليم الأكاديمي",
    "الثقافة والفكر",
    "التنمية والمهارات",
    "الوعي الاقتصادي وريادة الأعمال",
    "الاجتماعي والقيادي",
    "النشاط الرياضي",
]


def scan_dropout_once() -> None:
    with SessionLocal() as db:
        scan_dropout_alerts(db)
        db.commit()


async def dropout_scan_loop() -> None:
    while True:
        await asyncio.sleep(60 * 60)
        await asyncio.to_thread(scan_dropout_once)


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        existing = set(db.scalars(select(Domain.name)).all())
        for index, name in enumerate(DOMAIN_NAMES, start=1):
            if name not in existing:
                db.add(Domain(name=name, order_index=index))
        db.commit()
    await asyncio.to_thread(scan_dropout_once)
    scan_task = asyncio.create_task(dropout_scan_loop())
    yield
    scan_task.cancel()
    try:
        await scan_task
    except asyncio.CancelledError:
        pass


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials="*" not in settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def audit_api_mutations(request: Request, call_next):
    response = await call_next(request)
    if (
        response.status_code >= 400
        or request.method not in {"POST", "PUT", "PATCH", "DELETE"}
        or not request.url.path.startswith("/api/v1/")
    ):
        return response

    route = request.scope.get("route")
    entity_type = getattr(route, "path", request.url.path)
    if entity_type in {
        "/api/v1/users/bulk-import",
        "/api/v1/archive/{entity}/{record_id}/restore",
        "/api/v1/admin/pending-users/{user_id}/approve",
    }:
        return response

    authorization = request.headers.get("authorization", "")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else None
    actor_id = decode_access_token(token) if token else None
    if actor_id is None:
        return response

    path_params = request.scope.get("path_params", {})
    entity_id = next(
        (str(value) for key, value in path_params.items() if key.endswith("_id")),
        None,
    )
    device_id = request.headers.get("x-device-id")
    with SessionLocal() as db:
        actor = db.get(UserProfile, actor_id)
        if actor is not None and actor.status == "active":
            db.add(AuditLog(
                user_id=actor.id,
                action=f"{request.method} {entity_type}",
                target_table=entity_type,
                target_id=entity_id,
                created_by=actor.id,
                device_id=device_id[:120] if device_id else None,
            ))
            db.commit()
    return response

app.include_router(auth.router)
app.include_router(auth.compat_router)
app.include_router(admin.router)
app.include_router(hierarchy.router)
app.include_router(phase1.router)
app.include_router(phase1.sync_router)
app.include_router(phase2.router)
app.include_router(phase3.router)
app.include_router(phase4.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}


@app.get("/health")
def production_health():
    return {"status": "ok", "app": "Ishraqa"}
