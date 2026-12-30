"""
Module 4 — Database-Driven Analytics Service.
All dashboard counters, rates, and chart series are calculated strictly from SQLite.
"""

from sqlalchemy import func

from app.extensions import db
from app.models.complaint import Complaint, Feedback
from app.models.core import Department, Ward, Worker


def get_landing_stats() -> dict:
    total = Complaint.query.count()
    resolved = Complaint.query.filter(Complaint.status.in_(["Resolved", "Closed"])).count()
    in_progress = Complaint.query.filter(Complaint.status.in_(["Assigned", "In Progress"])).count()
    active_wards = Ward.query.count()
    avg_rating = db.session.query(func.avg(Feedback.rating)).scalar()
    resolution_rate = round((resolved / total) * 100, 1) if total > 0 else 0.0

    return {
        "total_complaints": total,
        "resolved_complaints": resolved,
        "in_progress": in_progress,
        "active_wards": active_wards,
        "resolution_rate": resolution_rate,
        "avg_rating": round(float(avg_rating), 1) if avg_rating is not None else 0.0,
    }


def get_system_analytics(department_id: int | None = None) -> dict:
    """
    Compute full system-wide or department-scoped metrics and chart payloads.
    """
    q = Complaint.query
    if department_id is not None:
        q = q.filter_by(department_id=department_id)
    complaints = q.all()

    total = len(complaints)
    pending = sum(1 for c in complaints if c.status in {"Submitted", "Verified"})
    in_progress = sum(1 for c in complaints if c.status in {"Assigned", "In Progress"})
    resolved = sum(1 for c in complaints if c.status == "Resolved")
    closed = sum(1 for c in complaints if c.status == "Closed")
    overdue = sum(1 for c in complaints if c.is_overdue)

    resolution_rate = round(((resolved + closed) / total) * 100, 1) if total > 0 else 0.0

    resolution_hours = [
        max(0.5, (c.resolved_at - c.created_at).total_seconds() / 3600.0)
        for c in complaints
        if c.resolved_at is not None and c.resolved_at >= c.created_at
    ]
    avg_resolution_hours = round(sum(resolution_hours) / len(resolution_hours), 1) if resolution_hours else 0.0

    # Category distribution
    cat_counts: dict[str, int] = {}
    for c in complaints:
        key = c.category.name if c.category else "Other"
        cat_counts[key] = cat_counts.get(key, 0) + 1

    # Ward-wise complaints
    ward_counts: dict[str, int] = {}
    for w in Ward.query.order_by(Ward.code.asc()).all():
        ward_counts[w.name] = 0
    for c in complaints:
        if c.ward:
            ward_counts[c.ward.name] = ward_counts.get(c.ward.name, 0) + 1

    # Priority distribution
    prio_counts = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for c in complaints:
        prio_counts[c.priority] = prio_counts.get(c.priority, 0) + 1

    # Status distribution
    status_counts = {
        "Submitted": 0,
        "Verified": 0,
        "Assigned": 0,
        "In Progress": 0,
        "Resolved": 0,
        "Closed": 0,
    }
    for c in complaints:
        status_counts[c.status] = status_counts.get(c.status, 0) + 1

    # Worker workload
    wq = Worker.query
    if department_id is not None:
        wq = wq.filter_by(department_id=department_id)
    workers = wq.all()
    worker_labels = [w.user.full_name.split()[0] if w.user else f"W{w.id}" for w in workers]
    worker_active = [w.active_workload for w in workers]
    worker_completed = [w.completed_count for w in workers]

    # Department performance breakdown
    dept_perf = []
    if department_id is None:
        for d in Department.query.order_by(Department.name.asc()).all():
            dc = [c for c in complaints if c.department_id == d.id]
            d_done = sum(1 for c in dc if c.status in {"Resolved", "Closed"})
            dept_perf.append(
                {
                    "name": d.name,
                    "total": len(dc),
                    "resolved": d_done,
                    "overdue": sum(1 for c in dc if c.is_overdue),
                    "rate": round((d_done / len(dc)) * 100, 1) if dc else 0.0,
                }
            )

    # Average citizen rating
    fb_q = Feedback.query.join(Complaint)
    if department_id is not None:
        fb_q = fb_q.filter(Complaint.department_id == department_id)
    fb_rows = fb_q.all()
    avg_rating = round(sum(f.rating for f in fb_rows) / len(fb_rows), 1) if fb_rows else 0.0

    return {
        "kpis": {
            "total": total,
            "pending": pending,
            "in_progress": in_progress,
            "resolved": resolved,
            "closed": closed,
            "overdue": overdue,
            "resolution_rate": resolution_rate,
            "avg_resolution_hours": avg_resolution_hours,
            "avg_rating": avg_rating,
            "feedback_count": len(fb_rows),
        },
        "charts": {
            "categories": {"labels": list(cat_counts.keys()), "values": list(cat_counts.values())},
            "wards": {"labels": list(ward_counts.keys()), "values": list(ward_counts.values())},
            "priorities": {"labels": list(prio_counts.keys()), "values": list(prio_counts.values())},
            "statuses": {"labels": list(status_counts.keys()), "values": list(status_counts.values())},
            "workers": {
                "labels": worker_labels,
                "active": worker_active,
                "completed": worker_completed,
            },
        },
        "department_performance": dept_perf,
    }
