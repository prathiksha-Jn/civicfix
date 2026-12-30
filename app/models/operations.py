"""
Operational, escalation, notification & resource management models (4 entities):
- Notification
- Escalation
- Resource
- ResourceAllocation
"""

from sqlalchemy import Index, text

from app.extensions import db
from app.models.core import utcnow


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.String(400), nullable=False)
    level = db.Column(db.String(20), nullable=False, default="info")  # info | success | warning | danger
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="notifications")
    complaint = db.relationship("Complaint", back_populates="notifications")


class Escalation(db.Model):
    __tablename__ = "escalations"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = db.Column(db.String(320), nullable=False)
    escalation_level = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    escalated_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    resolved_at = db.Column(db.DateTime, nullable=True)

    # Prevent duplicate active escalations for the same complaint at DB level (SQLite partial index)
    __table_args__ = (
        Index(
            "uq_active_escalation_per_complaint",
            "complaint_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    complaint = db.relationship("Complaint", back_populates="escalations")


class Resource(db.Model):
    __tablename__ = "resources"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    resource_type = db.Column(db.String(20), nullable=False, default="tool")  # tool | material
    unit = db.Column(db.String(30), nullable=False, default="units")
    total_quantity = db.Column(db.Integer, nullable=False, default=0)
    available_quantity = db.Column(db.Integer, nullable=False, default=0)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.CheckConstraint("resource_type IN ('tool', 'material')", name="ck_resource_type"),
        db.CheckConstraint("total_quantity >= 0", name="ck_resource_total_nonneg"),
        db.CheckConstraint("available_quantity >= 0", name="ck_resource_avail_nonneg"),
        db.CheckConstraint("available_quantity <= total_quantity", name="ck_resource_avail_lte_total"),
    )

    department = db.relationship("Department", back_populates="resources")
    allocations = db.relationship("ResourceAllocation", back_populates="resource", cascade="all, delete-orphan")

    @property
    def allocated_quantity(self) -> int:
        return self.total_quantity - self.available_quantity


class ResourceAllocation(db.Model):
    __tablename__ = "resource_allocations"

    id = db.Column(db.Integer, primary_key=True)
    resource_id = db.Column(db.Integer, db.ForeignKey("resources.id", ondelete="RESTRICT"), nullable=False, index=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    allocated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    quantity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="allocated")  # allocated | returned | consumed
    allocated_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    returned_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.CheckConstraint("quantity > 0", name="ck_alloc_qty_pos"),
        db.CheckConstraint("status IN ('allocated', 'returned', 'consumed')", name="ck_alloc_status"),
    )

    resource = db.relationship("Resource", back_populates="allocations")
    complaint = db.relationship("Complaint", back_populates="allocations")
    allocated_by = db.relationship("User")
