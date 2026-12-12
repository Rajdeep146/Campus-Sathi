import json
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from app import db
from app.models import (
    SKIN_TONES,
    FACE_SHAPES,
    HAIR_STYLES,
    HAIR_COLORS,
    EXPRESSIONS,
    EYEWEAR_OPTIONS,
    AVATAR_BACKGROUNDS,
    ConnectionRequest,
    generate_username,
)

profile_bp = Blueprint("profile", __name__)


@profile_bp.route("/profile", endpoint="edit_profile", methods=["GET", "POST"])
@profile_bp.route("/profile", endpoint="profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    prof = current_user.profile

    if request.method == "POST":
        action = request.form.get("action")

        if action == "reroll":
            prof.username = generate_username()
            db.session.commit()
            flash(f"New anonymous alias generated: {prof.username}", "success")
            return redirect(url_for("profile.edit_profile"))

        avatar_data = {
            "skin": request.form.get("skin", "warm_ivory"),
            "face": request.form.get("face", "oval"),
            "hair": request.form.get("hair", "short"),
            "hair_color": request.form.get("hair_color", "black"),
            "expression": request.form.get("expression", "smile"),
            "eyewear": request.form.get("eyewear", "none"),
            "bg": request.form.get("bg", "#F5EBE0"),
        }
        prof.avatar = json.dumps(avatar_data)

        prof.bio = request.form.get("bio", "").strip()[:200]
        prof.interests = request.form.get("interests", "").strip()[:200]
        prof.looking_for = request.form.get("looking_for", "friendship")
        prof.gender = request.form.get("gender", "")
        prof.gender_custom = (
            request.form.get("gender_custom", "").strip()[:30]
            if prof.gender == "self-describe"
            else ""
        )

        db.session.commit()
        flash("Profile and avatar updated!", "success")
        return redirect(url_for("profile.edit_profile"))

    pending_count = ConnectionRequest.query.filter_by(
        receiver_id=prof.id, status="pending"
    ).count()

    return render_template(
        "profile_edit.html",
        profile=prof,
        skin_tones=SKIN_TONES,
        face_shapes=FACE_SHAPES,
        hair_styles=HAIR_STYLES,
        hair_colors=HAIR_COLORS,
        expressions=EXPRESSIONS,
        eyewear_options=EYEWEAR_OPTIONS,
        avatar_backgrounds=AVATAR_BACKGROUNDS,
        pending_count=pending_count,
    )
