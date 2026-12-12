from flask import Blueprint, render_template, request, jsonify, abort, redirect, url_for
from flask_login import login_required, current_user
from sqlalchemy import or_, and_
from app import db
from app.models import Profile, ConnectionRequest, Message, ProfileRating, BlockedUser, get_blocked_ids_for, is_blocked_between, get_ratings_map, compute_bayesian_rating

chat_bp = Blueprint("chat", __name__)


def _get_accepted_partners(me_id: int):
    conns = ConnectionRequest.query.filter(
        ConnectionRequest.status == "accepted",
        or_(
            ConnectionRequest.sender_id == me_id,
            ConnectionRequest.receiver_id == me_id,
        ),
    ).all()
    partner_ids = [
        c.receiver_id if c.sender_id == me_id else c.sender_id for c in conns
    ]
    blocked = get_blocked_ids_for(me_id)
    partner_ids = [pid for pid in partner_ids if pid not in blocked]
    return Profile.query.filter(Profile.id.in_(partner_ids)).all() if partner_ids else []


def _is_connected(me_id: int, other_id: int) -> bool:
    if is_blocked_between(me_id, other_id):
        return False
    return (
        ConnectionRequest.query.filter(
            ConnectionRequest.status == "accepted",
            or_(
                and_(ConnectionRequest.sender_id == me_id, ConnectionRequest.receiver_id == other_id),
                and_(ConnectionRequest.sender_id == other_id, ConnectionRequest.receiver_id == me_id),
            ),
        ).first()
        is not None
    )


@chat_bp.route("/chat")
@chat_bp.route("/chat/<int:partner_id>")
@login_required
def inbox(partner_id=None):
    me = current_user.profile
    partners = _get_accepted_partners(me.id)
    threads = []
    partner_ids = [p.id for p in partners]
    last_msg_map = {}
    unread_map = {}

    if partner_ids:
        from sqlalchemy import func, case
        # Single query for unread counts per partner
        unread_rows = (
            db.session.query(Message.sender_id, func.count(Message.id))
            .filter(
                Message.receiver_id == me.id,
                Message.sender_id.in_(partner_ids),
                Message.is_read == False,
            )
            .group_by(Message.sender_id)
            .all()
        )
        unread_map = dict(unread_rows)

        # Single query for latest message ID per conversation pair
        other_col = case(
            (Message.sender_id == me.id, Message.receiver_id),
            else_=Message.sender_id,
        )
        latest_ids_subq = (
            db.session.query(func.max(Message.id).label("max_id"))
            .filter(
                or_(
                    and_(Message.sender_id == me.id, Message.receiver_id.in_(partner_ids)),
                    and_(Message.receiver_id == me.id, Message.sender_id.in_(partner_ids)),
                )
            )
            .group_by(other_col)
            .all()
        )
        latest_ids = [r.max_id for r in latest_ids_subq if r.max_id]
        if latest_ids:
            for m in Message.query.filter(Message.id.in_(latest_ids)).all():
                other_id = m.receiver_id if m.sender_id == me.id else m.sender_id
                last_msg_map[other_id] = m

    for p in partners:
        last_msg = last_msg_map.get(p.id)
        threads.append({
            "partner": p,
            "last_msg": last_msg,
            "unread": unread_map.get(p.id, 0),
            "sort_key": last_msg.id if last_msg else 0,
        })

    threads.sort(key=lambda t: t["sort_key"], reverse=True)
    active_partner = None
    messages = []

    if partners:
        active_partner = (
            threads[0]["partner"]
            if partner_id is None
            else next((p for p in partners if p.id == partner_id), None)
        )
        if active_partner is None:
            return redirect(url_for("chat.inbox"))

        Message.query.filter_by(sender_id=active_partner.id, receiver_id=me.id, is_read=False).update({"is_read": True})
        db.session.commit()
        for t in threads:
            if t["partner"].id == active_partner.id:
                t["unread"] = 0

        messages = (
            Message.query.filter(
                or_(
                    and_(Message.sender_id == me.id, Message.receiver_id == active_partner.id),
                    and_(Message.sender_id == active_partner.id, Message.receiver_id == me.id),
                )
            )
            .order_by(Message.id.asc())
            .limit(100)
            .all()
        )

    partner_rating = {"score": None, "display": "New", "count": 0}
    my_given_rating = 0
    if active_partner:
        partner_rating = get_ratings_map([active_partner.id]).get(active_partner.id, partner_rating)
        existing_r = ProfileRating.query.filter_by(rater_id=me.id, rated_id=active_partner.id).first()
        my_given_rating = existing_r.stars if existing_r else 0

    pending_count = ConnectionRequest.query.filter_by(receiver_id=me.id, status="pending").count()
    return render_template(
        "chat.html",
        threads=threads,
        active_partner=active_partner,
        messages=messages,
        pending_count=pending_count,
        partner_rating=partner_rating,
        my_given_rating=my_given_rating,
    )


@chat_bp.route("/chat/<int:partner_id>/send", methods=["POST"])
@login_required
def send_message(partner_id):
    me = current_user.profile
    if not _is_connected(me.id, partner_id):
        abort(403)
    data = request.get_json(silent=True) or request.form
    body = (data.get("body") or "").strip()[:1000]
    if not body:
        return jsonify({"ok": False}), 400
    msg = Message(sender_id=me.id, receiver_id=partner_id, body=body)
    db.session.add(msg)
    db.session.commit()
    return jsonify({
        "ok": True,
        "message": {
            "id": msg.id,
            "sender_id": msg.sender_id,
            "body": msg.body,
            "time": msg.created_at.strftime("%I:%M %p").lstrip("0"),
        },
    })


@chat_bp.route("/chat/<int:partner_id>/poll")
@login_required
def poll_messages(partner_id):
    me = current_user.profile
    if not _is_connected(me.id, partner_id):
        abort(403)
    after_id = request.args.get("after_id", 0, type=int)
    new_msgs = (
        Message.query.filter(
            Message.id > after_id,
            or_(
                and_(Message.sender_id == me.id, Message.receiver_id == partner_id),
                and_(Message.sender_id == partner_id, Message.receiver_id == me.id),
            ),
        )
        .order_by(Message.id.asc())
        .all()
    )
    unread_ids = [m.id for m in new_msgs if m.receiver_id == me.id and not m.is_read]
    if unread_ids:
        Message.query.filter(Message.id.in_(unread_ids)).update({"is_read": True}, synchronize_session=False)
        db.session.commit()
    return jsonify({
        "messages": [
            {
                "id": m.id,
                "sender_id": m.sender_id,
                "body": m.body,
                "time": m.created_at.strftime("%I:%M %p").lstrip("0"),
            }
            for m in new_msgs
        ]
    })


@chat_bp.route("/chat/unread-count")
@login_required
def unread_count():
    if not current_user.profile:
        return jsonify({"count": 0})
    count = Message.query.filter_by(
        receiver_id=current_user.profile.id,
        is_read=False,
    ).count()
    return jsonify({"count": count})


@chat_bp.route("/chat/gifs")
@login_required
def search_gifs():
    import requests as req_lib
    q = (request.args.get("q") or "").strip()
    fallback_gifs = [
        {"title": "Hey wave", "url": "https://media.tenor.com/2roX3uxz_68AAAAM/cat-space.gif"},
        {"title": "Heart love", "url": "https://media.tenor.com/fTTVgygGDh8AAAAM/kitty-cat-sandwich.gif"},
        {"title": "Coffee study", "url": "https://media.tenor.com/8C0_k5xL4YAAAAAM/cat-typing.gif"},
        {"title": "Laughing lol", "url": "https://media.tenor.com/9X4bM4xY8Y0AAAAM/dog-smile.gif"},
        {"title": "High five", "url": "https://media.tenor.com/4g2Q8kL9p1AAAAAM/high-five-cat.gif"},
        {"title": "Chilling vibe", "url": "https://media.tenor.com/7p3M2nQ5r2EAAAAM/vibing-cat.gif"},
    ]
    try:
        endpoint = "https://g.tenor.com/v1/search" if q else "https://g.tenor.com/v1/trending"
        params = {"key": "LIVDSRZULELA", "limit": 16, "media_filter": "minimal"}
        if q:
            params["q"] = q
        resp = req_lib.get(endpoint, params=params, timeout=3.5)
        if resp.ok:
            results = []
            for item in resp.json().get("results", []):
                media = (item.get("media") or [{}])[0]
                gif_obj = media.get("tinygif") or media.get("gif") or {}
                if gif_obj.get("url"):
                    results.append({"title": item.get("content_description", "GIF"), "url": gif_obj["url"]})
            if results:
                return jsonify({"gifs": results})
    except Exception:
        pass
    return jsonify({"gifs": fallback_gifs})


@chat_bp.route("/rate/<int:target_id>", methods=["POST"])
@login_required
def rate_partner(target_id):
    me = current_user.profile
    if not me or me.id == target_id or not _is_connected(me.id, target_id):
        abort(403)
    data = request.get_json(silent=True) or request.form
    try:
        stars = int(data.get("stars", 0))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid rating"}), 400
    if stars < 1 or stars > 5:
        return jsonify({"ok": False, "error": "Stars must be 1 to 5"}), 400

    existing = ProfileRating.query.filter_by(rater_id=me.id, rated_id=target_id).first()
    if existing:
        existing.stars = stars
    else:
        db.session.add(ProfileRating(rater_id=me.id, rated_id=target_id, stars=stars))
    db.session.commit()

    updated = get_ratings_map([target_id])[target_id]
    return jsonify({"ok": True, "my_stars": stars, "rating": updated})


@chat_bp.route("/block/<int:target_id>", methods=["POST"])
@login_required
def block_user(target_id):
    me = current_user.profile
    if not me or me.id == target_id:
        abort(403)
    target = Profile.query.get_or_404(target_id)

    if not BlockedUser.query.filter_by(blocker_id=me.id, blocked_id=target.id).first():
        db.session.add(BlockedUser(blocker_id=me.id, blocked_id=target.id))

    # Remove any pending or accepted connection between the two users
    ConnectionRequest.query.filter(
        or_(
            and_(ConnectionRequest.sender_id == me.id, ConnectionRequest.receiver_id == target.id),
            and_(ConnectionRequest.sender_id == target.id, ConnectionRequest.receiver_id == me.id),
        )
    ).delete(synchronize_session=False)

    db.session.commit()
    if request.is_json:
        return jsonify({"ok": True})
    return redirect(url_for("chat.inbox"))


@chat_bp.route("/unblock/<int:target_id>", methods=["POST"])
@login_required
def unblock_user(target_id):
    me = current_user.profile
    if not me:
        abort(403)
    BlockedUser.query.filter_by(blocker_id=me.id, blocked_id=target_id).delete(synchronize_session=False)
    db.session.commit()
    if request.is_json:
        return jsonify({"ok": True})
    return redirect("/explore?tab=blocked")
