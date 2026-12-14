from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from sqlalchemy import or_, and_
from app import db
from app.models import get_blocked_ids_for, get_ratings_map, Profile, ConnectionRequest

main = Blueprint("main", __name__)
main_bp = main


def _pending_count(me_id: int) -> int:
    return ConnectionRequest.query.filter_by(receiver_id=me_id, status="pending").count()


@main.route("/")
@main.route("/home", endpoint="home")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.explore"))
    demo_profile = type("DemoProfile", (), {
        "id": 0,
        "avatar_cfg": {
            "bg": "#FDE68A",
            "skin": "warm_ivory",
            "hair_color": "black",
        },
    })()
    looking_options = [
        ("library_partner", "Library Partner"),
        ("event_partner", "Event Partner"),
        ("restaurant_date", "Restaurant Date"),
        ("dating", "Dating"),
        ("friendship", "Friendship"),
    ]
    return render_template(
        "home.html",
        profile=demo_profile,
        target_profile=demo_profile,
        looking_options=looking_options,
    )


@main.route("/explore")
@login_required
def explore():
    me = current_user.profile
    if not me:
        return redirect(url_for("profile.edit_profile"))

    intent_filter = (request.args.get("intent") or "").strip().lower()
    query = Profile.query.filter(Profile.id != me.id, Profile.id.notin_(get_blocked_ids_for(me.id)))
    if intent_filter in {"library_partner", "event_partner", "restaurant_date", "dating", "friendship"}:
        query = query.filter(Profile.looking_for == intent_filter)

    profiles = query.order_by(Profile.id.desc()).all()

    # Map existing connection states with each profile
    conns = ConnectionRequest.query.filter(
        or_(
            ConnectionRequest.sender_id == me.id,
            ConnectionRequest.receiver_id == me.id,
        )
    ).all()

    status_map = {}
    for c in conns:
        other_id = c.receiver_id if c.sender_id == me.id else c.sender_id
        if c.status == "accepted":
            status_map[other_id] = "accepted"
        elif c.status == "pending":
            status_map[other_id] = "sent" if c.sender_id == me.id else "incoming"
        elif other_id not in status_map:
            status_map[other_id] = c.status

    ratings_map = get_ratings_map([p.id for p in profiles])
    return render_template("explore.html", ratings_map=ratings_map,
        profiles=profiles,
        status_map=status_map,
        intent_filter=intent_filter,
        pending_count=_pending_count(me.id),
    )


@main.route("/connect/<int:target_id>", methods=["POST"])
@login_required
def send_request(target_id):
    me = current_user.profile
    if not me or target_id == me.id:
        return redirect(url_for("main.explore"))

    target = Profile.query.get_or_404(target_id)
    existing = ConnectionRequest.query.filter(
        or_(
            and_(ConnectionRequest.sender_id == me.id, ConnectionRequest.receiver_id == target.id),
            and_(ConnectionRequest.sender_id == target.id, ConnectionRequest.receiver_id == me.id),
        )
    ).first()

    if existing:
        if existing.status == "pending" and existing.receiver_id == me.id:
            existing.status = "accepted"
            db.session.commit()
            flash(f"You and {target.username} are now connected!", "success")
        elif existing.status == "declined":
            existing.sender_id = me.id
            existing.receiver_id = target.id
            existing.status = "pending"
            db.session.commit()
            flash(f"Connect request re-sent to {target.username}!", "success")
        elif existing.status == "accepted":
            flash(f"You are already connected with {target.username}.", "info")
        else:
            flash(f"Request to {target.username} is already pending.", "info")
    else:
        note = (request.form.get("note") or "").strip()[:240]
        req = ConnectionRequest(
            sender_id=me.id,
            receiver_id=target.id,
            status="pending",
            note=note if hasattr(ConnectionRequest, "note") else None,
        ) if hasattr(ConnectionRequest, "note") else ConnectionRequest(
            sender_id=me.id,
            receiver_id=target.id,
            status="pending",
        )
        db.session.add(req)
        db.session.commit()
        flash(f"Connect request sent to {target.username}!", "success")

    next_url = request.form.get("next") or request.referrer or url_for("main.explore")
    return redirect(next_url)


@main.route("/requests")
@login_required
def requests_page():
    me = current_user.profile
    if not me:
        return redirect(url_for("profile.edit_profile"))

    incoming = (
        ConnectionRequest.query.filter_by(receiver_id=me.id, status="pending")
        .order_by(ConnectionRequest.id.desc())
        .all()
    )
    outgoing = (
        ConnectionRequest.query.filter_by(sender_id=me.id, status="pending")
        .order_by(ConnectionRequest.id.desc())
        .all()
    )
    accepted = (
        ConnectionRequest.query.filter(
            ConnectionRequest.status == "accepted",
            or_(
                ConnectionRequest.sender_id == me.id,
                ConnectionRequest.receiver_id == me.id,
            ),
        )
        .order_by(ConnectionRequest.id.desc())
        .all()
    )

    connected_profiles = [
        c.receiver if c.sender_id == me.id else c.sender
        for c in accepted
    ]

    return render_template(
        "requests.html",
        incoming=incoming,
        outgoing=outgoing,
        connected_profiles=connected_profiles,
        pending_count=len(incoming),
    )


@main.route("/requests/<int:req_id>/<action>", methods=["POST"])
@login_required
def respond_request(req_id, action):
    me = current_user.profile
    conn = ConnectionRequest.query.get_or_404(req_id)

    if action in {"accept", "decline"} and conn.receiver_id == me.id and conn.status == "pending":
        conn.status = "accepted" if action == "accept" else "declined"
        db.session.commit()
        flash(
            f"Connected with {conn.sender.username}! You can now chat."
            if action == "accept"
            else "Request declined.",
            "success" if action == "accept" else "info",
        )
    elif action == "cancel" and conn.sender_id == me.id and conn.status == "pending":
        db.session.delete(conn)
        db.session.commit()
        flash("Request cancelled.", "info")

    return redirect(url_for("main.requests_page"))
