"""
Module 3 — Admin Management routes:
- System-wide analytics dashboard
- Verify submitted complaints
- Override category/department and priority
- Manage users, wards, departments, and escalated complaints
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models.complaint import Complaint
from app.models.core import Category, Department, User, Ward, Worker
from app.models.operations import Escalation
from app.services.analytics_service import get_system_analytics
from app.services.auth_service import get_current_user, role_required
from app.services.smart_engine import compute_due_at, refresh_complaint_priority
from app.services.workflow_service import (
    detect_and_escalate_overdue,
    record_history,
    transition_status,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    detect_and_escalate_overdue()
    status_filter = request.args.get("status", "").strip()
    priority_filter = request.args.get("priority", "").strip()
    ward_filter = request.args.get("ward", type=int)
    q = request.args.get("q", "").strip()

    query = Complaint.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if priority_filter:
        query = query.filter_by(priority=priority_filter)
    if ward_filter:
        query = query.filter_by(ward_id=ward_filter)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (Complaint.reference_code.ilike(like)) | (Complaint.title.ilike(like))
        )

    complaints = query.order_by(Complaint.priority_score.desc(), Complaint.created_at.desc()).all()
    analytics = get_system_analytics()
    escalations = Escalation.query.filter_by(is_active=True).order_by(Escalation.escalated_at.desc()).all()

    return render_template(
        "admin/dashboard.html",
        complaints=complaints,
        analytics=analytics,
        escalations=escalations,
        categories=Category.query.order_by(Category.name.asc()).all(),
        wards=Ward.query.order_by(Ward.code.asc()).all(),
        departments=Department.query.order_by(Department.name.asc()).all(),
        filters={
            "status": status_filter,
            "priority": priority_filter,
            "ward": ward_filter,
            "q": q,
        },
    )


@admin_bp.route("/complaints/<int:complaint_id>/verify", methods=["POST"])
@role_required("admin")
def verify_complaint(complaint_id: int):
    actor = get_current_user()
    complaint = db.get_or_404(Complaint, complaint_id)
    category_id = request.form.get("category_id", type=int)
    note = request.form.get("note", "").strip()

    if category_id and category_id != complaint.category_id:
        new_cat = db.session.get(Category, category_id)
        if new_cat:
            old_name = complaint.category.name if complaint.category else ""
            complaint.category_id = new_cat.id
            complaint.department_id = new_cat.department_id
            complaint.auto_categorized = False
            refresh_complaint_priority(complaint, update_due_at=True)
            note = f"Category updated from {old_name} to {new_cat.name}. {note}".strip()

    ok, msg = transition_status(complaint, "Verified", actor, note=note or "Verified by administrator.")
    if ok:
        db.session.commit()
        flash(f"{complaint.reference_code} verified and routed to {complaint.department.name}.", "success")
    else:
        db.session.rollback()
        flash(msg, "danger")
    return redirect(request.referrer or url_for("admin.dashboard"))


@admin_bp.route("/complaints/<int:complaint_id>/update-meta", methods=["POST"])
@role_required("admin")
def update_complaint_meta(complaint_id: int):
    actor = get_current_user()
    complaint = db.get_or_404(Complaint, complaint_id)
    category_id = request.form.get("category_id", type=int)
    priority = request.form.get("priority", "").strip()

    changes = []
    if category_id and category_id != complaint.category_id:
        new_cat = db.session.get(Category, category_id)
        if new_cat:
            complaint.category_id = new_cat.id
            complaint.department_id = new_cat.department_id
            complaint.auto_categorized = False
            changes.append(f"Category → {new_cat.name} ({new_cat.department.name})")
            refresh_complaint_priority(complaint, update_due_at=True)

    if priority in {"Low", "Medium", "High", "Critical"} and priority != complaint.priority:
        complaint.priority = priority
        complaint.priority_explanation += f" | Manually reviewed to {priority} by {actor.full_name}."
        complaint.due_at = compute_due_at(priority, complaint.created_at)
        changes.append(f"Priority → {priority}")

    if changes:
        record_history(complaint, complaint.status, complaint.status, actor, "Admin review: " + "; ".join(changes))
        db.session.commit()
        flash("Complaint classification updated.", "success")
    else:
        flash("No changes were made.", "info")
    return redirect(request.referrer or url_for("public.track_complaint", reference_code=complaint.reference_code))


@admin_bp.route("/users", methods=["GET", "POST"])
@role_required("admin")
def users():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "toggle":
            uid = request.form.get("user_id", type=int)
            target = db.get_or_404(User, uid)
            if target.id == get_current_user().id:
                flash("You cannot deactivate your own admin account.", "warning")
            else:
                target.is_active = not target.is_active
                db.session.commit()
                flash(f"{target.full_name} is now {'active' if target.is_active else 'inactive'}.", "success")

        elif action == "create":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            role = request.form.get("role", "officer").strip().lower()
            temp_password = request.form.get("password", "")
            dept_id = request.form.get("department_id", type=int)
            skills = request.form.get("skills", "").strip()

            errors = []
            if role not in {"officer", "worker"}:
                errors.append("Administrators can create Department Officer or Field Worker accounts here.")
            if len(full_name) < 2:
                errors.append("Full name is required (at least 2 characters).")
            if "@" not in email or "." not in email:
                errors.append("Please enter a valid email address.")
            if not dept_id or not db.session.get(Department, dept_id):
                errors.append("Please select a valid department for staff accounts.")
            if len(temp_password) < 6:
                errors.append("Temporary password must be at least 6 characters.")
            if User.query.filter_by(email=email).first():
                errors.append("An account with that email address already exists.")
            if role == "worker" and not skills:
                errors.append("Please specify at least one skill for the Field Worker.")

            if errors:
                for e in errors:
                    flash(e, "danger")
            else:
                try:
                    u = User(
                        full_name=full_name,
                        email=email,
                        phone=phone,
                        role=role,
                        department_id=dept_id,
                        is_active=True,
                        must_change_password=True,
                    )
                    u.set_password(temp_password)
                    db.session.add(u)
                    db.session.flush()
                    if role == "worker":
                        db.session.add(
                            Worker(
                                user_id=u.id,
                                department_id=dept_id,
                                skills=skills,
                                is_available=True,
                                max_capacity=5,
                            )
                        )
                    db.session.commit()
                    flash(
                        f"Created {u.role_label} account for {full_name}. They must change their temporary password on first login.",
                        "success",
                    )
                except Exception:
                    db.session.rollback()
                    flash("Could not create account. Please check all fields and try again.", "danger")

        elif action == "edit":
            uid = request.form.get("user_id", type=int)
            target = db.get_or_404(User, uid)
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            dept_id = request.form.get("department_id", type=int)
            skills = request.form.get("skills", "").strip()
            reset_password = request.form.get("reset_password", "")

            errors = []
            if len(full_name) < 2:
                errors.append("Full name must be at least 2 characters.")
            if "@" not in email or "." not in email:
                errors.append("Please enter a valid email address.")
            dup = User.query.filter(User.email == email, User.id != target.id).first()
            if dup:
                errors.append("Another account already uses that email address.")
            if target.role in {"officer", "worker"} and (not dept_id or not db.session.get(Department, dept_id)):
                errors.append("Staff accounts must belong to a valid department.")
            if reset_password and len(reset_password) < 6:
                errors.append("New temporary password must be at least 6 characters.")

            if errors:
                for e in errors:
                    flash(e, "danger")
            else:
                target.full_name = full_name
                target.email = email
                target.phone = phone
                if target.role in {"officer", "worker"}:
                    target.department_id = dept_id
                if target.role == "worker":
                    if target.worker_profile:
                        target.worker_profile.department_id = dept_id
                        if skills:
                            target.worker_profile.skills = skills
                    else:
                        db.session.add(
                            Worker(
                                user_id=target.id,
                                department_id=dept_id,
                                skills=skills or "general maintenance",
                                is_available=True,
                                max_capacity=5,
                            )
                        )
                if reset_password:
                    target.set_password(reset_password)
                    target.must_change_password = True
                db.session.commit()
                flash(
                    f"Updated account for {target.full_name}."
                    + (" Temporary password reset; password change required on next login." if reset_password else ""),
                    "success",
                )

        return redirect(url_for("admin.users"))

    q = request.args.get("q", "").strip()
    role_filter = request.args.get("role", "").strip().lower()
    status_filter = request.args.get("status", "").strip().lower()

    query = User.query
    if q:
        like = f"%{q}%"
        query = query.filter(
            (User.full_name.ilike(like))
            | (User.email.ilike(like))
            | (User.phone.ilike(like))
        )
    if role_filter in {"citizen", "admin", "officer", "worker"}:
        query = query.filter_by(role=role_filter)
    if status_filter == "active":
        query = query.filter_by(is_active=True)
    elif status_filter == "inactive":
        query = query.filter_by(is_active=False)

    all_users = User.query.all()
    summary = {
        "total": len(all_users),
        "officers": sum(1 for u in all_users if u.role == "officer"),
        "workers": sum(1 for u in all_users if u.role == "worker"),
        "citizens": sum(1 for u in all_users if u.role == "citizen"),
        "active": sum(1 for u in all_users if u.is_active),
    }

    return render_template(
        "admin/users.html",
        users=query.order_by(User.role.asc(), User.created_at.desc()).all(),
        departments=Department.query.order_by(Department.name.asc()).all(),
        summary=summary,
        filters={"q": q, "role": role_filter, "status": status_filter},
    )


@admin_bp.route("/wards", methods=["GET", "POST"])
@role_required("admin")
def wards():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        zone = request.form.get("zone", "Central").strip()
        pop = request.form.get("population_est", type=int) or 30000
        if not code or not name:
            flash("Ward code and name are required.", "danger")
        elif Ward.query.filter((Ward.code == code) | (Ward.name == name)).first():
            flash("A ward with that code or name already exists.", "warning")
        else:
            db.session.add(Ward(code=code, name=name, zone=zone, population_est=pop))
            db.session.commit()
            flash(f"Added ward {code} — {name}.", "success")
        return redirect(url_for("admin.wards"))

    ward_rows = Ward.query.order_by(Ward.code.asc()).all()
    counts = {w.id: w.complaints.count() for w in ward_rows}
    return render_template("admin/wards.html", wards=ward_rows, counts=counts)


@admin_bp.route("/departments", methods=["GET", "POST"])
@role_required("admin")
def departments():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip().upper()
        description = request.form.get("description", "").strip()
        email = request.form.get("contact_email", "").strip()
        if not name or not code:
            flash("Department name and code are required.", "danger")
        elif Department.query.filter((Department.name == name) | (Department.code == code)).first():
            flash("Department name or code already exists.", "warning")
        else:
            db.session.add(Department(name=name, code=code, description=description, contact_email=email))
            db.session.commit()
            flash(f"Created department {name}.", "success")
        return redirect(url_for("admin.departments"))

    depts = Department.query.order_by(Department.name.asc()).all()
    return render_template("admin/departments.html", departments=depts)


@admin_bp.route("/escalations")
@role_required("admin")
def escalations():
    detect_and_escalate_overdue()
    all_escalations = Escalation.query.order_by(Escalation.is_active.desc(), Escalation.escalated_at.desc()).all()
    return render_template("admin/escalations.html", escalations=all_escalations)
