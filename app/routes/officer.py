"""
Module 3 — Department Officer routes:
- Department-scoped dashboard with live analytics
- Smart worker recommendation & manual override assignment
- Worker availability toggle
- Resource inventory & complaint allocation/return
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models.complaint import Complaint
from app.models.core import Department, Worker
from app.models.operations import Resource, ResourceAllocation
from app.services.analytics_service import get_system_analytics
from app.services.auth_service import get_current_user, role_required
from app.services.smart_engine import recommend_workers
from app.services.workflow_service import (
    allocate_resource_to_complaint,
    assign_worker_to_complaint,
    detect_and_escalate_overdue,
    return_resource_allocation,
)

officer_bp = Blueprint("officer", __name__, url_prefix="/officer")


@officer_bp.route("/dashboard")
@role_required("officer")
def dashboard():
    detect_and_escalate_overdue()
    user = get_current_user()
    if not user.department_id:
        flash("No department is linked to your officer account yet.", "warning")
        return render_template("officer/dashboard.html", complaints=[], analytics=get_system_analytics(-1), workers=[], resources=[], rec_map={}, status_filter="", department=None)

    status_filter = request.args.get("status", "").strip()
    query = Complaint.query.filter_by(department_id=user.department_id)
    if status_filter:
        query = query.filter_by(status=status_filter)

    complaints = query.order_by(Complaint.priority_score.desc(), Complaint.created_at.desc()).all()
    workers = Worker.query.filter_by(department_id=user.department_id).all()
    resources = Resource.query.filter_by(department_id=user.department_id).order_by(Resource.name.asc()).all()
    analytics = get_system_analytics(department_id=user.department_id)

    rec_map = {}
    for c in complaints:
        if c.status in {"Verified", "Assigned"}:
            rec_map[c.id] = recommend_workers(c)

    return render_template(
        "officer/dashboard.html",
        complaints=complaints,
        workers=workers,
        resources=resources,
        analytics=analytics,
        rec_map=rec_map,
        status_filter=status_filter,
        department=user.department,
    )


@officer_bp.route("/complaints/<int:complaint_id>/assign", methods=["POST"])
@role_required("officer", "admin")
def assign_worker(complaint_id: int):
    actor = get_current_user()
    complaint = db.get_or_404(Complaint, complaint_id)
    if actor.role == "officer" and complaint.department_id != actor.department_id:
        flash("You can only assign complaints inside your own department.", "danger")
        return redirect(url_for("officer.dashboard"))

    worker_id = request.form.get("worker_id", type=int)
    notes = request.form.get("notes", "").strip()
    worker = db.session.get(Worker, worker_id) if worker_id else None
    if not worker:
        flash("Please choose a valid field worker.", "danger")
        return redirect(request.referrer or url_for("officer.dashboard"))

    ok, msg = assign_worker_to_complaint(complaint, worker, actor, notes=notes)
    if ok:
        db.session.commit()
        flash(msg, "success")
    else:
        db.session.rollback()
        flash(msg, "danger")
    return redirect(request.referrer or url_for("officer.dashboard"))


@officer_bp.route("/workers", methods=["GET", "POST"])
@role_required("officer", "admin")
def workers():
    actor = get_current_user()
    if request.method == "POST":
        wid = request.form.get("worker_id", type=int)
        worker = db.get_or_404(Worker, wid)
        if actor.role == "officer" and worker.department_id != actor.department_id:
            flash("Unauthorized department worker.", "danger")
            return redirect(url_for("officer.workers"))
        worker.is_available = not worker.is_available
        db.session.commit()
        flash(
            f"{worker.user.full_name} marked {'Available' if worker.is_available else 'Unavailable'}.",
            "success",
        )
        return redirect(url_for("officer.workers"))

    wq = Worker.query
    if actor.role == "officer":
        wq = wq.filter_by(department_id=actor.department_id)
    return render_template("officer/workers.html", workers=wq.all())


@officer_bp.route("/resources", methods=["GET", "POST"])
@role_required("officer", "admin")
def resources():
    actor = get_current_user()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            name = request.form.get("name", "").strip()
            rtype = request.form.get("resource_type", "tool").strip()
            unit = request.form.get("unit", "units").strip()
            qty = request.form.get("total_quantity", type=int) or 0
            dept_id = actor.department_id if actor.role == "officer" else request.form.get("department_id", type=int)
            if not name or qty <= 0 or not dept_id:
                flash("Please provide valid resource name and positive quantity.", "danger")
            else:
                db.session.add(
                    Resource(
                        name=name,
                        resource_type=rtype if rtype in {"tool", "material"} else "tool",
                        unit=unit,
                        total_quantity=qty,
                        available_quantity=qty,
                        department_id=dept_id,
                    )
                )
                db.session.commit()
                flash(f"Added {qty} {unit} of {name} to inventory.", "success")

        elif action == "allocate":
            rid = request.form.get("resource_id", type=int)
            cid = request.form.get("complaint_id", type=int)
            qty = request.form.get("quantity", type=int) or 0
            resource = db.get_or_404(Resource, rid)
            complaint = db.get_or_404(Complaint, cid)
            if actor.role == "officer" and (resource.department_id != actor.department_id or complaint.department_id != actor.department_id):
                flash("You can only allocate resources to complaints in your own department.", "danger")
                return redirect(request.referrer or url_for("officer.resources"))
            ok, msg = allocate_resource_to_complaint(complaint, resource, qty, actor)
            if ok:
                db.session.commit()
                flash(msg, "success")
            else:
                db.session.rollback()
                flash(msg, "danger")

        elif action == "return":
            aid = request.form.get("allocation_id", type=int)
            alloc = db.get_or_404(ResourceAllocation, aid)
            if actor.role == "officer" and alloc.resource.department_id != actor.department_id:
                flash("Unauthorized resource allocation.", "danger")
            else:
                ok, msg = return_resource_allocation(alloc, actor)
                if ok:
                    db.session.commit()
                    flash(msg, "success")
                else:
                    db.session.rollback()
                    flash(msg, "danger")

        return redirect(request.referrer or url_for("officer.resources"))

    rq = Resource.query
    cq = Complaint.query.filter(Complaint.status.in_(["Verified", "Assigned", "In Progress"]))
    aq = ResourceAllocation.query
    if actor.role == "officer":
        rq = rq.filter_by(department_id=actor.department_id)
        cq = cq.filter_by(department_id=actor.department_id)
        aq = aq.join(Resource).filter(Resource.department_id == actor.department_id)

    return render_template(
        "officer/resources.html",
        resources=rq.order_by(Resource.name.asc()).all(),
        active_complaints=cq.order_by(Complaint.priority_score.desc()).all(),
        allocations=aq.order_by(ResourceAllocation.allocated_at.desc()).limit(25).all(),
        departments=Department.query.order_by(Department.name.asc()).all(),
    )
