import os

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config["SECRET_KEY"] = app.config.get("SECRET_KEY") or os.environ.get("SECRET_KEY") or "campus-sathi-dev-secret-key"

    app.config["SQLALCHEMY_BINDS"] = {
        "chat": "sqlite:///chat_history.db"
    }
    db.init_app(app)
    login_manager.init_app(app)

    from app.routes import main
    from app.auth import auth
    from app.profile import profile_bp
    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(profile_bp)
    from app.matches import matches_bp
    app.register_blueprint(matches_bp)
    from app.chat import chat_bp
    app.register_blueprint(chat_bp)

    with app.app_context():
        from app import models
        db.create_all()

    
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA cache_size=-64000;")
        cursor.execute("PRAGMA temp_store=MEMORY;")
        cursor.close()

    
    @app.template_global()
    def get_rating(profile_id):
        from flask import g
        from app.models import get_ratings_map
        cache = getattr(g, "_ratings_cache", None)
        if cache is None:
            cache = {}
            g._ratings_cache = cache
        if profile_id not in cache:
            cache.update(get_ratings_map([profile_id]))
        return cache.get(profile_id, {"score": None, "display": "New"})

    
    @app.template_global()
    def get_my_blocked_profiles():
        from flask_login import current_user
        if not getattr(current_user, "is_authenticated", False) or not getattr(current_user, "profile", None):
            return []
        from app.models import BlockedUser, Profile
        rows = BlockedUser.query.filter_by(blocker_id=current_user.profile.id).all()
        ids = [r.blocked_id for r in rows]
        return Profile.query.filter(Profile.id.in_(ids)).all() if ids else []

    return app
