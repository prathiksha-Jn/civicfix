"""
Module 2 — Smart Complaint Processing Engine (Explainable Rule-Based Algorithms).

Contains:
1. Automatic keyword-based complaint categorization
2. Duplicate complaint detection (difflib text similarity + category/ward/address signals)
3. Transparent priority scoring (severity + community upvotes + age)
4. Smart field worker recommendation (department + skill + availability + lowest workload)

All weights and thresholds are configurable inside app/config.py.
"""

import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from flask import current_app

from app.extensions import db
from app.models.complaint import Complaint
from app.models.core import Category, Worker, utcnow


def _normalize_text(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9\s]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def auto_categorize(title: str, description: str, fallback_category_id: int | None = None) -> dict:
    """
    Classify complaint text into the best matching Category & Department
    using explainable keyword matching rules.
    """
    categories = Category.query.order_by(Category.id.asc()).all()
    if not categories:
        return {"category": None, "confidence": 0.0, "matched_keywords": [], "auto_matched": False}

    haystack = _normalize_text(f"{title} {description}")
    config_kw = current_app.config.get("CATEGORY_KEYWORDS", {})

    best_cat = None
    best_hits = []
    best_score = 0.0

    for cat in categories:
        # Combine DB keywords + config keywords for easy live editing
        keywords = list(dict.fromkeys(cat.keyword_list() + [k.lower() for k in config_kw.get(cat.slug, [])]))
        hits = []
        score = 0.0
        for kw in keywords:
            if not kw:
                continue
            pattern = r"\b" + re.escape(kw) + r"\b"
            if re.search(pattern, haystack):
                hits.append(kw)
                # Multi-word exact phrases carry slightly higher confidence
                score += 1.6 if " " in kw else 1.0
        if score > best_score:
            best_score = score
            best_hits = hits
            best_cat = cat

    if best_cat and best_score > 0:
        confidence = min(0.98, round(0.45 + 0.14 * best_score, 2))
        return {
            "category": best_cat,
            "confidence": confidence,
            "matched_keywords": best_hits,
            "auto_matched": True,
        }

    fallback = db.session.get(Category, fallback_category_id) if fallback_category_id else categories[0]
    return {
        "category": fallback or categories[0],
        "confidence": 0.25,
        "matched_keywords": [],
        "auto_matched": False,
    }


def detect_duplicates(
    category_id: int | None,
    ward_id: int | None,
    address: str,
    title: str,
    description: str,
    limit: int = 4,
) -> list[dict]:
    """
    Compare active complaints against the new submission using category, ward,
    address overlap, and difflib sequence similarity on title + description.
    """
    threshold = float(current_app.config.get("DUPLICATE_SIMILARITY_THRESHOLD", 0.52))
    active_complaints = (
        Complaint.query.filter(Complaint.status.in_(["Submitted", "Verified", "Assigned", "In Progress"]))
        .order_by(Complaint.created_at.desc())
        .all()
    )

    new_addr = _normalize_text(address)
    new_text = _normalize_text(f"{title} {description}")
    new_tokens = {t for t in new_text.split() if len(t) > 2}

    matches = []
    for c in active_complaints:
        existing_addr = _normalize_text(c.address)
        existing_text = _normalize_text(f"{c.title} {c.description}")
        existing_tokens = {t for t in existing_text.split() if len(t) > 2}

        text_ratio = SequenceMatcher(None, new_text, existing_text).ratio() if new_text and existing_text else 0.0
        addr_ratio = SequenceMatcher(None, new_addr, existing_addr).ratio() if new_addr and existing_addr else 0.0

        token_overlap = 0.0
        if new_tokens and existing_tokens:
            token_overlap = len(new_tokens & existing_tokens) / max(1, min(len(new_tokens), len(existing_tokens)))

        same_cat = 1.0 if (category_id and c.category_id == category_id) else 0.0
        same_ward = 1.0 if (ward_id and c.ward_id == ward_id) else 0.0

        combined = (
            0.34 * max(text_ratio, token_overlap * 0.85)
            + 0.24 * addr_ratio
            + 0.22 * same_cat
            + 0.20 * same_ward
        )

        # Require meaningful textual or address similarity (avoid flagging unrelated same-ward complaints)
        if combined >= threshold and (text_ratio >= 0.30 or token_overlap >= 0.35 or addr_ratio >= 0.55):
            reasons = []
            if same_cat:
                reasons.append("Same category")
            if same_ward:
                reasons.append("Same ward")
            if addr_ratio >= 0.45:
                reasons.append("Similar address")
            if max(text_ratio, token_overlap) >= 0.35:
                reasons.append("Similar issue description")

            matches.append(
                {
                    "id": c.id,
                    "reference_code": c.reference_code,
                    "title": c.title,
                    "address": c.address,
                    "ward": c.ward.name if c.ward else "",
                    "category": c.category.name if c.category else "",
                    "status": c.status,
                    "priority": c.priority,
                    "upvote_count": c.upvote_count,
                    "similarity": round(combined * 100),
                    "reasons": reasons,
                    "url": f"/complaints/{c.reference_code}",
                }
            )

    matches.sort(key=lambda m: m["similarity"], reverse=True)
    return matches[:limit]


def calculate_priority(category: Category | None, upvote_count: int = 0, created_at: datetime | None = None) -> dict:
    """
    Calculate explainable priority score using configurable weights:
    severity + community upvotes + complaint age.
    """
    weights = current_app.config["PRIORITY_WEIGHTS"]
    thresholds = current_app.config["PRIORITY_THRESHOLDS"]

    severity = category.severity_score if category else 3
    severity_pts = round(severity * float(weights["severity_weight"]), 1)

    upvote_pts = round(
        min(max(0, upvote_count) * float(weights["upvote_weight"]), float(weights["upvote_cap"])),
        1,
    )

    if created_at:
        age_hours = max(0.0, (utcnow() - created_at).total_seconds() / 3600.0)
    else:
        age_hours = 0.0
    age_pts = round(
        min(age_hours * float(weights["age_per_hour_weight"]), float(weights["age_cap"])),
        1,
    )

    total_score = round(severity_pts + upvote_pts + age_pts, 1)

    if total_score >= thresholds["Critical"]:
        tier = "Critical"
    elif total_score >= thresholds["High"]:
        tier = "High"
    elif total_score >= thresholds["Medium"]:
        tier = "Medium"
    else:
        tier = "Low"

    cat_name = category.name if category else "General"
    explanation = (
        f"Score {total_score}/120 → {tier}: "
        f"Category severity ({cat_name}: {severity}/5 = +{severity_pts}), "
        f"Community upvotes ({upvote_count} votes = +{upvote_pts}), "
        f"Complaint age ({int(age_hours)} hrs = +{age_pts})."
    )

    return {
        "priority": tier,
        "score": total_score,
        "explanation": explanation,
        "breakdown": {
            "severity_pts": severity_pts,
            "upvote_pts": upvote_pts,
            "age_pts": age_pts,
        },
    }


def compute_due_at(priority: str, created_at: datetime | None = None) -> datetime:
    base = created_at or utcnow()
    deadlines = current_app.config["RESOLUTION_DEADLINES_HOURS"]
    hours = int(deadlines.get(priority, deadlines.get("Medium", 96)))
    return base + timedelta(hours=hours)


def refresh_complaint_priority(complaint: Complaint, update_due_at: bool = False) -> dict:
    """Recalculate priority for an existing complaint after upvotes, category edits, or aging."""
    res = calculate_priority(complaint.category, complaint.upvote_count, complaint.created_at)
    complaint.priority = res["priority"]
    complaint.priority_score = res["score"]
    complaint.priority_explanation = res["explanation"]
    if update_due_at:
        complaint.due_at = compute_due_at(complaint.priority, complaint.created_at)
    return res


def recommend_workers(complaint: Complaint, limit: int = 5) -> list[dict]:
    """
    Recommend suitable field workers ordered by:
    department match, skill relevance, availability, and lowest active workload.
    """
    rules = current_app.config["WORKER_ASSIGNMENT_RULES"]
    dept_workers = Worker.query.filter_by(department_id=complaint.department_id).all()
    if not dept_workers:
        dept_workers = Worker.query.all()

    issue_tokens = set(_normalize_text(f"{complaint.title} {complaint.description} {complaint.category.name if complaint.category else ''}").split())
    recommendations = []

    for w in dept_workers:
        workload = w.active_workload
        skills = w.skill_list()
        matched_skills = [
            s for s in skills
            if any(tok in s or s in tok for tok in issue_tokens if len(tok) > 2)
        ]

        dept_pts = rules["department_match_bonus"] if w.department_id == complaint.department_id else 0.0
        skill_pts = rules["skill_match_bonus"] if matched_skills else (rules["skill_match_bonus"] * 0.3)
        avail_pts = rules["availability_bonus"] if (w.is_available and workload < w.max_capacity) else -20.0
        load_penalty = workload * rules["workload_penalty_per_task"]

        score = round(dept_pts + skill_pts + avail_pts - load_penalty, 1)

        reasons = []
        if w.department_id == complaint.department_id:
            reasons.append("Department match")
        if matched_skills:
            reasons.append(f"Skills: {', '.join(matched_skills[:2])}")
        if w.is_available and workload < w.max_capacity:
            reasons.append("Available")
        elif not w.is_available:
            reasons.append("Currently unavailable")
        else:
            reasons.append("At max capacity")
        reasons.append(f"Active load: {workload}/{w.max_capacity}")

        recommendations.append(
            {
                "worker_id": w.id,
                "name": w.user.full_name if w.user else f"Worker #{w.id}",
                "skills": w.skills,
                "is_available": w.is_available,
                "active_workload": workload,
                "max_capacity": w.max_capacity,
                "score": score,
                "reasons": reasons,
                "is_top": False,
            }
        )

    # Prefer eligible workers first, then highest score, then lowest active workload
    recommendations.sort(
        key=lambda r: (
            1 if (r["is_available"] and r["active_workload"] < r["max_capacity"]) else 0,
            r["score"],
            -r["active_workload"],
        ),
        reverse=True,
    )
    if recommendations:
        recommendations[0]["is_top"] = True
    return recommendations[:limit]
