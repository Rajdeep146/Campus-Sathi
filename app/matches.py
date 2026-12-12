import re
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from app import db
from sqlalchemy.orm import joinedload
from app.models import get_blocked_ids_for, get_ratings_map, Profile, ConnectionRequest

matches_bp = Blueprint("matches", __name__)

STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "when",
    "at", "by", "for", "with", "about", "against", "between", "into",
    "through", "during", "before", "after", "above", "below", "to", "from",
    "up", "down", "in", "out", "on", "off", "over", "under", "again",
    "further", "once", "here", "there", "where", "why", "how", "all",
    "any", "both", "each", "few", "more", "most", "other", "some", "such",
    "no", "nor", "not", "only", "own", "same", "so", "than", "too", "very",
    "can", "will", "just", "should", "now", "i", "me", "my", "myself",
    "we", "our", "ours", "you", "your", "he", "she", "it", "they", "them",
    "am", "is", "are", "was", "were", "be", "been", "being", "have", "has",
    "had", "do", "does", "did", "like", "love", "enjoy", "looking", "campus",
    "student", "year", "people", "someone", "new", "good", "really", "also"
}


def _parse_interests(raw: str) -> dict:
    """Returns {normalized_tag: original_display_tag}."""
    tags = {}
    if not raw:
        return tags
    for item in raw.split(","):
        clean = item.strip()
        if clean:
            tags[clean.lower()] = clean
    return tags


def _tokenize(text: str) -> set:
    if not text:
        return set()
    words = re.findall(r"[a-z0-9]{3,}", text.lower())
    return {w for w in words if w not in STOP_WORDS}


def compute_match(me: Profile, other: Profile) -> dict:
    """Scores compatibility (0-99%) using interests, bio keywords, and intent."""
    my_tags = _parse_interests(me.interests)
    other_tags = _parse_interests(other.interests)

    shared_tag_keys = set(my_tags.keys()) & set(other_tags.keys())
    shared_interests = [other_tags[k] for k in sorted(shared_tag_keys)]

    # Token-level overlap across interests + bio
    my_interest_tokens = _tokenize(me.interests)
    other_interest_tokens = _tokenize(other.interests)
    shared_interest_words = my_interest_tokens & other_interest_tokens

    my_bio_tokens = _tokenize(me.bio)
    other_bio_tokens = _tokenize(other.bio)

    # Cross-match: your bio vs their interests, your interests vs their bio, and bio vs bio
    shared_bio_words = (
        (my_bio_tokens & other_bio_tokens)
        | (my_bio_tokens & other_interest_tokens)
        | (my_interest_tokens & other_bio_tokens)
    ) - {w for tag in shared_tag_keys for w in _tokenize(tag)}

    # Weighted raw score
    score = 0.0
    if my_tags or other_tags:
        union_tags = max(len(set(my_tags.keys()) | set(other_tags.keys())), 1)
        tag_ratio = len(shared_tag_keys) / union_tags
        score += min(48.0, (len(shared_tag_keys) * 16.0) + (tag_ratio * 24.0))

    if my_interest_tokens and other_interest_tokens:
        word_ratio = len(shared_interest_words) / max(
            min(len(my_interest_tokens), len(other_interest_tokens)), 1
        )
        score += min(16.0, word_ratio * 16.0)

    if shared_bio_words:
        score += min(24.0, len(shared_bio_words) * 7.5)

    same_intent = bool(me.looking_for and me.looking_for == other.looking_for)
    if same_intent:
        score += 11.0

    pct = int(round(min(99, max(0, score))))

    return {
        "profile": other,
        "score": pct,
        "shared_interests": shared_interests,
        "shared_bio_words": sorted(shared_bio_words)[:5],
        "same_intent": same_intent,
    }


@matches_bp.route("/matches")
@login_required
def view_matches():
    me = current_user.profile
    candidates = Profile.query.options(joinedload(Profile.account)).filter(Profile.id != me.id, Profile.id.notin_(get_blocked_ids_for(me.id))).all()

    # Map existing connection states so buttons reflect current status
    sent = {
        r.receiver_id: r.status
        for r in ConnectionRequest.query.filter_by(sender_id=me.id).all()
    }
    received = {
        r.sender_id: r.status
        for r in ConnectionRequest.query.filter_by(receiver_id=me.id).all()
    }

    ranked = []
    for cand in candidates:
        if cand.account and cand.account.is_banned:
            continue
        info = compute_match(me, cand)
        if info["score"] > 0:
            if cand.id in sent:
                info["conn_status"] = f"sent_{sent[cand.id]}"
            elif cand.id in received:
                info["conn_status"] = f"received_{received[cand.id]}"
            else:
                info["conn_status"] = "none"
            ranked.append(info)

    _rmap = get_ratings_map([x["profile"].id for x in ranked])
    ranked.sort(
        key=lambda x: (
            (_rmap.get(x["profile"].id) or {}).get("score") if (_rmap.get(x["profile"].id) or {}).get("score") is not None else 3.5,
            x["score"],
        ),
        reverse=True,
    )

    pending_count = ConnectionRequest.query.filter_by(
        receiver_id=me.id, status="pending"
    ).count()

    has_profile_signals = bool((me.interests and me.interests.strip()) or (me.bio and me.bio.strip()))
    return render_template("matches.html",
        matches=ranked,
        has_profile_signals=has_profile_signals,
        pending_count=pending_count,
    )


@matches_bp.route("/matches/connect/<int:target_id>", methods=["POST"])
@login_required
def connect_from_matches(target_id):
    me = current_user.profile
    if target_id == me.id:
        return redirect(url_for("matches.view_matches"))

    existing = ConnectionRequest.query.filter(
        ((ConnectionRequest.sender_id == me.id) & (ConnectionRequest.receiver_id == target_id))
        | ((ConnectionRequest.sender_id == target_id) & (ConnectionRequest.receiver_id == me.id))
    ).first()

    if not existing:
        req = ConnectionRequest(sender_id=me.id, receiver_id=target_id, status="pending")
        db.session.add(req)
        db.session.commit()
        flash("Connection request sent!", "success")

    return redirect(url_for("matches.view_matches"))
