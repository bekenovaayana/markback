from __future__ import annotations

import csv
import logging
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.responses import StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.db.session import get_db
from app.models.admin_audit_log import AdminAuditLog
from app.models.category import Category
from app.models.conversation import Conversation
from app.models.listing import Listing, ListingStatus
from app.models.message import Message
from app.models.payment import Payment, PaymentStatus
from app.models.promotion import Promotion, PromotionStatus
from app.models.promotion_package import PromotionPackage
from app.models.report import Report
from app.models.report import ReportStatus, ReportTargetType
from app.models.user import User, UserStatus
from app.services.admin_audit_service import AdminAuditService
from app.services.category_service import CategoryService
from app.services.listing_service import ListingService
from app.services.payment_service import PaymentService
from app.services.promotion_service import PromotionService
from app.repositories.user_repository import UserRepository
from app.schemas.report import ReportResolveRequest
from app.services.report_service import ReportService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin-panel"])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))


def _set_flash(request: Request, level: str, message: str) -> None:
    flashes = request.session.get("admin_flashes", [])
    flashes.append({"level": level, "message": message})
    request.session["admin_flashes"] = flashes


def _pop_flashes(request: Request) -> list[dict]:
    flashes = request.session.get("admin_flashes", [])
    request.session["admin_flashes"] = []
    return flashes


def _ensure_csrf_token(request: Request) -> str:
    token = request.session.get("admin_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["admin_csrf_token"] = token
    return token


def _validate_csrf(request: Request, token: str | None) -> None:
    expected = request.session.get("admin_csrf_token")
    if not expected or not token or expected != token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")


def _csrf_error_response(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="admin/error.html",
        context={
            "title": "Forbidden",
            "message": "Invalid CSRF token",
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
            "admin_user": None,
        },
        status_code=status.HTTP_403_FORBIDDEN,
    )


def get_admin_session_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("admin_user_id")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")
    user = UserRepository(db).get_by_id(int(user_id))
    if not user or user.status != UserStatus.ACTIVE or not user.is_admin:
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user


def _redirect_to_login() -> RedirectResponse:
    return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request) -> HTMLResponse:
    if request.session.get("admin_user_id"):
        return RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="admin/login.html",
        context={
            "title": "Admin Login",
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.post("/login", include_in_schema=False)
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        _set_flash(request, "error", "Invalid CSRF token")
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    user = UserRepository(db).get_by_email(email.strip().lower())
    if not user or not verify_password(password, user.password_hash):
        _set_flash(request, "error", "Invalid credentials")
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    if user.status != UserStatus.ACTIVE:
        _set_flash(request, "error", "Inactive account")
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    if not user.is_admin:
        _set_flash(request, "error", "Admin access required")
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    request.session["admin_user_id"] = user.id
    _set_flash(request, "success", "Logged in successfully")
    return RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout", include_in_schema=False)
def logout(request: Request, csrf_token: str = Form(...)) -> RedirectResponse:
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    request.session.clear()
    return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)


@router.get("", include_in_schema=False)
def admin_index() -> RedirectResponse:
    return RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/reports", response_class=HTMLResponse, include_in_schema=False)
def reports_list(
    request: Request,
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    target_type_filter: ReportTargetType | None = Query(default=None, alias="target_type"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        admin_user = get_admin_session_user(request, db)
    except HTTPException:
        return _redirect_to_login()

    items, total = ReportService(db).list_reports(
        actor=admin_user,
        status_filter=status_filter,
        target_type_filter=target_type_filter,
        page=page,
        page_size=page_size,
    )
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return templates.TemplateResponse(
        request=request,
        name="admin/reports_list.html",
        context={
            "title": "Reports",
            "admin_user": admin_user,
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "status_filter": status_filter.value if status_filter else "",
            "target_type_filter": target_type_filter.value if target_type_filter else "",
            "status_options": [e.value for e in ReportStatus],
            "target_type_options": [e.value for e in ReportTargetType],
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/reports/{report_id}", response_class=HTMLResponse, include_in_schema=False)
def report_detail(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        admin_user = get_admin_session_user(request, db)
    except HTTPException:
        return _redirect_to_login()

    try:
        report = ReportService(db).get_report(actor=admin_user, report_id=report_id)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            _set_flash(request, "error", "Report not found")
            return RedirectResponse(url="/admin/reports", status_code=status.HTTP_303_SEE_OTHER)
        raise

    return templates.TemplateResponse(
        request=request,
        name="admin/report_detail.html",
        context={
            "title": f"Report #{report.id}",
            "admin_user": admin_user,
            "report": report,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.post("/reports/{report_id}/resolve", include_in_schema=False)
def resolve_report(
    report_id: int,
    request: Request,
    resolution_note: str | None = Form(default=None),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        admin_user = get_admin_session_user(request, db)
    except HTTPException:
        return _redirect_to_login()
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)

    report = ReportService(db).resolve_report(
        actor=admin_user,
        report_id=report_id,
        resolution_note=ReportResolveRequest(resolution_note=resolution_note).resolution_note,
    )
    logger.info("Admin moderation action: admin_id=%s report_id=%s action=resolve", admin_user.id, report.id)
    _set_flash(request, "success", f"Report #{report.id} resolved")
    return RedirectResponse(url=f"/admin/reports/{report_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/reports/{report_id}/dismiss", include_in_schema=False)
def dismiss_report(
    report_id: int,
    request: Request,
    resolution_note: str | None = Form(default=None),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        admin_user = get_admin_session_user(request, db)
    except HTTPException:
        return _redirect_to_login()
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)

    report = ReportService(db).dismiss_report(
        actor=admin_user,
        report_id=report_id,
        resolution_note=ReportResolveRequest(resolution_note=resolution_note).resolution_note,
    )
    logger.info("Admin moderation action: admin_id=%s report_id=%s action=dismiss", admin_user.id, report.id)
    _set_flash(request, "success", f"Report #{report.id} dismissed")
    return RedirectResponse(url=f"/admin/reports/{report_id}", status_code=status.HTTP_303_SEE_OTHER)


def _admin_or_login(request: Request, db: Session) -> User | RedirectResponse:
    try:
        return get_admin_session_user(request, db)
    except HTTPException:
        return _redirect_to_login()


def _normalize_dt(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _init_daily_points(days: int = 7) -> tuple[list[datetime], dict[str, int]]:
    today = datetime.now(timezone.utc).date()
    labels = [(today - timedelta(days=(days - 1 - i))) for i in range(days)]
    points = {d.isoformat(): 0 for d in labels}
    return [datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc) for d in labels], points


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
def dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user

    now = datetime.now(timezone.utc)
    start_dt = now - timedelta(days=6)
    days_axis, users_points = _init_daily_points(7)
    _, listings_points = _init_daily_points(7)
    _, reports_points = _init_daily_points(7)
    _, payments_points = _init_daily_points(7)
    payment_revenue_points: dict[str, Decimal] = {k: Decimal("0") for k in payments_points}
    total_revenue_7d = Decimal("0")

    stats = {
        "total_users": int(db.execute(select(func.count(User.id))).scalar_one()),
        "active_users": int(db.execute(select(func.count(User.id)).where(User.status == UserStatus.ACTIVE)).scalar_one()),
        "blocked_users": int(db.execute(select(func.count(User.id)).where(User.status == UserStatus.SUSPENDED)).scalar_one()),
        "total_listings": int(db.execute(select(func.count(Listing.id))).scalar_one()),
        "pending_listings": int(db.execute(select(func.count(Listing.id)).where(Listing.status == ListingStatus.PENDING_REVIEW)).scalar_one()),
        "active_listings": int(db.execute(select(func.count(Listing.id)).where(Listing.status == ListingStatus.ACTIVE)).scalar_one()),
        "rejected_listings": int(db.execute(select(func.count(Listing.id)).where(Listing.status == ListingStatus.REJECTED)).scalar_one()),
        "total_conversations": int(db.execute(select(func.count(Conversation.id))).scalar_one()),
        "total_messages": int(db.execute(select(func.count(Message.id))).scalar_one()),
        "total_reports": int(db.execute(select(func.count(Report.id))).scalar_one()),
        "total_payments": int(db.execute(select(func.count(Payment.id))).scalar_one()),
        "total_revenue": str(
            db.execute(
                select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == PaymentStatus.SUCCESSFUL)
            ).scalar_one()
        ),
        "active_promotions": int(
            db.execute(select(func.count(Promotion.id)).where(Promotion.status == PromotionStatus.ACTIVE)).scalar_one()
        ),
        "pending_reports": int(db.execute(select(func.count(Report.id)).where(Report.status == ReportStatus.PENDING)).scalar_one()),
        "under_review_reports": int(
            db.execute(select(func.count(Report.id)).where(Report.status == ReportStatus.UNDER_REVIEW)).scalar_one()
        ),
        "new_users_7d": 0,
        "new_listings_7d": 0,
        "new_reports_7d": 0,
        "successful_payments_7d": 0,
        "successful_revenue_7d": "0",
    }

    recent_users_rows = db.execute(select(User.created_at).where(User.created_at >= start_dt)).scalars().all()
    recent_listings_rows = db.execute(select(Listing.created_at).where(Listing.created_at >= start_dt)).scalars().all()
    recent_reports_rows = db.execute(select(Report.created_at).where(Report.created_at >= start_dt)).scalars().all()
    successful_payments_rows = db.execute(
        select(Payment.paid_at, Payment.amount).where(
            Payment.status == PaymentStatus.SUCCESSFUL,
            Payment.paid_at.is_not(None),
            Payment.paid_at >= start_dt,
        )
    ).all()

    for dt in recent_users_rows:
        normalized = _normalize_dt(dt)
        if normalized is None:
            continue
        key = normalized.date().isoformat()
        if key in users_points:
            users_points[key] += 1
            stats["new_users_7d"] += 1
    for dt in recent_listings_rows:
        normalized = _normalize_dt(dt)
        if normalized is None:
            continue
        key = normalized.date().isoformat()
        if key in listings_points:
            listings_points[key] += 1
            stats["new_listings_7d"] += 1
    for dt in recent_reports_rows:
        normalized = _normalize_dt(dt)
        if normalized is None:
            continue
        key = normalized.date().isoformat()
        if key in reports_points:
            reports_points[key] += 1
            stats["new_reports_7d"] += 1
    for paid_at, amount in successful_payments_rows:
        normalized = _normalize_dt(paid_at)
        if normalized is None:
            continue
        key = normalized.date().isoformat()
        if key in payments_points:
            payments_points[key] += 1
            payment_revenue_points[key] = payment_revenue_points[key] + Decimal(str(amount or 0))
            stats["successful_payments_7d"] += 1
            total_revenue_7d += Decimal(str(amount or 0))
    stats["successful_revenue_7d"] = str(total_revenue_7d)

    def _pack(points: dict[str, int], revenue: dict[str, Decimal] | None = None) -> list[dict]:
        data: list[dict] = []
        for day in days_axis:
            key = day.date().isoformat()
            data.append(
                {
                    "label": day.strftime("%d %b"),
                    "count": points.get(key, 0),
                    "revenue": str((revenue or {}).get(key, Decimal("0"))),
                }
            )
        return data

    trend_users = _pack(users_points)
    trend_listings = _pack(listings_points)
    trend_reports = _pack(reports_points)
    trend_payments = _pack(payments_points, payment_revenue_points)

    trend_meta = {
        "users_max": max((x["count"] for x in trend_users), default=1),
        "listings_max": max((x["count"] for x in trend_listings), default=1),
        "reports_max": max((x["count"] for x in trend_reports), default=1),
        "payments_max": max((x["count"] for x in trend_payments), default=1),
        "revenue_max": max((Decimal(str(x["revenue"])) for x in trend_payments), default=Decimal("1")),
    }
    trend_meta["revenue_max_float"] = float(trend_meta["revenue_max"])

    top_categories = db.execute(
        select(Category.name, func.count(Listing.id).label("cnt"))
        .join(Listing, Listing.category_id == Category.id)
        .where(Listing.deleted_at.is_(None))
        .group_by(Category.id, Category.name)
        .order_by(func.count(Listing.id).desc(), Category.name.asc())
        .limit(5)
    ).all()
    top_cities = db.execute(
        select(Listing.city, func.count(Listing.id).label("cnt"))
        .where(Listing.deleted_at.is_(None), Listing.city.is_not(None))
        .group_by(Listing.city)
        .order_by(func.count(Listing.id).desc(), Listing.city.asc())
        .limit(5)
    ).all()
    recent_pending_reports = db.execute(
        select(Report).where(Report.status == ReportStatus.PENDING).order_by(Report.created_at.desc(), Report.id.desc()).limit(8)
    ).scalars().all()
    recent_audit = db.execute(
        select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc()).limit(8)
    ).scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="admin/dashboard.html",
        context={
            "title": "Dashboard",
            "admin_user": admin_user,
            "stats": stats,
            "trend_users": trend_users,
            "trend_listings": trend_listings,
            "trend_reports": trend_reports,
            "trend_payments": trend_payments,
            "trend_meta": trend_meta,
            "top_categories": top_categories,
            "top_cities": top_cities,
            "recent_pending_reports": recent_pending_reports,
            "recent_audit": recent_audit,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/users", response_class=HTMLResponse, include_in_schema=False)
def users_list(
    request: Request,
    q: str | None = Query(default=None),
    status: UserStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user

    stmt = select(User).order_by(User.created_at.desc(), User.id.desc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where((User.email.ilike(like)) | (User.full_name.ilike(like)))
    if status is not None:
        stmt = stmt.where(User.status == status)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return templates.TemplateResponse(
        request=request,
        name="admin/users_list.html",
        context={
            "title": "Users",
            "admin_user": admin_user,
            "items": items,
            "q": q,
            "status": status.value if status else "",
            "status_options": [s.value for s in UserStatus],
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/users/{user_id}", response_class=HTMLResponse, include_in_schema=False)
def user_detail(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user

    user = UserRepository(db).get_by_id(user_id)
    if not user:
        _set_flash(request, "error", "User not found")
        return RedirectResponse(url="/admin/users", status_code=status.HTTP_303_SEE_OTHER)

    listings_total = int(db.execute(select(func.count(Listing.id)).where(Listing.owner_id == user.id)).scalar_one())
    listings_active = int(
        db.execute(select(func.count(Listing.id)).where(Listing.owner_id == user.id, Listing.status == ListingStatus.ACTIVE)).scalar_one()
    )
    listings_pending = int(
        db.execute(
            select(func.count(Listing.id)).where(Listing.owner_id == user.id, Listing.status == ListingStatus.PENDING_REVIEW)
        ).scalar_one()
    )
    payments_total = int(db.execute(select(func.count(Payment.id)).where(Payment.user_id == user.id)).scalar_one())
    payments_success = int(
        db.execute(
            select(func.count(Payment.id)).where(Payment.user_id == user.id, Payment.status == PaymentStatus.SUCCESSFUL)
        ).scalar_one()
    )
    payments_revenue = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.user_id == user.id, Payment.status == PaymentStatus.SUCCESSFUL)
    ).scalar_one()
    reports_submitted = int(db.execute(select(func.count(Report.id)).where(Report.reporter_user_id == user.id)).scalar_one())
    reports_reviewed = int(db.execute(select(func.count(Report.id)).where(Report.reviewed_by_admin_id == user.id)).scalar_one())
    conversations_total = int(
        db.execute(
            select(func.count(Conversation.id)).where(
                (Conversation.participant_a_id == user.id) | (Conversation.participant_b_id == user.id)
            )
        ).scalar_one()
    )
    messages_sent = int(db.execute(select(func.count(Message.id)).where(Message.sender_id == user.id)).scalar_one())

    recent_listings = db.execute(
        select(Listing).where(Listing.owner_id == user.id).order_by(Listing.created_at.desc(), Listing.id.desc()).limit(8)
    ).scalars().all()
    recent_payments = db.execute(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc(), Payment.id.desc()).limit(8)
    ).scalars().all()
    recent_reports = db.execute(
        select(Report).where(Report.reporter_user_id == user.id).order_by(Report.created_at.desc(), Report.id.desc()).limit(8)
    ).scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="admin/user_detail.html",
        context={
            "title": f"User #{user.id}",
            "admin_user": admin_user,
            "user": user,
            "stats": {
                "listings_total": listings_total,
                "listings_active": listings_active,
                "listings_pending": listings_pending,
                "payments_total": payments_total,
                "payments_success": payments_success,
                "payments_revenue": str(payments_revenue),
                "reports_submitted": reports_submitted,
                "reports_reviewed": reports_reviewed,
                "conversations_total": conversations_total,
                "messages_sent": messages_sent,
            },
            "recent_listings": recent_listings,
            "recent_payments": recent_payments,
            "recent_reports": recent_reports,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/export/users.csv", include_in_schema=False)
def export_users_csv(
    request: Request,
    q: str | None = Query(default=None),
    user_status_filter: UserStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")

    stmt = select(User).order_by(User.created_at.desc(), User.id.desc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where((User.email.ilike(like)) | (User.full_name.ilike(like)))
    if user_status_filter is not None:
        stmt = stmt.where(User.status == user_status_filter)
    items = db.execute(stmt).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "full_name", "email", "status", "is_admin", "city", "created_at"])
    for user in items:
        writer.writerow(
            [
                user.id,
                user.full_name,
                user.email,
                user.status.value,
                "1" if user.is_admin else "0",
                user.city or "",
                user.created_at.isoformat() if user.created_at else "",
            ]
        )
    filename = f"users_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/users/{user_id}/suspend", include_in_schema=False)
def suspend_user(user_id: int, request: Request, csrf_token: str = Form(...), db: Session = Depends(get_db)) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)
    user = UserRepository(db).get_by_id(user_id)
    if user:
        user.status = UserStatus.SUSPENDED
        AdminAuditService(db).log_action(actor=admin_user, action="user_suspend", target_type="user", target_id=user_id)
        db.commit()
        _set_flash(request, "success", f"User #{user_id} suspended")
    return RedirectResponse(url="/admin/users", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/users/{user_id}/activate", include_in_schema=False)
def activate_user(user_id: int, request: Request, csrf_token: str = Form(...), db: Session = Depends(get_db)) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)
    user = UserRepository(db).get_by_id(user_id)
    if user:
        user.status = UserStatus.ACTIVE
        AdminAuditService(db).log_action(actor=admin_user, action="user_activate", target_type="user", target_id=user_id)
        db.commit()
        _set_flash(request, "success", f"User #{user_id} activated")
    return RedirectResponse(url="/admin/users", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/listings", response_class=HTMLResponse, include_in_schema=False)
def listings_list(
    request: Request,
    q: str | None = Query(default=None),
    status_filter: ListingStatus | None = Query(default=None, alias="status"),
    owner_id: int | None = Query(default=None),
    listing_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    stmt = select(Listing).where(Listing.deleted_at.is_(None)).order_by(Listing.created_at.desc(), Listing.id.desc())
    if listing_id is not None:
        stmt = stmt.where(Listing.id == listing_id)
    if owner_id is not None:
        stmt = stmt.where(Listing.owner_id == owner_id)
    if q:
        stmt = stmt.where(Listing.title.ilike(f"%{q.strip()}%"))
    if status_filter:
        stmt = stmt.where(Listing.status == status_filter)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return templates.TemplateResponse(
        request=request,
        name="admin/listings_list.html",
        context={
            "title": "Listings",
            "admin_user": admin_user,
            "items": items,
            "q": q,
            "owner_id": owner_id,
            "listing_id": listing_id,
            "status": status_filter.value if status_filter else "",
            "status_options": [s.value for s in ListingStatus],
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/export/listings.csv", include_in_schema=False)
def export_listings_csv(
    request: Request,
    q: str | None = Query(default=None),
    status_filter: ListingStatus | None = Query(default=None, alias="status"),
    owner_id: int | None = Query(default=None),
    listing_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")

    stmt = select(Listing).where(Listing.deleted_at.is_(None)).order_by(Listing.created_at.desc(), Listing.id.desc())
    if listing_id is not None:
        stmt = stmt.where(Listing.id == listing_id)
    if owner_id is not None:
        stmt = stmt.where(Listing.owner_id == owner_id)
    if q:
        stmt = stmt.where(Listing.title.ilike(f"%{q.strip()}%"))
    if status_filter:
        stmt = stmt.where(Listing.status == status_filter)
    items = db.execute(stmt).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "owner_id",
            "category_id",
            "title",
            "status",
            "price",
            "currency",
            "city",
            "created_at",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item.id,
                item.owner_id,
                item.category_id,
                item.title,
                item.status.value,
                str(item.price),
                item.currency,
                item.city,
                item.created_at.isoformat() if item.created_at else "",
            ]
        )
    filename = f"listings_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _moderate_listing_action(
    *,
    request: Request,
    listing_id: int,
    action: str,
    csrf_token: str,
    moderation_note: str | None,
    db: Session,
) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)

    service = ListingService(db)
    if action == "approve":
        service.approve_listing(listing_id=listing_id, moderation_note=moderation_note)
    elif action == "reject":
        service.reject_listing(listing_id=listing_id, moderation_note=moderation_note)
    else:
        service.archive_listing(listing_id=listing_id, moderation_note=moderation_note)
    AdminAuditService(db).log_action(
        actor=admin_user,
        action=f"listing_{action}",
        target_type="listing",
        target_id=listing_id,
        details={"moderation_note": moderation_note or ""},
    )
    db.commit()
    _set_flash(request, "success", f"Listing #{listing_id} {action}d")
    return RedirectResponse(url="/admin/listings", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/listings/{listing_id}/approve", include_in_schema=False)
def admin_approve_listing_page(
    listing_id: int,
    request: Request,
    csrf_token: str = Form(...),
    moderation_note: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    return _moderate_listing_action(
        request=request,
        listing_id=listing_id,
        action="approve",
        csrf_token=csrf_token,
        moderation_note=moderation_note,
        db=db,
    )


@router.post("/listings/{listing_id}/reject", include_in_schema=False)
def admin_reject_listing_page(
    listing_id: int,
    request: Request,
    csrf_token: str = Form(...),
    moderation_note: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    return _moderate_listing_action(
        request=request,
        listing_id=listing_id,
        action="reject",
        csrf_token=csrf_token,
        moderation_note=moderation_note,
        db=db,
    )


@router.post("/listings/{listing_id}/archive", include_in_schema=False)
def admin_archive_listing_page(
    listing_id: int,
    request: Request,
    csrf_token: str = Form(...),
    moderation_note: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    return _moderate_listing_action(
        request=request,
        listing_id=listing_id,
        action="archive",
        csrf_token=csrf_token,
        moderation_note=moderation_note,
        db=db,
    )


@router.get("/categories", response_class=HTMLResponse, include_in_schema=False)
def categories_list(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    items, _ = CategoryService(db).list_all(page=1, page_size=500)
    return templates.TemplateResponse(
        request=request,
        name="admin/categories_list.html",
        context={
            "title": "Categories",
            "admin_user": admin_user,
            "items": items,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.post("/categories/create", include_in_schema=False)
def create_category(
    request: Request,
    name: str = Form(...),
    slug: str = Form(...),
    display_order: int = Form(default=0),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)
    CategoryService(db).create(data={"name": name.strip(), "slug": slug.strip(), "display_order": display_order, "is_active": True})
    AdminAuditService(db).log_action(actor=admin_user, action="category_create", target_type="category")
    db.commit()
    _set_flash(request, "success", "Category created")
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/categories/{category_id}/toggle", include_in_schema=False)
def toggle_category(
    category_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)
    item = db.get(Category, category_id)
    if item:
        item.is_active = not bool(item.is_active)
        AdminAuditService(db).log_action(actor=admin_user, action="category_toggle", target_type="category", target_id=category_id)
        db.commit()
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/payments", response_class=HTMLResponse, include_in_schema=False)
def payments_list(
    request: Request,
    status_filter: PaymentStatus | None = Query(default=None, alias="status"),
    provider: str | None = Query(default=None),
    user_id: int | None = Query(default=None),
    listing_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    stmt = select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc())
    if status_filter is not None:
        stmt = stmt.where(Payment.status == status_filter)
    if provider:
        stmt = stmt.where(Payment.provider == provider.strip())
    if user_id is not None:
        stmt = stmt.where(Payment.user_id == user_id)
    if listing_id is not None:
        stmt = stmt.where(Payment.listing_id == listing_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return templates.TemplateResponse(
        request=request,
        name="admin/payments_list.html",
        context={
            "title": "Payments",
            "admin_user": admin_user,
            "items": items,
            "status": status_filter.value if status_filter else "",
            "status_options": [s.value for s in PaymentStatus],
            "provider": provider or "",
            "user_id": user_id,
            "listing_id": listing_id,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/export/payments.csv", include_in_schema=False)
def export_payments_csv(
    request: Request,
    status_filter: PaymentStatus | None = Query(default=None, alias="status"),
    provider: str | None = Query(default=None),
    user_id: int | None = Query(default=None),
    listing_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")

    stmt = select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc())
    if status_filter is not None:
        stmt = stmt.where(Payment.status == status_filter)
    if provider:
        stmt = stmt.where(Payment.provider == provider.strip())
    if user_id is not None:
        stmt = stmt.where(Payment.user_id == user_id)
    if listing_id is not None:
        stmt = stmt.where(Payment.listing_id == listing_id)
    items = db.execute(stmt).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "user_id",
            "listing_id",
            "amount",
            "currency",
            "status",
            "provider",
            "provider_reference",
            "paid_at",
            "created_at",
        ]
    )
    for p in items:
        writer.writerow(
            [
                p.id,
                p.user_id,
                p.listing_id or "",
                str(p.amount),
                p.currency,
                p.status.value,
                p.provider,
                p.provider_reference or "",
                p.paid_at.isoformat() if p.paid_at else "",
                p.created_at.isoformat() if p.created_at else "",
            ]
        )
    filename = f"payments_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/promotions", response_class=HTMLResponse, include_in_schema=False)
def promotions_list(
    request: Request,
    q: str | None = Query(default=None),
    is_active: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    stmt = select(PromotionPackage).order_by(PromotionPackage.display_order.asc(), PromotionPackage.id.asc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (PromotionPackage.code.ilike(like)) | (PromotionPackage.title.ilike(like))
        )
    active_value: bool | None = None
    if is_active is not None and is_active != "":
        active_value = is_active.lower() == "true"
    if active_value is not None:
        stmt = stmt.where(PromotionPackage.is_active == active_value)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    packages = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return templates.TemplateResponse(
        request=request,
        name="admin/promotions_list.html",
        context={
            "title": "Promotions",
            "admin_user": admin_user,
            "packages": packages,
            "q": q or "",
            "is_active": active_value,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.post("/promotions/packages/create", include_in_schema=False)
def create_package(
    request: Request,
    code: str = Form(...),
    title: str = Form(...),
    days: int = Form(default=7),
    price: float = Form(default=1.0),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)
    PromotionService(db).create_package(
        data={
            "code": code.strip(),
            "title": title.strip(),
            "days": days,
            "price": Decimal(str(price)),
            "currency": "USD",
            "promotion_type": "boosted",
            "is_active": True,
            "display_order": 0,
        }
    )
    AdminAuditService(db).log_action(actor=admin_user, action="promotion_package_create", target_type="promotion_package")
    db.commit()
    return RedirectResponse(url="/admin/promotions", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/promotions/packages/{package_id}/toggle", include_in_schema=False)
def toggle_package(
    package_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    try:
        _validate_csrf(request, csrf_token)
    except HTTPException:
        return _csrf_error_response(request)
    item = db.get(PromotionPackage, package_id)
    if item:
        item.is_active = not bool(item.is_active)
        AdminAuditService(db).log_action(actor=admin_user, action="promotion_package_toggle", target_type="promotion_package", target_id=package_id)
        db.commit()
    return RedirectResponse(url="/admin/promotions", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/audit-logs", response_class=HTMLResponse, include_in_schema=False)
def audit_logs_list(
    request: Request,
    action: str | None = Query(default=None),
    admin_user_id: int | None = Query(default=None),
    target_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        return admin_user
    stmt = select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
    if action:
        stmt = stmt.where(AdminAuditLog.action == action.strip())
    if admin_user_id is not None:
        stmt = stmt.where(AdminAuditLog.admin_user_id == admin_user_id)
    if target_type:
        stmt = stmt.where(AdminAuditLog.target_type == target_type.strip())
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    actions = db.execute(select(AdminAuditLog.action).distinct().order_by(AdminAuditLog.action.asc())).scalars().all()
    target_types = db.execute(
        select(AdminAuditLog.target_type)
        .where(AdminAuditLog.target_type.is_not(None))
        .distinct()
        .order_by(AdminAuditLog.target_type.asc())
    ).scalars().all()
    return templates.TemplateResponse(
        request=request,
        name="admin/audit_logs_list.html",
        context={
            "title": "Audit Logs",
            "admin_user": admin_user,
            "items": items,
            "action": action or "",
            "admin_user_id": admin_user_id,
            "target_type": target_type or "",
            "actions": actions,
            "target_types": target_types,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "flashes": _pop_flashes(request),
            "csrf_token": _ensure_csrf_token(request),
        },
    )


@router.get("/export/audit-logs.csv", include_in_schema=False)
def export_audit_logs_csv(
    request: Request,
    action: str | None = Query(default=None),
    admin_user_id: int | None = Query(default=None),
    target_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")

    stmt = select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
    if action:
        stmt = stmt.where(AdminAuditLog.action == action.strip())
    if admin_user_id is not None:
        stmt = stmt.where(AdminAuditLog.admin_user_id == admin_user_id)
    if target_type:
        stmt = stmt.where(AdminAuditLog.target_type == target_type.strip())
    items = db.execute(stmt).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "admin_user_id", "action", "target_type", "target_id", "details_json", "created_at"])
    for item in items:
        writer.writerow(
            [
                item.id,
                item.admin_user_id,
                item.action,
                item.target_type or "",
                item.target_id or "",
                item.details_json or "",
                item.created_at.isoformat() if item.created_at else "",
            ]
        )
    filename = f"audit_logs_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/reports.csv", include_in_schema=False)
def export_reports_csv(
    request: Request,
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    target_type_filter: ReportTargetType | None = Query(default=None, alias="target_type"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    admin_user = _admin_or_login(request, db)
    if isinstance(admin_user, RedirectResponse):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")

    items, _ = ReportService(db).list_reports(
        actor=admin_user,
        status_filter=status_filter,
        target_type_filter=target_type_filter,
        page=1,
        page_size=100000,
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "status",
            "target_type",
            "target_id",
            "reason_code",
            "reason_text",
            "reporter_user_id",
            "reviewed_by_admin_id",
            "reviewed_at",
            "created_at",
        ]
    )
    for r in items:
        writer.writerow(
            [
                r.id,
                r.status.value,
                r.target_type.value,
                r.target_id,
                r.reason_code.value,
                r.reason_text or "",
                r.reporter_user_id,
                r.reviewed_by_admin_id or "",
                r.reviewed_at.isoformat() if r.reviewed_at else "",
                r.created_at.isoformat() if r.created_at else "",
            ]
        )
    filename = f"reports_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
