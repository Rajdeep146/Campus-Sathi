import re
import json
import random
from datetime import datetime
from app import db, login_manager
from flask_login import UserMixin

SKIN_TONES = {
    "porcelain": {"label": "Porcelain", "fill": "#FBE3D2", "shadow": "#E8C3AA"},
    "warm_ivory": {"label": "Warm Ivory", "fill": "#F3C6A5", "shadow": "#DCA47E"},
    "golden_tan": {"label": "Golden Tan", "fill": "#E0A370", "shadow": "#C5834E"},
    "olive": {"label": "Olive", "fill": "#C68652", "shadow": "#A66838"},
    "chestnut": {"label": "Chestnut", "fill": "#8D5524", "shadow": "#6E3F17"},
    "espresso": {"label": "Espresso", "fill": "#5C3818", "shadow": "#42260E"},
}

FACE_SHAPES = {
    "oval": "Oval",
    "round": "Round",
    "square": "Jawline",
    "heart": "Heart",
}

HAIR_STYLES = {
    "short": "Short Crop",
    "quiff": "Messy Quiff",
    "bob": "Wavy Bob",
    "long": "Long Straight",
    "curly": "Curly Volume",
    "bun": "Top Bun",
    "buzz": "Buzz Cut",
}

HAIR_COLORS = {
    "black": {"label": "Jet Black", "fill": "#1E1C1A"},
    "dark_brown": {"label": "Espresso", "fill": "#3E2723"},
    "chestnut": {"label": "Chestnut", "fill": "#6D4C41"},
    "auburn": {"label": "Auburn", "fill": "#8D3B24"},
    "blonde": {"label": "Honey", "fill": "#C99A5B"},
    "silver": {"label": "Ash Silver", "fill": "#8E8D8A"},
}

EXPRESSIONS = {
    "smile": "Warm Smile",
    "grin": "Big Grin",
    "calm": "Chill",
    "wink": "Playful Wink",
}

EYEWEAR_OPTIONS = {
    "none": "None",
    "round": "Round Glasses",
    "square": "Classic Frames",
}

AVATAR_BACKGROUNDS = {
    "#F5EBE0": "Warm Cream",
    "#F9DCC4": "Soft Peach",
    "#D8E2DC": "Sage Mist",
    "#ECE4DB": "Sandstone",
    "#FAE1DD": "Blush Coral",
    "#E4E2F5": "Soft Lavender",
}

MODIFIERS = [
    "Silent", "Curious", "Brave", "Calm", "Witty", "Gentle", "Sunny", "Quiet",
    "Midnight", "Velvet", "Cosmic", "Neon", "Chai", "Monsoon", "Amber", "Solar",
    "Misty", "Lucid", "Indie", "Crimson", "Golden", "LoFi", "Starlight", "Breezy",
    "Electric", "Retro", "Pixel", "Frosted", "Mystic", "Acoustic", "Ember", "Drift",
]

NOUNS = [
    "Owl", "Fox", "Panda", "Falcon", "Otter", "Tiger", "Koala", "Lynx",
    "Sparrow", "Comet", "Nomad", "Cipher", "Melody", "Horizon", "Lotus", "Phoenix",
    "Lantern", "Nimbus", "Cloud", "Firefly", "Espresso", "Juniper", "Breeze", "Echo",
    "Rover", "Voyager", "Canvas", "Pebble", "Zephyr", "Aether", "Solstice", "Mirage",
]

PERSONAS = [
    "Poet", "Dreamer", "Wanderer", "Coder", "Explorer", "Thinker", "Artist",
    "NightOwl", "Bookworm", "Guitarist", "Sketcher", "Stargazer", "Maverick",
    "Alchemist", "Runner", "Lyricist", "Seeker", "Drifter",
]


def generate_username():
    for _ in range(30):
        num = random.randint(11, 99)
        candidate = (
            f"{random.choice(MODIFIERS)}"
            f"{random.choice(NOUNS)}"
            f"{random.choice(PERSONAS)}"
            f"{num}"
        )
        if len(candidate) <= 38:
            try:
                if not Profile.query.filter_by(username=candidate).first():
                    return candidate
            except Exception:
                return candidate
    return f"{random.choice(MODIFIERS)}{random.choice(NOUNS)}{random.choice(PERSONAS)}{random.randint(10, 99)}"


class Account(db.Model, UserMixin):
    """Private identity. Only admins ever see this."""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.LargeBinary, nullable=False)
    is_verified = db.Column(db.Boolean, default=False)
    is_banned = db.Column(db.Boolean, default=False)
    otp_hash = db.Column(db.String(64))
    otp_expires = db.Column(db.DateTime)
    otp_attempts = db.Column(db.Integer, default=0)
    profile = db.relationship("Profile", backref="account", uselist=False)


class Profile(db.Model):
    """Public anonymous face. Never stores the email or name."""
    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(db.Integer, db.ForeignKey("account.id"), unique=True)
    username = db.Column(db.String(40), unique=True, default=generate_username)
    avatar = db.Column(db.Text, default="")
    bio = db.Column(db.String(200), default="")
    interests = db.Column(db.String(200), default="")
    looking_for = db.Column(db.String(30), default="friendship")
    gender = db.Column(db.String(30), default="")
    gender_custom = db.Column(db.String(30), default="")

    @property
    def avatar_cfg(self):
        if hasattr(self, "_cached_avatar_cfg") and getattr(self, "_cached_avatar_raw", None) == self.avatar:
            return self._cached_avatar_cfg

        idx = self.id or 1
        skin_keys = list(SKIN_TONES.keys())
        face_keys = list(FACE_SHAPES.keys())
        hair_keys = list(HAIR_STYLES.keys())
        hcolor_keys = list(HAIR_COLORS.keys())
        bg_keys = list(AVATAR_BACKGROUNDS.keys())

        defaults = {
            "skin": skin_keys[idx % len(skin_keys)],
            "face": face_keys[idx % len(face_keys)],
            "hair": hair_keys[idx % len(hair_keys)],
            "hair_color": hcolor_keys[idx % len(hcolor_keys)],
            "expression": "smile",
            "eyewear": "none",
            "bg": bg_keys[idx % len(bg_keys)],
        }
        if self.avatar:
            try:
                saved = json.loads(self.avatar)
                if isinstance(saved, dict):
                    defaults.update(saved)
            except Exception:
                pass

        self._cached_avatar_raw = self.avatar
        self._cached_avatar_cfg = defaults
        return defaults


class ConnectionRequest(db.Model):
    """Tracks connect requests between two anonymous profiles."""
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("profile.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("profile.id"), nullable=False)
    status = db.Column(db.String(20), default="pending")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    sender = db.relationship("Profile", foreign_keys=[sender_id], backref="sent_requests")
    receiver = db.relationship("Profile", foreign_keys=[receiver_id], backref="received_requests")

    __table_args__ = (
        db.UniqueConstraint("sender_id", "receiver_id", name="unique_pair_request"),
    )


class Message(db.Model):
    __bind_key__ = "chat"
    __table_args__ = (db.Index("ix_msg_receiver_unread", "receiver_id", "is_read"),)
    """Direct messages between accepted campus connections."""
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, nullable=False, index=True)
    receiver_id = db.Column(db.Integer, nullable=False, index=True)
    body = db.Column(db.String(1000), nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)



@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Account, int(user_id))


class ProfileRating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    rater_id = db.Column(db.Integer, db.ForeignKey("profile.id"), nullable=False, index=True)
    rated_id = db.Column(db.Integer, db.ForeignKey("profile.id"), nullable=False, index=True)
    stars = db.Column(db.Integer, nullable=False)  # 1 to 5
    updated_at = db.Column(db.DateTime, default=db.func.now(), onupdate=db.func.now())

    __table_args__ = (
        db.UniqueConstraint("rater_id", "rated_id", name="uq_rater_rated"),
    )


def compute_bayesian_rating(
    raw_avg: float | None,
    count: int,
    prior: float = 3.5,
    weight: int = 4,
    min_raters: int = 3,
) -> dict:
    """Anti-cheat rating: stays 'New' until >= 3 connected raters, then Bayesian-damped."""
    if not count or raw_avg is None or int(count) < min_raters:
        return {"score": None, "display": "New"}
    damped = (int(count) * float(raw_avg) + weight * prior) / (int(count) + weight)
    rounded = round(damped, 2)
    return {"score": rounded, "display": f"{rounded:.1f}"}


def get_ratings_map(profile_ids: list[int]) -> dict[int, dict]:
    """Batch-fetch Bayesian rating summaries for a list of profile IDs in 1 query."""
    if not profile_ids:
        return {}
    from sqlalchemy import func
    rows = (
        db.session.query(
            ProfileRating.rated_id,
            func.avg(ProfileRating.stars),
            func.count(ProfileRating.id),
        )
        .filter(ProfileRating.rated_id.in_(profile_ids))
        .group_by(ProfileRating.rated_id)
        .all()
    )
    by_id = {
        pid: compute_bayesian_rating(avg_val, cnt)
        for pid, avg_val, cnt in rows
    }
    return {
        pid: by_id.get(pid, {"score": None, "display": "New"})
        for pid in profile_ids
    }


class BlockedUser(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    blocker_id = db.Column(db.Integer, db.ForeignKey("profile.id"), nullable=False, index=True)
    blocked_id = db.Column(db.Integer, db.ForeignKey("profile.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=db.func.now())

    __table_args__ = (
        db.UniqueConstraint("blocker_id", "blocked_id", name="uq_blocker_blocked"),
    )


def get_blocked_ids_for(profile_id: int) -> set[int]:
    """Return all profile IDs blocked by OR blocking profile_id."""
    if not profile_id:
        return set()
    rows = BlockedUser.query.filter(
        db.or_(
            BlockedUser.blocker_id == profile_id,
            BlockedUser.blocked_id == profile_id,
        )
    ).all()
    ids = set()
    for r in rows:
        ids.add(r.blocked_id if r.blocker_id == profile_id else r.blocker_id)
    return ids


def is_blocked_between(id_a: int, id_b: int) -> bool:
    return (
        BlockedUser.query.filter(
            db.or_(
                db.and_(BlockedUser.blocker_id == id_a, BlockedUser.blocked_id == id_b),
                db.and_(BlockedUser.blocker_id == id_b, BlockedUser.blocked_id == id_a),
            )
        ).first()
        is not None
    )


