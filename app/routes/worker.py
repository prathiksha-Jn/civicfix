"""
Module 3 — Field Worker routes:
- Assigned task board & workload metrics
- Start work (Assigned -> In Progress)
- Upload after-resolution proof photo (required before resolving)
- Mark Resolved (In Progress -> Resolved)
- Work history view
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models.complaint import Complaint, ComplaintImage
from app.services.auth_service import get_current_user, role_required, save_uploaded_image
from app.services.workflow_service import detect_and_escalate_overdue, transition_status

worker_bp = Blueprint("worker", __name__, url_prefix="/worker")


@worker_bp.route("/dashboard")
@role_required("worker")
def dashboard():
    detect_and_escalate_overdue()
    user = get_current_user()
    profile = user.worker_profile
    if not profile:
        flash("Worker profile is missing. Contact your administrator.", "danger")
        return render_template("worker/dashboard.html", active_tasks=[], completed_tasks=[], stats={}, profile=None)

    all_tasks = (
        Complaint.query.filter_by(assigned_worker_id=profile.id)
        .order_by(Complaint.priority_score.desc(), Complaint.created_at.desc())
        .all()
    )
    active_tasks = [c for c in all_tasks if c.status in {"Assigned", "In Progress"}]
    completed_tasks = [c for c in all_tasks if c.status in {"Resolved", "Closed"}]

    stats = {
        "assigned": sum(1 for c in active_tasks if c.status == "Assigned"),
        "in_progress": sum(1 for c in active_tasks if c.status == "In Progress"),
        "completed": len(completed_tasks),
        "overdue": sum(1 for c in active_tasks if c.is_overdue),
        "capacity": profile.max_capacity,
    }
    return render_template(
        "worker/dashboard.html",
        active_tasks=active_tasks,
        completed_tasks=completed_tasks[:6],
        stats=stats,
        profile=profile,
    )


@worker_bp.route("/history")
@role_required("worker")
def history():
    user = get_current_user()
    profile = user.worker_profile
    tasks = []
    if profile:
        tasks = (
            Complaint.query.filter(
                Complaint.assigned_worker_id == profile.id,
                Complaint.status.in_(["Resolved", "Closed"]),
            )
            .order_by(Complaint.resolved_at.desc())
            .all()
        )
    return render_template("worker/history.html", tasks=tasks, profile=profile)


@worker_bp.route("/complaints/<int:complaint_id>/start", methods=["POST"])
@role_required("worker")
def start_work(complaint_id: int):
    user = get_current_user()
    profile = user.worker_profile
    complaint = db.get_or_404(Complaint, complaint_id)

    if not profile or complaint.assigned_worker_id != profile.id:
        flash("You are not assigned to this complaint.", "danger")
        return redirect(url_for("worker.dashboard"))

    ok, msg = transition_status(
        complaint,
        "In Progress",
        user,
        note=request.form.get("note", "").strip() or "Field worker started repair work on site.",
    )
    if ok:
        db.session.commit()
        flash(f"Started work on {complaint.reference_code}.", "success")
    else:
        db.session.rollback()
        flash(msg, "danger")
    return redirect(request.referrer or url_for("worker.dashboard"))


@worker_bp.route("/complaints/<int:complaint_id>/resolve", methods=["POST"])
@role_required("worker")
def resolve(complaint_id: int):
    user = get_current_user()
    profile = user.worker_profile
    complaint = db.get_or_404(Complaint, complaint_id)

    if not profile or complaint.assigned_worker_id != profile.id:
        flash("You are not assigned to this complaint.", "danger")
        return redirect(url_for("worker.dashboard"))

    proof_file = request.files.get("proof_photo")
    stored_name, original_name, err = save_uploaded_image(proof_file)
    if err:
        flash(err, "danger")
        return redirect(request.referrer or url_for("worker.dashboard"))

    if stored_name:
        db.session.add(
            ComplaintImage(
                complaint_id=complaint.id,
                image_type="after",
                filename=stored_name,
                original_name=original_name or stored_name,
                uploaded_by_id=user.id,
            )
        )
        db.session.flush()

    note = request.form.get("note", "").strip() or "Work completed with photographic proof."
    ok, msg = transition_status(complaint, "Resolved", user, note=note, require_proof=True)
    if ok:
        db.session.commit()
        flash(f"{complaint.reference_code} marked as Resolved! Citizen notified to verify.", "success")
    else:
        db.session.rollback()
        flash(msg, "warning")
    return redirect(request.referrer or url_for("worker.dashboard"))
