"""
Complaint lifecycle & community participation models (6 entities):
- Complaint
- ComplaintImage
- Assignment
- StatusHistory
- Upvote
- Feedback
"""

from app.extensions import db
from app.models.core import utcnow


class Complaint(db.Model):
    __tablename__ = "complaints"

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    address = db.Column(db.String(240), nullable=False)
    landmark = db.Column(db.String(160), nullable=False, default="")

    status = db.Column(db.String(24), nullable=False, default="Submitted", index=True)
    priority = db.Column(db.String(20), nullable=False, default="Medium", index=True)
    priority_score = db.Column(db.Float, nullable=False, default=35.0, index=True)
    priority_explanation = db.Column(db.Text, nullable=False, default="")

    auto_categorized = db.Column(db.Boolean, nullable=False, default=False)
    upvote_count = db.Column(db.Integer, nullable=False, default=0)
    reopen_count = db.Column(db.Integer, nullable=False, default=0)

    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    ward_id = db.Column(db.Integer, db.ForeignKey("wards.id", ondelete="RESTRICT"), nullable=False, index=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    assigned_worker_id = db.Column(db.Integer, db.ForeignKey("workers.id", ondelete="SET NULL"), nullable=True, index=True)

    due_at = db.Column(db.DateTime, nullable=True, index=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    closed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        db.CheckConstraint(
            "status IN ('Submitted', 'Verified', 'Assigned', 'In Progress', 'Resolved', 'Closed')",
            name="ck_complaint_status",
        ),
        db.CheckConstraint(
            "priority IN ('Low', 'Medium', 'High', 'Critical')",
            name="ck_complaint_priority",
        ),
    )

    category = db.relationship("Category", back_populates="complaints")
    department = db.relationship("Department", back_populates="complaints")
    ward = db.relationship("Ward", back_populates="complaints")
    reporter = db.relationship("User", back_populates="reported_complaints", foreign_keys=[reporter_id])
    assigned_worker = db.relationship("Worker", back_populates="assigned_complaints")

    images = db.relationship("ComplaintImage", back_populates="complaint", cascade="all, delete-orphan", order_by="ComplaintImage.uploaded_at.asc()")
    assignments = db.relationship("Assignment", back_populates="complaint", cascade="all, delete-orphan", order_by="Assignment.assigned_at.desc()")
    history = db.relationship("StatusHistory", back_populates="complaint", cascade="all, delete-orphan", order_by="StatusHistory.created_at.asc()")
    upvotes = db.relationship("Upvote", back_populates="complaint", cascade="all, delete-orphan")
    feedback = db.relationship("Feedback", back_populates="complaint", uselist=False, cascade="all, delete-orphan")
    escalations = db.relationship("Escalation", back_populates="complaint", cascade="all, delete-orphan", order_by="Escalation.escalated_at.desc()")
    allocations = db.relationship("ResourceAllocation", back_populates="complaint", cascade="all, delete-orphan", order_by="ResourceAllocation.allocated_at.desc()")
    notifications = db.relationship("Notification", back_populates="complaint", cascade="all, delete-orphan")

    @property
    def is_overdue(self) -> bool:
        if self.status in {"Resolved", "Closed"} or not self.due_at:
            return False
        return utcnow() > self.due_at

    @property
    def age_hours(self) -> float:
        delta = utcnow() - self.created_at
        return max(0.0, delta.total_seconds() / 3600.0)

    @property
    def before_images(self) -> list:
        return [img for img in self.images if img.image_type == "before"]

    @property
    def after_images(self) -> list:
        return [img for img in self.images if img.image_type == "after"]

    @property
    def has_after_proof(self) -> bool:
        return len(self.after_images) > 0

    @property
    def primary_before_image(self):
        imgs = self.before_images
        return imgs[0] if imgs else None

    @property
    def primary_after_image(self):
        imgs = self.after_images
        return imgs[-1] if imgs else None

    @property
    def active_escalation(self):
        for e in self.escalations:
            if e.is_active:
                return e
        return None

    def __repr__(self) -> str:
        return f"<Complaint {self.reference_code} [{self.status}]>"


class ComplaintImage(db.Model):
    __tablename__ = "complaint_images"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    image_type = db.Column(db.String(16), nullable=False, default="before")  # 'before' | 'after'
    filename = db.Column(db.String(200), nullable=False)
    original_name = db.Column(db.String(200), nullable=False, default="")
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.CheckConstraint("image_type IN ('before', 'after')", name="ck_image_type"),
    )

    complaint = db.relationship("Complaint", back_populates="images")
    uploaded_by = db.relationship("User")


class Assignment(db.Model):
    __tablename__ = "assignments"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = db.Column(db.Integer, db.ForeignKey("workers.id", ondelete="RESTRICT"), nullable=False, index=True)
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recommendation_score = db.Column(db.Float, nullable=True)
    is_override = db.Column(db.Boolean, nullable=False, default=False)
    notes = db.Column(db.String(300), nullable=False, default="")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    assigned_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="assignments")
    worker = db.relationship("Worker", back_populates="assignments")
    assigned_by = db.relationship("User")


class StatusHistory(db.Model):
    __tablename__ = "status_history"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status = db.Column(db.String(24), nullable=True)
    to_status = db.Column(db.String(24), nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    complaint = db.relationship("Complaint", back_populates="history")
    changed_by = db.relationship("User")


class Upvote(db.Model):
    __tablename__ = "upvotes"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("complaint_id", "user_id", name="uq_upvote_complaint_user"),
    )

    complaint = db.relationship("Complaint", back_populates="upvotes")
    user = db.relationship("User")


class Feedback(db.Model):
    __tablename__ = "feedback"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(600), nullable=False, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_feedback_rating"),
    )

    complaint = db.relationship("Complaint", back_populates="feedback")
    user = db.relationship("User")
