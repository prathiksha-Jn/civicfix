"""
Module 4 — Near-Real-Time Polling API, Notifications & Secure Upload Serving.
Uses lightweight HTTP polling every 5 seconds via Fetch API (not WebSockets).
"""

from flask import Blueprint, abort, current_app, jsonify, request, send_from_directory

from app.extensions import db
from app.models.complaint import Complaint
from app.models.operations import Notification
from app.services.analytics_service import get_system_analytics
from app.services.auth_service import get_current_user, login_required
from app.services.workflow_service import detect_and_escalate_overdue

api_bp = Blueprint("api", __name__)


@api_bp.route("/uploads/<path:filename>")
def uploaded_file(filename: str):
    """Serve validated user-uploaded images from the persistent instance/uploads folder."""
    if ".." in filename or filename.startswith("/") or "\\" in filename:
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)


@api_bp.route("/api/poll")
def poll():
    """Return live notification counts, optional role KPIs, and optional tracked complaint status."""
    detect_and_escalate_overdue()
    user = get_current_user()
    payload = {
        "authenticated": bool(user),
        "unread_count": 0,
        "notifications": [],
        "kpis": None,
        "complaint": None,
    }

    ref = request.args.get("ref", "").strip().upper()
    if ref:
        c = Complaint.query.filter_by(reference_code=ref).first()
        if c:
            payload["complaint"] = {
                "reference_code": c.reference_code,
                "status": c.status,
                "priority": c.priority,
                "priority_score": c.priority_score,
                "upvote_count": c.upvote_count,
                "is_overdue": c.is_overdue,
                "has_after_proof": c.has_after_proof,
                "assigned_worker": c.assigned_worker.user.full_name if c.assigned_worker and c.assigned_worker.user else None,
                "updated_at": c.updated_at.strftime("%Y-%m-%d %H:%M"),
            }

    if user:
        notes = (
            Notification.query.filter_by(user_id=user.id)
            .order_by(Notification.created_at.desc())
            .limit(6)
            .all()
        )
        payload["unread_count"] = Notification.query.filter_by(user_id=user.id, is_read=False).count()
        payload["notifications"] = [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "level": n.level,
                "is_read": n.is_read,
                "created_at": n.created_at.strftime("%d %b, %H:%M"),
                "url": f"/complaints/{n.complaint.reference_code}" if n.complaint else None,
            }
            for n in notes
        ]

        if user.role == "admin":
            payload["kpis"] = get_system_analytics()["kpis"]
        elif user.role == "officer" and user.department_id:
            payload["kpis"] = get_system_analytics(user.department_id)["kpis"]
        elif user.role == "citizen":
            mine = Complaint.query.filter_by(reporter_id=user.id).all()
            payload["kpis"] = {
                "total": len(mine),
                "pending": sum(1 for c in mine if c.status in {"Submitted", "Verified"}),
                "in_progress": sum(1 for c in mine if c.status in {"Assigned", "In Progress"}),
                "resolved": sum(1 for c in mine if c.status in {"Resolved", "Closed"}),
                "overdue": sum(1 for c in mine if c.is_overdue and c.status not in {"Resolved", "Closed"}),
            }
        elif user.role == "worker" and user.worker_profile:
            tasks = Complaint.query.filter_by(assigned_worker_id=user.worker_profile.id).all()
            payload["kpis"] = {
                "assigned": sum(1 for c in tasks if c.status == "Assigned"),
                "in_progress": sum(1 for c in tasks if c.status == "In Progress"),
                "completed": sum(1 for c in tasks if c.status in {"Resolved", "Closed"}),
                "overdue": sum(1 for c in tasks if c.is_overdue and c.status not in {"Resolved", "Closed"}),
            }

    return jsonify(payload)


@api_bp.route("/api/notifications/read", methods=["POST"])
@login_required
def mark_notifications_read():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    nid = data.get("id")
    if nid:
        note = Notification.query.filter_by(id=int(nid), user_id=user.id).first()
        if note:
            note.is_read = True
    else:
        Notification.query.filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    unread = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    return jsonify({"ok": True, "unread_count": unread})


@api_bp.route("/api/analytics")
@login_required
def analytics_json():
    user = get_current_user()
    if user.role == "admin":
        return jsonify(get_system_analytics())
    if user.role == "officer" and user.department_id:
        return jsonify(get_system_analytics(user.department_id))
    return jsonify({"error": "Analytics restricted to admin and department officers."}), 403
