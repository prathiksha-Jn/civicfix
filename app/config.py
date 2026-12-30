"""
CivicFix — Centralized Application Configuration & Configurable Business Rules.

Faculty Live Modification Note:
Most assessment modifications (title, deadlines, priority weights, duplicate
threshold, polling interval, dashboard labels, category keywords) live here.
See MODIFICATION_GUIDE.md for step-by-step instructions.
"""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    # ------------------------------------------------------------------
    # Brand & Identity (Easy to modify live)
    # ------------------------------------------------------------------
    APP_TITLE = os.getenv("APP_TITLE", "CivicFix")
    APP_SUBTITLE = os.getenv("APP_SUBTITLE", "Smart Civic Issue Management System")
    APP_TAGLINE = os.getenv("APP_TAGLINE", "Report. Resolve. Transform Your City.")
    APP_DISCLAIMER = (
        "Academic prototype using fictional Coimbatore-inspired demo data. "
        "Not affiliated with or endorsed by any government body."
    )

    # ------------------------------------------------------------------
    # Security & Session
    # ------------------------------------------------------------------
    SECRET_KEY = os.getenv("SECRET_KEY", "civicfix-dev-only-change-in-production-key")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)

    # Demo mode controls one-click demo account buttons on the login page
    DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() in {"1", "true", "yes"}

    # ------------------------------------------------------------------
    # Persistence (SQLite & Uploads inside persistent volume directory)
    # ------------------------------------------------------------------
    INSTANCE_PATH = os.getenv("CIVICFIX_INSTANCE_PATH", str(BASE_DIR / "instance"))
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(Path(INSTANCE_PATH) / 'civicfix.db').as_posix()}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"check_same_thread": False}}

    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(Path(INSTANCE_PATH) / "uploads"))
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # ------------------------------------------------------------------
    # Server & Near-Real-Time Polling
    # ------------------------------------------------------------------
    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", "5000"))
    POLLING_INTERVAL_MS = int(os.getenv("POLLING_INTERVAL_MS", "5000"))

    # ------------------------------------------------------------------
    # Module 2 — Smart Complaint Processing Rules (Configurable)
    # ------------------------------------------------------------------
    DUPLICATE_SIMILARITY_THRESHOLD = float(os.getenv("DUPLICATE_SIMILARITY_THRESHOLD", "0.52"))

    # Priority calculation formula weights:
    # score = (severity_1_to_5 * severity_weight)
    #       + min(upvotes * upvote_weight, upvote_cap)
    #       + min(age_hours * age_per_hour_weight, age_cap)
    PRIORITY_WEIGHTS = {
        "severity_weight": 12.0,
        "upvote_weight": 4.0,
        "upvote_cap": 32.0,
        "age_per_hour_weight": 0.45,
        "age_cap": 28.0,
    }

    # Minimum score required for each priority tier
    PRIORITY_THRESHOLDS = {
        "Critical": 78.0,
        "High": 56.0,
        "Medium": 34.0,
        "Low": 0.0,
    }

    # Overdue resolution deadlines (in hours) by priority
    RESOLUTION_DEADLINES_HOURS = {
        "Critical": 24,
        "High": 48,
        "Medium": 96,
        "Low": 168,
    }

    # Worker recommendation scoring weights
    WORKER_ASSIGNMENT_RULES = {
        "department_match_bonus": 45.0,
        "skill_match_bonus": 25.0,
        "availability_bonus": 20.0,
        "workload_penalty_per_task": 8.0,
        "max_capacity_default": 5,
    }

    # ------------------------------------------------------------------
    # Module 3 — Lifecycle Status Transitions
    # ------------------------------------------------------------------
    STATUS_FLOW = [
        "Submitted",
        "Verified",
        "Assigned",
        "In Progress",
        "Resolved",
        "Closed",
    ]

    ALLOWED_TRANSITIONS = {
        "Submitted": {"Verified"},
        "Verified": {"Assigned"},
        "Assigned": {"In Progress", "Verified"},
        "In Progress": {"Resolved"},
        "Resolved": {"Closed", "Verified"},  # Verified = citizen reopened
        "Closed": set(),
    }

    # ------------------------------------------------------------------
    # Dashboard Card Labels (Easy live renaming)
    # ------------------------------------------------------------------
    DASHBOARD_LABELS = {
        "total": "Total Complaints",
        "pending": "Pending Review",
        "in_progress": "In Progress",
        "resolved": "Resolved",
        "closed": "Closed",
        "overdue": "Overdue / SLA Breach",
        "resolution_rate": "Resolution Rate",
        "avg_resolution_hours": "Avg. Resolution Time",
    }

    # ------------------------------------------------------------------
    # Automatic Keyword-Based Categorization Dictionary
    # Maps category slug -> keyword list (also stored on Category table)
    # ------------------------------------------------------------------
    CATEGORY_KEYWORDS = {
        "road-damage": [
            "pothole", "road", "asphalt", "crack", "speed breaker", "bump",
            "pavement", "footpath", "tar", "pit", "crater", "highway", "lane",
        ],
        "garbage-accumulation": [
            "garbage", "trash", "waste", "dump", "litter", "rubbish", "bin",
            "dustbin", "overflow", "smell", "compost", "plastic", "debris",
        ],
        "water-leakage": [
            "water", "leak", "pipe", "burst", "pipeline", "tap", "supply",
            "seepage", "flooding", "valve", "drinking", "tank", "main line",
        ],
        "drainage-blockage": [
            "drain", "drainage", "sewer", "sewage", "clog", "blocked", "gutter",
            "manhole", "stormwater", "stagnant", "overflowing drain", "choked",
        ],
        "streetlight-failure": [
            "streetlight", "street light", "light", "lamp", "pole", "bulb",
            "dark", "flicker", "flickering", "outage", "led", "wire", "power",
        ],
    }


class TestConfig(Config):
    """Isolated in-memory/temp configuration for automated pytest runs."""

    TESTING = True
    DEMO_MODE = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "civicfix-test-secret-key"
