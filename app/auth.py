import re
import secrets
import hashlib
import hmac
from datetime import datetime, timedelta

import bcrypt
from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, session)
from flask_login import login_user, logout_user, login_required

from app import db
from app.models import Account, Profile
from app.mailer import send_otp_email, send_login_alert_email

auth = Blueprint("auth", __name__)

OTP_MINUTES = 10
MAX_ATTEMPTS = 5
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_otp(code):
    return hashlib.sha256(code.encode()).hexdigest()


def issue_otp(account):
    """Create a 6-digit code, store only its hash, and email it."""
    code = f"{secrets.randbelow(10**6):06d}"
    account.otp_hash = hash_otp(code)
    account.otp_expires = datetime.utcnow() + timedelta(minutes=OTP_MINUTES)
    account.otp_attempts = 0
    db.session.commit()

    sent, error_msg = send_otp_email(account.email, code)
    if sent:
        flash(f"We sent a 6-digit verification code to {account.email}.")
    else:
        print(f"\n=== OTP for {account.email}: {code} ===")
        print(f"=== Mailer fallback reason: {error_msg} ===\n")
        flash(f"Email delivery unavailable ({error_msg}). Use verification code: {code}")


@auth.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not EMAIL_REGEX.match(email):
            flash("Please enter a valid email address.")
            return render_template("register.html")

        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return render_template("register.html")

        if password != confirm:
            flash("Passwords do not match.")
            return render_template("register.html")

        account = Account.query.filter_by(email=email).first()
        if account and account.is_verified:
            flash("This email is already registered. Please log in.")
            return redirect(url_for("auth.login"))

        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
        if account:
            account.password_hash = pw_hash
        else:
            account = Account(email=email, password_hash=pw_hash)
            db.session.add(account)
            db.session.commit()

        issue_otp(account)
        session["pending_email"] = email
        return redirect(url_for("auth.verify"))

    return render_template("register.html")


@auth.route("/verify", methods=["GET", "POST"])
def verify():
    email = (session.get("pending_email") or request.form.get("email") or request.args.get("email") or "").strip().lower()
    if email:
        session["pending_email"] = email
    account = Account.query.filter_by(email=email).first() if email else None
    if not account:
        flash("Verification session expired. Please register or log in again.")
        return redirect(url_for("auth.register"))

    if request.method == "POST":
        code = re.sub(r"\D", "", request.form.get("code", ""))

        if account.otp_attempts >= MAX_ATTEMPTS:
            flash("Too many wrong attempts. Please register again for a new code.")
            return render_template("verify.html", email=email)
        if not account.otp_expires or datetime.utcnow() > account.otp_expires:
            flash("That code has expired. Click 'Resend code'.")
            return render_template("verify.html", email=email)

        if hmac.compare_digest(hash_otp(code), account.otp_hash or ""):
            account.is_verified = True
            account.otp_hash = None
            account.otp_expires = None
            if not account.profile:
                db.session.add(Profile(account_id=account.id))
            db.session.commit()
            session.pop("pending_email", None)
            login_user(account)
            flash("Verified! Welcome to Campus Sathi.")
            return redirect(url_for("main.explore"))

        account.otp_attempts += 1
        db.session.commit()
        flash("Wrong code. Try again.")

    return render_template("verify.html", email=email)


@auth.route("/resend", methods=["POST"])
def resend():
    email = (session.get("pending_email") or request.form.get("email") or "").strip().lower()
    if email:
        session["pending_email"] = email
    account = Account.query.filter_by(email=email).first() if email else None
    if account and not account.is_verified:
        issue_otp(account)
    return redirect(url_for("auth.verify"))


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        account = Account.query.filter_by(email=email).first()

        pw_hash = account.password_hash if account else None
        if isinstance(pw_hash, str):
            pw_hash = pw_hash.encode("utf-8")

        ok = bool(account and pw_hash and bcrypt.checkpw(password.encode("utf-8"), pw_hash))
        if not ok:
            flash("Wrong email or password.")
            return render_template("login.html")

        if account.is_banned:
            flash("This account has been suspended.")
            return render_template("login.html")

        if not account.is_verified:
            session["pending_email"] = email
            issue_otp(account)
            flash("Please verify your email first.")
            return redirect(url_for("auth.verify"))

        if not account.profile:
            db.session.add(Profile(account_id=account.id))
            db.session.commit()

        login_user(account)
        try:
            client_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
            if "," in client_ip:
                client_ip = client_ip.split(",")[0].strip()
            send_login_alert_email(
                account.email,
                username=account.profile.username if account.profile else None,
                ip_address=client_ip,
                user_agent=request.headers.get("User-Agent", ""),
            )
        except Exception as exc:
            print(f"[Login Alert Error] {exc}")
        return redirect(url_for("main.explore"))

    return render_template("login.html")


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))