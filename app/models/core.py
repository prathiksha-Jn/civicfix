"""
Core organizational & identity models (5 entities):
- Ward
- Department
- Category
- User
- Worker
"""

from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow() -> datetime:
    """Return naive UTC timestamp consistent across SQLite queries."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Ward(db.Model):
    __tablename__ = "wards"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    zone = db.Column(db.String(60), nullable=False, default="Central")
    population_est = db.Column(db.Integer, nullable=False, default=30000)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaints = db.relationship("Complaint", back_populates="ward", lazy="dynamic")
    users = db.relationship("User", back_populates="ward", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Ward {self.code} {self.name}>"


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.String(280), nullable=False, default="")
    contact_email = db.Column(db.String(120), nullable=False, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    categories = db.relationship("Category", back_populates="department", lazy="dynamic")
    workers = db.relationship("Worker", back_populates="department", lazy="dynamic")
    users = db.relationship("User", back_populates="department", lazy="dynamic")
    complaints = db.relationship("Complaint", back_populates="department", lazy="dynamic")
    resources = db.relationship("Resource", back_populates="department", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Department {self.code} {self.name}>"


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    description = db.Column(db.String(280), nullable=False, default="")
    severity_score = db.Column(db.Integer, nullable=False, default=3)  # 1 (low) to 5 (critical)
    keywords = db.Column(db.Text, nullable=False, default="")  # comma-separated keywords
    icon = db.Column(db.String(40), nullable=False, default="alert-circle")
    color = db.Column(db.String(20), nullable=False, default="#4F46E5")
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    department = db.relationship("Department", back_populates="categories")
    complaints = db.relationship("Complaint", back_populates="category", lazy="dynamic")

    def keyword_list(self) -> list[str]:
        return [k.strip().lower() for k in self.keywords.split(",") if k.strip()]

    def __repr__(self) -> str:
        return f"<Category {self.slug}>"


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False, default="")
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="citizen", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    must_change_password = db.Column(db.Boolean, nullable=False, default=False)
    ward_id = db.Column(db.Integer, db.ForeignKey("wards.id", ondelete="SET NULL"), nullable=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.CheckConstraint("role IN ('citizen', 'admin', 'officer', 'worker')", name="ck_user_role"),
    )

    ward = db.relationship("Ward", back_populates="users")
    department = db.relationship("Department", back_populates="users")
    worker_profile = db.relationship("Worker", back_populates="user", uselist=False, cascade="all, delete-orphan")
    reported_complaints = db.relationship("Complaint", back_populates="reporter", foreign_keys="Complaint.reporter_id", lazy="dynamic")
    notifications = db.relationship("Notification", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @property
    def role_label(self) -> str:
        return {
            "citizen": "Citizen",
            "admin": "Administrator",
            "officer": "Department Officer",
            "worker": "Field Worker",
        }.get(self.role, self.role.title())

    @property
    def initials(self) -> str:
        parts = [p[0].upper() for p in self.full_name.split() if p]
        return "".join(parts[:2]) or "CF"

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"


class Worker(db.Model):
    __tablename__ = "workers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    skills = db.Column(db.String(280), nullable=False, default="general maintenance")
    is_available = db.Column(db.Boolean, nullable=False, default=True, index=True)
    max_capacity = db.Column(db.Integer, nullable=False, default=5)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="worker_profile")
    department = db.relationship("Department", back_populates="workers")
    assigned_complaints = db.relationship("Complaint", back_populates="assigned_worker", lazy="dynamic")
    assignments = db.relationship("Assignment", back_populates="worker", lazy="dynamic")

    def skill_list(self) -> list[str]:
        return [s.strip().lower() for s in self.skills.split(",") if s.strip()]

    @property
    def active_workload(self) -> int:
        from app.models.complaint import Complaint

        return Complaint.query.filter(
            Complaint.assigned_worker_id == self.id,
            Complaint.status.in_(["Assigned", "In Progress"]),
        ).count()

    @property
    def completed_count(self) -> int:
        from app.models.complaint import Complaint

        return Complaint.query.filter(
            Complaint.assigned_worker_id == self.id,
            Complaint.status.in_(["Resolved", "Closed"]),
        ).count()

    def __repr__(self) -> str:
        return f"<Worker {self.id} user={self.user_id}>"
