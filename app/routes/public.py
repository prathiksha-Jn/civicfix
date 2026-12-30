"""
Public routes: Landing page, community complaint explorer, public tracking view,
and container health endpoint.
"""

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from sqlalchemy import or_

from app.models.complaint import Complaint, Upvote
from app.models.core import Category, Ward
from app.services.analytics_service import get_landing_stats
from app.services.auth_service import get_current_user
from app.services.smart_engine import recommend_workers
from app.services.workflow_service import detect_and_escalate_overdue

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def landing():
    detect_and_escalate_overdue()
    stats = get_landing_stats()
    categories = Category.query.order_by(Category.id.asc()).all()
    recent = Complaint.query.order_by(Complaint.created_at.desc()).limit(6).all()
    return render_template(
        "public/landing.html",
        stats=stats,
        categories=categories,
        recent_complaints=recent,
    )


@public_bp.route("/complaints")
def community_complaints():
    detect_and_escalate_overdue()
    user = get_current_user()

    q = request.args.get("q", "").strip()
    category_id = request.args.get("category", type=int)
    ward_id = request.args.get("ward", type=int)
    status = request.args.get("status", "").strip()
    priority = request.args.get("priority", "").strip()
    sort = request.args.get("sort", "newest").strip()

    query = Complaint.query
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Complaint.reference_code.ilike(like),
                Complaint.title.ilike(like),
                Complaint.address.ilike(like),
                Complaint.description.ilike(like),
            )
        )
    if category_id:
        query = query.filter_by(category_id=category_id)
    if ward_id:
        query = query.filter_by(ward_id=ward_id)
    if status:
        query = query.filter_by(status=status)
    if priority:
        query = query.filter_by(priority=priority)

    if sort == "upvotes":
        query = query.order_by(Complaint.upvote_count.desc(), Complaint.created_at.desc())
    elif sort == "priority":
        query = query.order_by(Complaint.priority_score.desc(), Complaint.created_at.desc())
    elif sort == "oldest":
        query = query.order_by(Complaint.created_at.asc())
    else:
        query = query.order_by(Complaint.created_at.desc())

    complaints = query.all()
    upvoted_ids = set()
    if user:
        upvoted_ids = {
            row.complaint_id
            for row in Upvote.query.filter_by(user_id=user.id).all()
        }

    return render_template(
        "public/complaints.html",
        complaints=complaints,
        categories=Category.query.order_by(Category.name.asc()).all(),
        wards=Ward.query.order_by(Ward.code.asc()).all(),
        upvoted_ids=upvoted_ids,
        filters={
            "q": q,
            "category": category_id,
            "ward": ward_id,
            "status": status,
            "priority": priority,
            "sort": sort,
        },
    )


@public_bp.route("/track")
def track_lookup():
    ref = request.args.get("ref", "").strip().upper()
    if ref:
        return redirect(url_for("public.track_complaint", reference_code=ref))
    return redirect(url_for("public.community_complaints"))


@public_bp.route("/complaints/<reference_code>")
def track_complaint(reference_code: str):
    detect_and_escalate_overdue()
    complaint = Complaint.query.filter_by(reference_code=reference_code.strip().upper()).first()
    if not complaint:
        abort(404)

    user = get_current_user()
    has_upvoted = False
    if user:
        has_upvoted = (
            Upvote.query.filter_by(complaint_id=complaint.id, user_id=user.id).first()
            is not None
        )

    recommendations = []
    if user and user.role in {"admin", "officer"}:
        recommendations = recommend_workers(complaint)

    return render_template(
        "public/track.html",
        complaint=complaint,
        has_upvoted=has_upvoted,
        recommendations=recommendations,
    )


@public_bp.route("/health")
def health():
    return jsonify({"status": "ok", "service": "civicfix"})
