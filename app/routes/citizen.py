"""
Module 1 — Citizen & Community Management routes:
- Citizen dashboard with live metrics
- Complaint reporting with auto-categorization, duplicate suggestions & photo upload
- Community upvoting (unique per citizen/complaint)
- Resolution verification (close) & reopening
- Post-closure ratings & feedback
"""

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.complaint import Complaint, ComplaintImage, Feedback, Upvote
from app.models.core import Category, Ward
from app.services.auth_service import (
    generate_reference_code,
    get_current_user,
    role_required,
    save_uploaded_image,
)
from app.services.smart_engine import (
    auto_categorize,
    calculate_priority,
    compute_due_at,
    detect_duplicates,
    refresh_complaint_priority,
)
from app.services.workflow_service import (
    detect_and_escalate_overdue,
    notify_role,
    record_history,
    reopen_complaint,
    transition_status,
)

citizen_bp = Blueprint("citizen", __name__)


@citizen_bp.route("/citizen/dashboard")
@role_required("citizen")
def dashboard():
    detect_and_escalate_overdue()
    user = get_current_user()
    my_complaints = (
        Complaint.query.filter_by(reporter_id=user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )
    stats = {
        "total": len(my_complaints),
        "pending": sum(1 for c in my_complaints if c.status in {"Submitted", "Verified"}),
        "in_progress": sum(1 for c in my_complaints if c.status in {"Assigned", "In Progress"}),
        "resolved": sum(1 for c in my_complaints if c.status in {"Resolved", "Closed"}),
        "awaiting_verify": sum(1 for c in my_complaints if c.status == "Resolved"),
        "overdue": sum(1 for c in my_complaints if c.is_overdue and c.status not in {"Resolved", "Closed"}),
    }

    upvoted_ids = {row.complaint_id for row in Upvote.query.filter_by(user_id=user.id).all()}
    status_counts = {
        "Submitted": sum(1 for c in my_complaints if c.status == "Submitted"),
        "Verified": sum(1 for c in my_complaints if c.status == "Verified"),
        "Assigned": sum(1 for c in my_complaints if c.status == "Assigned"),
        "In Progress": sum(1 for c in my_complaints if c.status == "In Progress"),
        "Resolved": sum(1 for c in my_complaints if c.status == "Resolved"),
        "Closed": sum(1 for c in my_complaints if c.status == "Closed"),
    }
    return render_template(
        "citizen/dashboard.html",
        complaints=my_complaints,
        stats=stats,
        status_counts=status_counts,
        upvoted_ids=upvoted_ids,
        community_trending=Complaint.query.order_by(Complaint.upvote_count.desc()).limit(5).all(),
    )


@citizen_bp.route("/report", methods=["GET", "POST"])
@role_required("citizen", "admin")
def report():
    categories = Category.query.order_by(Category.id.asc()).all()
    wards = Ward.query.order_by(Ward.code.asc()).all()
    user = get_current_user()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        ward_id = request.form.get("ward_id", type=int)
        address = request.form.get("address", "").strip()
        landmark = request.form.get("landmark", "").strip()
        selected_cat_id = request.form.get("category_id", type=int)
        force_submit = request.form.get("ignore_duplicates") == "1"

        errors = []
        if len(title) < 5:
            errors.append("Please enter a concise title (at least 5 characters).")
        if len(description) < 12:
            errors.append("Please describe the issue in at least 12 characters.")
        if not ward_id or not db.session.get(Ward, ward_id):
            errors.append("Please select a valid ward.")
        if len(address) < 4:
            errors.append("Please provide a street address or location.")

        # Validate image upload before checking duplicates
        photo = request.files.get("photo")
        stored_name, original_name, upload_err = save_uploaded_image(photo)
        if upload_err:
            errors.append(upload_err)

        if errors:
            for e in errors:
                flash(e, "danger")
            return (
                render_template(
                    "citizen/report.html",
                    categories=categories,
                    wards=wards,
                    form_data=request.form,
                    duplicates=[],
                ),
                400,
            )

        # Smart Module 2: Auto-categorize if user left on auto or verify keywords
        auto_result = auto_categorize(title, description, fallback_category_id=selected_cat_id)
        selected_cat = db.session.get(Category, selected_cat_id) if selected_cat_id else None
        if selected_cat:
            chosen_cat = selected_cat
            auto_used = auto_result["category"].id == chosen_cat.id and auto_result["auto_matched"]
        else:
            chosen_cat = auto_result["category"]
            auto_used = auto_result["auto_matched"]

        # Duplicate check (unless user explicitly clicked "Submit Anyway")
        duplicates = detect_duplicates(chosen_cat.id, ward_id, address, title, description)
        if duplicates and not force_submit:
            flash(
                "Similar active complaints were found nearby. You can upvote an existing report or confirm to submit anyway.",
                "warning",
            )
            return render_template(
                "citizen/report.html",
                categories=categories,
                wards=wards,
                form_data=request.form,
                duplicates=duplicates,
                detected_category=chosen_cat,
                uploaded_preview_warning=bool(stored_name),
            )

        # Priority calculation
        prio = calculate_priority(chosen_cat, upvote_count=0, created_at=None)
        due_at = compute_due_at(prio["priority"])

        complaint = Complaint(
            reference_code=generate_reference_code(),
            title=title,
            description=description,
            address=address,
            landmark=landmark,
            status="Submitted",
            priority=prio["priority"],
            priority_score=prio["score"],
            priority_explanation=prio["explanation"],
            category_id=chosen_cat.id,
            department_id=chosen_cat.department_id,
            ward_id=ward_id,
            reporter_id=user.id,
            auto_categorized=auto_used,
            due_at=due_at,
        )

        try:
            db.session.add(complaint)
            db.session.flush()

            if stored_name:
                db.session.add(
                    ComplaintImage(
                        complaint_id=complaint.id,
                        image_type="before",
                        filename=stored_name,
                        original_name=original_name or stored_name,
                        uploaded_by_id=user.id,
                    )
                )

            note_parts = [f"Complaint submitted under {chosen_cat.name}."]
            if auto_result["matched_keywords"]:
                note_parts.append(
                    f"Auto-categorized keywords: {', '.join(auto_result['matched_keywords'][:4])}."
                )
            record_history(complaint, None, "Submitted", user, " ".join(note_parts))

            notify_role(
                "admin",
                f"New Complaint: {complaint.reference_code}",
                f"'{complaint.title}' submitted in {complaint.ward.name} ({complaint.priority} priority).",
                level="warning" if complaint.priority in {"High", "Critical"} else "info",
                complaint_id=complaint.id,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            flash("Could not save complaint. Please try again.", "danger")
            return render_template(
                "citizen/report.html",
                categories=categories,
                wards=wards,
                form_data=request.form,
                duplicates=[],
            ), 500

        flash(f"Complaint submitted! Tracking ID: {complaint.reference_code}", "success")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))

    return render_template(
        "citizen/report.html",
        categories=categories,
        wards=wards,
        form_data={},
        duplicates=[],
    )


@citizen_bp.route("/api/smart/analyze", methods=["POST"])
@role_required("citizen", "admin", "officer")
def smart_analyze():
    payload = request.get_json(silent=True) or {}
    title = payload.get("title", "")
    description = payload.get("description", "")
    ward_id = payload.get("ward_id")
    address = payload.get("address", "")
    category_id = payload.get("category_id")

    def _safe_int(val):
        try:
            return int(val) if val not in (None, "") else None
        except (TypeError, ValueError):
            return None

    safe_cat_id = _safe_int(category_id)
    safe_ward_id = _safe_int(ward_id)

    cat_res = auto_categorize(title, description, fallback_category_id=safe_cat_id)
    matched_cat = cat_res["category"]

    effective_cat_id = safe_cat_id if safe_cat_id else (matched_cat.id if matched_cat else None)
    effective_cat = db.session.get(Category, effective_cat_id) if effective_cat_id else matched_cat

    prio = calculate_priority(effective_cat, upvote_count=0, created_at=None)
    dupes = []
    if len((title + description).strip()) >= 8 or len(address.strip()) >= 4:
        dupes = detect_duplicates(
            effective_cat_id,
            safe_ward_id,
            address,
            title,
            description,
        )

    return jsonify(
        {
            "category": {
                "id": matched_cat.id if matched_cat else None,
                "name": matched_cat.name if matched_cat else "",
                "department": matched_cat.department.name if matched_cat and matched_cat.department else "",
                "confidence": cat_res["confidence"],
                "matched_keywords": cat_res["matched_keywords"],
                "auto_matched": cat_res["auto_matched"],
            },
            "priority": prio,
            "duplicates": dupes,
        }
    )


@citizen_bp.route("/complaints/<reference_code>/upvote", methods=["POST"])
@role_required("citizen", "admin", "officer", "worker")
def upvote(reference_code: str):
    user = get_current_user()
    complaint = Complaint.query.filter_by(reference_code=reference_code.strip().upper()).first_or_404()

    existing = Upvote.query.filter_by(complaint_id=complaint.id, user_id=user.id).first()
    if existing:
        if request.is_json or request.headers.get("X-Requested-With") == "fetch":
            return jsonify({"ok": False, "already_upvoted": True, "upvote_count": complaint.upvote_count, "message": "You have already upvoted this complaint."}), 409
        flash("You have already upvoted this complaint.", "info")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))

    try:
        db.session.add(Upvote(complaint_id=complaint.id, user_id=user.id))
        complaint.upvote_count += 1
        refresh_complaint_priority(complaint, update_due_at=False)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "message": "Already upvoted."}), 409

    if request.is_json or request.headers.get("X-Requested-With") == "fetch":
        return jsonify(
            {
                "ok": True,
                "upvote_count": complaint.upvote_count,
                "priority": complaint.priority,
                "priority_score": complaint.priority_score,
                "priority_explanation": complaint.priority_explanation,
                "message": "Upvote added! Priority score recalculated.",
            }
        )
    flash("Upvote recorded! Community priority updated.", "success")
    return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))


@citizen_bp.route("/complaints/<reference_code>/verify", methods=["POST"])
@role_required("citizen")
def verify_resolution(reference_code: str):
    user = get_current_user()
    complaint = Complaint.query.filter_by(reference_code=reference_code.strip().upper()).first_or_404()

    if complaint.reporter_id != user.id:
        flash("Only the citizen who reported this complaint can verify and close it.", "danger")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))

    ok, msg = transition_status(
        complaint,
        "Closed",
        user,
        note="Citizen verified the completed resolution and closed the complaint.",
    )
    if ok:
        db.session.commit()
        flash("Thank you! Resolution confirmed and complaint closed. Please share a rating below.", "success")
    else:
        db.session.rollback()
        flash(msg, "danger")
    return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))


@citizen_bp.route("/complaints/<reference_code>/reopen", methods=["POST"])
@role_required("citizen")
def reopen(reference_code: str):
    user = get_current_user()
    complaint = Complaint.query.filter_by(reference_code=reference_code.strip().upper()).first_or_404()
    reason = request.form.get("reason", "").strip()

    ok, msg = reopen_complaint(complaint, user, reason)
    if ok:
        db.session.commit()
        flash(msg, "warning")
    else:
        db.session.rollback()
        flash(msg, "danger")
    return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))


@citizen_bp.route("/complaints/<reference_code>/feedback", methods=["POST"])
@role_required("citizen")
def submit_feedback(reference_code: str):
    user = get_current_user()
    complaint = Complaint.query.filter_by(reference_code=reference_code.strip().upper()).first_or_404()

    if complaint.reporter_id != user.id:
        flash("Only the reporting citizen can submit feedback.", "danger")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))
    if complaint.status != "Closed":
        flash("Feedback can only be submitted after a complaint is closed.", "warning")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))
    if complaint.feedback is not None:
        flash("You have already submitted feedback for this complaint.", "info")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))

    rating = request.form.get("rating", type=int)
    comment = request.form.get("comment", "").strip()
    if not rating or rating < 1 or rating > 5:
        flash("Please choose a rating between 1 and 5 stars.", "danger")
        return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))

    db.session.add(
        Feedback(
            complaint_id=complaint.id,
            user_id=user.id,
            rating=rating,
            comment=comment[:600],
        )
    )
    db.session.commit()
    flash("Thank you for rating the resolution!", "success")
    return redirect(url_for("public.track_complaint", reference_code=complaint.reference_code))
