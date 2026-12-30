"""
Module 3 — Complaint Workflow, Escalation, Notifications, Assignment & Resource Engine.

Enforces valid backend status transitions, transactional updates, proof requirement,
tool return upon resolution/closure, reopening history preservation, and duplicate-free
overdue escalations.
"""

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.complaint import Assignment, Complaint, StatusHistory
from app.models.core import User, Worker, utcnow
from app.models.operations import Escalation, Notification, Resource, ResourceAllocation
from app.services.smart_engine import recommend_workers


def record_history(complaint: Complaint, from_status: str | None, to_status: str, actor: User | None, note: str = "") -> StatusHistory:
    entry = StatusHistory(
        complaint_id=complaint.id,
        from_status=from_status,
        to_status=to_status,
        changed_by_id=actor.id if actor else None,
        note=note,
    )
    db.session.add(entry)
    return entry


def notify_user(user_id: int, title: str, message: str, level: str = "info", complaint_id: int | None = None) -> None:
    if not user_id:
        return
    db.session.add(
        Notification(
            user_id=user_id,
            complaint_id=complaint_id,
            title=title[:160],
            message=message[:400],
            level=level,
            is_read=False,
        )
    )


def notify_role(role: str, title: str, message: str, level: str = "info", complaint_id: int | None = None, department_id: int | None = None) -> None:
    query = User.query.filter_by(role=role, is_active=True)
    if department_id is not None:
        query = query.filter_by(department_id=department_id)
    for user in query.all():
        notify_user(user.id, title, message, level=level, complaint_id=complaint_id)


def transition_status(
    complaint: Complaint,
    new_status: str,
    actor: User,
    note: str = "",
    require_proof: bool = False,
) -> tuple[bool, str]:
    allowed_map = current_app.config["ALLOWED_TRANSITIONS"]
    old_status = complaint.status

    if new_status not in allowed_map.get(old_status, set()):
        return False, f"Invalid status transition: cannot move from '{old_status}' to '{new_status}'."

    if new_status == "Resolved" and require_proof and not complaint.has_after_proof:
        return False, "An after-resolution proof photograph is required before marking this complaint as Resolved."

    complaint.status = new_status
    now = utcnow()

    if new_status == "Resolved":
        complaint.resolved_at = now
        # Deactivate any active overdue escalation once resolved
        for esc in complaint.escalations:
            if esc.is_active:
                esc.is_active = False
                esc.resolved_at = now
        # Auto-return reusable tools still allocated to this complaint
        _return_reusable_tools_for_complaint(complaint, actor)

    elif new_status == "Closed":
        complaint.closed_at = now
        _return_reusable_tools_for_complaint(complaint, actor)

    record_history(complaint, old_status, new_status, actor, note)

    # Emit relevant notifications
    if new_status == "Verified":
        notify_user(
            complaint.reporter_id,
            f"Complaint Verified: {complaint.reference_code}",
            f"Your complaint was verified and routed to {complaint.department.name}.",
            level="info",
            complaint_id=complaint.id,
        )
        notify_role(
            "officer",
            f"Verified Issue Ready: {complaint.reference_code}",
            f"'{complaint.title}' ({complaint.priority}) is ready for field worker assignment.",
            level="warning" if complaint.priority in {"High", "Critical"} else "info",
            complaint_id=complaint.id,
            department_id=complaint.department_id,
        )
    elif new_status == "In Progress":
        notify_user(
            complaint.reporter_id,
            f"Work Started: {complaint.reference_code}",
            f"A field worker has started working on '{complaint.title}'.",
            level="info",
            complaint_id=complaint.id,
        )
    elif new_status == "Resolved":
        notify_user(
            complaint.reporter_id,
            f"Issue Resolved: {complaint.reference_code}",
            "Resolution proof has been uploaded. Please verify and close or reopen if unsatisfactory.",
            level="success",
            complaint_id=complaint.id,
        )
        notify_role(
            "officer",
            f"Resolved by Worker: {complaint.reference_code}",
            f"'{complaint.title}' has been marked resolved and awaits citizen verification.",
            level="success",
            complaint_id=complaint.id,
            department_id=complaint.department_id,
        )
    elif new_status == "Closed":
        notify_role(
            "admin",
            f"Complaint Closed: {complaint.reference_code}",
            f"Citizen verified resolution and closed '{complaint.title}'.",
            level="success",
            complaint_id=complaint.id,
        )
        if complaint.assigned_worker and complaint.assigned_worker.user_id:
            notify_user(
                complaint.assigned_worker.user_id,
                f"Citizen Confirmed: {complaint.reference_code}",
                f"The citizen verified your work and closed '{complaint.title}'. Great job!",
                level="success",
                complaint_id=complaint.id,
            )

    return True, f"Status updated to {new_status}."


def assign_worker_to_complaint(complaint: Complaint, worker: Worker, actor: User, notes: str = "") -> tuple[bool, str]:
    if complaint.status not in {"Verified", "Assigned"}:
        return False, f"Cannot assign worker when complaint status is '{complaint.status}'. Verify it first."
    if not worker.is_available:
        return False, f"{worker.user.full_name} is currently marked unavailable."
    if worker.department_id != complaint.department_id:
        return False, "Selected worker belongs to a different department."

    recs = recommend_workers(complaint)
    top_rec_id = recs[0]["worker_id"] if recs else None
    rec_score = next((r["score"] for r in recs if r["worker_id"] == worker.id), None)
    is_override = top_rec_id is not None and worker.id != top_rec_id

    # Mark previous active assignments inactive
    Assignment.query.filter_by(complaint_id=complaint.id, is_active=True).update({"is_active": False})

    db.session.add(
        Assignment(
            complaint_id=complaint.id,
            worker_id=worker.id,
            assigned_by_id=actor.id,
            recommendation_score=rec_score,
            is_override=is_override,
            notes=notes or ("Assigned top recommended worker." if not is_override else "Manual officer override."),
            is_active=True,
        )
    )

    old_status = complaint.status
    complaint.assigned_worker_id = worker.id
    complaint.status = "Assigned"

    hist_note = f"Assigned to {worker.user.full_name}."
    if is_override:
        hist_note += " (Officer override)"
    if notes:
        hist_note += f" {notes}"
    record_history(complaint, old_status, "Assigned", actor, hist_note)

    notify_user(
        worker.user_id,
        f"New Task Assigned: {complaint.reference_code}",
        f"'{complaint.title}' in {complaint.ward.name} ({complaint.priority} priority).",
        level="warning" if complaint.priority in {"High", "Critical"} else "info",
        complaint_id=complaint.id,
    )
    notify_user(
        complaint.reporter_id,
        f"Worker Assigned: {complaint.reference_code}",
        f"{worker.user.full_name} ({complaint.department.name}) has been assigned to your complaint.",
        level="info",
        complaint_id=complaint.id,
    )
    return True, f"Assigned {worker.user.full_name} to {complaint.reference_code}."


def reopen_complaint(complaint: Complaint, citizen: User, reason: str) -> tuple[bool, str]:
    if complaint.reporter_id != citizen.id:
        return False, "Only the citizen who reported this complaint can reopen it."
    if complaint.status != "Resolved":
        return False, "Only complaints in 'Resolved' status can be reopened."
    if len(reason.strip()) < 8:
        return False, "Please provide a clear reopening reason (at least 8 characters)."

    old_status = complaint.status
    complaint.status = "Verified"
    complaint.reopen_count = (complaint.reopen_count or 0) + 1
    complaint.resolved_at = None

    # Deactivate previous assignment while keeping full history intact
    Assignment.query.filter_by(complaint_id=complaint.id, is_active=True).update({"is_active": False})
    complaint.assigned_worker_id = None

    record_history(
        complaint,
        old_status,
        "Verified",
        citizen,
        f"Reopened by citizen (Attempt #{complaint.reopen_count}): {reason.strip()}",
    )

    notify_role(
        "officer",
        f"Complaint Reopened: {complaint.reference_code}",
        f"Citizen rejected resolution for '{complaint.title}': {reason.strip()}",
        level="danger",
        complaint_id=complaint.id,
        department_id=complaint.department_id,
    )
    notify_role(
        "admin",
        f"Reopened Issue: {complaint.reference_code}",
        f"'{complaint.title}' was reopened by the reporting citizen for reassignment.",
        level="warning",
        complaint_id=complaint.id,
    )
    return True, "Complaint reopened and returned to the department for reassignment."


def allocate_resource_to_complaint(complaint: Complaint, resource: Resource, quantity: int, actor: User) -> tuple[bool, str]:
    if quantity <= 0:
        return False, "Allocation quantity must be greater than zero."
    if actor.role == "officer" and resource.department_id != actor.department_id:
        return False, "You can only allocate resources owned by your department."
    if resource.available_quantity < quantity:
        return False, f"Insufficient stock. Only {resource.available_quantity} {resource.unit} of {resource.name} available."

    resource.available_quantity -= quantity
    db.session.add(
        ResourceAllocation(
            resource_id=resource.id,
            complaint_id=complaint.id,
            allocated_by_id=actor.id,
            quantity=quantity,
            status="allocated",
        )
    )
    record_history(
        complaint,
        complaint.status,
        complaint.status,
        actor,
        f"Allocated {quantity} {resource.unit} of {resource.name} ({resource.resource_type}).",
    )
    return True, f"Allocated {quantity} {resource.unit} of {resource.name} to {complaint.reference_code}."


def return_resource_allocation(allocation: ResourceAllocation, actor: User) -> tuple[bool, str]:
    if allocation.status != "allocated":
        return False, "This resource allocation has already been finalized."
    resource = allocation.resource
    now = utcnow()
    if resource.resource_type == "tool":
        resource.available_quantity = min(resource.total_quantity, resource.available_quantity + allocation.quantity)
        allocation.status = "returned"
        allocation.returned_at = now
        return True, f"Returned {allocation.quantity} {resource.unit} of {resource.name} to stock."
    else:
        allocation.status = "consumed"
        allocation.returned_at = now
        return True, f"Marked {allocation.quantity} {resource.unit} of {resource.name} as consumed."


def _return_reusable_tools_for_complaint(complaint: Complaint, actor: User) -> None:
    """Automatically return reusable tools when a complaint is resolved or closed."""
    now = utcnow()
    for alloc in complaint.allocations:
        if alloc.status == "allocated" and alloc.resource:
            if alloc.resource.resource_type == "tool":
                alloc.resource.available_quantity = min(
                    alloc.resource.total_quantity,
                    alloc.resource.available_quantity + alloc.quantity,
                )
                alloc.status = "returned"
                alloc.returned_at = now
            else:
                alloc.status = "consumed"
                alloc.returned_at = now


def detect_and_escalate_overdue() -> int:
    """
    Scan unresolved complaints past due_at and create escalation records + notifications
    without creating duplicate active escalations.
    """
    now = utcnow()
    overdue_items = (
        Complaint.query.filter(
            Complaint.status.in_(["Submitted", "Verified", "Assigned", "In Progress"]),
            Complaint.due_at.isnot(None),
            Complaint.due_at < now,
        )
        .all()
    )

    created = 0
    for c in overdue_items:
        existing_active = Escalation.query.filter_by(complaint_id=c.id, is_active=True).first()
        if existing_active:
            continue
        hours_late = max(1, int((now - c.due_at).total_seconds() / 3600))
        reason = f"SLA breach: unresolved {hours_late}h past {c.priority} priority deadline."
        esc = Escalation(
            complaint_id=c.id,
            reason=reason,
            escalation_level=2 if hours_late >= 48 else 1,
            is_active=True,
        )
        try:
            with db.session.begin_nested():
                db.session.add(esc)
                notify_role(
                    "admin",
                    f"Overdue Escalation: {c.reference_code}",
                    reason,
                    level="danger",
                    complaint_id=c.id,
                )
                notify_role(
                    "officer",
                    f"Overdue SLA Alert: {c.reference_code}",
                    f"'{c.title}' is {hours_late}h overdue in {c.department.name}.",
                    level="danger",
                    complaint_id=c.id,
                    department_id=c.department_id,
                )
            created += 1
        except IntegrityError:
            # Guard against concurrent duplicate escalation insertion
            continue

    if created > 0:
        db.session.commit()
    return created
