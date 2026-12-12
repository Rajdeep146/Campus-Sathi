import requests
from flask import current_app


def send_otp_email(to_email, code):
    """
    Send the 6-digit verification code to any email address via Brevo's HTTPS API.
    Returns (True, None) if sent, or (False, error_reason) if it failed.
    """
    api_key = (current_app.config.get("BREVO_API_KEY") or "").strip()
    sender_email = (current_app.config.get("MAIL_FROM") or "").strip()

    if not api_key or not sender_email:
        reason = "BREVO_API_KEY or MAIL_FROM is missing in .env / Config"
        print(f"[Mailer Error] {reason}")
        return False, reason

    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 440px; margin: 24px auto; padding: 28px; border: 1px solid #E6E2DA; border-radius: 14px; background: #FAF9F6; color: #1B1A19;">
      <h2 style="margin: 0 0 8px; font-size: 22px; font-weight: 600;">Verify your email</h2>
      <p style="margin: 0 0 20px; font-size: 14px; color: #66625D;">
        Enter the 6-digit code below to finish setting up your anonymous profile on Campus Sathi:
      </p>
      <div style="background: #FFFFFF; border: 1px solid #E6E2DA; border-radius: 10px; padding: 16px; text-align: center; font-size: 30px; font-weight: 700; letter-spacing: 8px; color: #D95D39;">
        {code}
      </div>
      <p style="margin: 20px 0 0; font-size: 12px; color: #66625D;">
        This code expires in 10 minutes. Never share it with anyone.
      </p>
    </div>
    """

    try:
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={
                "sender": {"name": "Campus Sathi", "email": sender_email},
                "to": [{"email": to_email}],
                "subject": f"{code} is your Campus Sathi verification code",
                "htmlContent": html_body,
            },
            timeout=10,
        )

        if response.status_code in (200, 201, 202):
            return True, None

        reason = f"Brevo API ({response.status_code}): {response.text}"
        print(f"[Mailer Error] {reason}")
        return False, reason

    except Exception as err:
        reason = f"Request failed: {err}"
        print(f"[Mailer Error] {reason}")
        return False, reason

def send_login_alert_email(to_email, username=None, ip_address=None, user_agent=None):
    """
    Send a login notification email to the user via Brevo's HTTPS API.
    Returns (True, None) if sent, or (False, error_reason) if it failed.
    """
    from datetime import datetime, timezone, timedelta

    api_key = (current_app.config.get("BREVO_API_KEY") or "").strip()
    sender_email = (current_app.config.get("MAIL_FROM") or "").strip()

    if not api_key or not sender_email:
        reason = "BREVO_API_KEY or MAIL_FROM is missing in .env / Config"
        print(f"[Mailer Error] {reason}")
        return False, reason

    ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    time_str = ist_now.strftime("%d %b %Y, %I:%M %p IST")
    alias_display = username or "your Campus Sathi profile"
    ip_display = ip_address or "Unknown"
    device_display = (user_agent or "Unknown browser/device")[:120]

    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 460px; margin: 24px auto; padding: 28px; border: 1px solid #E6E2DA; border-radius: 14px; background: #FAF9F6; color: #1B1A19;">
      <h2 style="margin: 0 0 8px; font-size: 21px; font-weight: 600;">New sign-in to Campus Sathi</h2>
      <p style="margin: 0 0 18px; font-size: 14px; color: #66625D; line-height: 1.5;">
        We noticed a login to <strong>{alias_display}</strong> on Campus Sathi.
      </p>
      <div style="background: #FFFFFF; border: 1px solid #E6E2DA; border-radius: 10px; padding: 14px 16px; font-size: 13.5px; line-height: 1.65;">
        <div><strong>Time:</strong> {time_str}</div>
        <div><strong>IP Address:</strong> {ip_display}</div>
        <div><strong>Device:</strong> {device_display}</div>
      </div>
      <p style="margin: 18px 0 0; font-size: 12px; color: #66625D; line-height: 1.5;">
        If this was you, no action is needed. If you didn't sign in, change your password right away.
      </p>
    </div>
    """

    try:
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={
                "sender": {"name": "Campus Sathi", "email": sender_email},
                "to": [{"email": to_email}],
                "subject": "New login alert for your Campus Sathi account",
                "htmlContent": html_body,
            },
            timeout=10,
        )

        if response.status_code in (200, 201, 202):
            return True, None

        reason = f"Brevo API ({response.status_code}): {response.text}"
        print(f"[Mailer Error] {reason}")
        return False, reason

    except Exception as err:
        reason = f"Request failed: {err}"
        print(f"[Mailer Error] {reason}")
        return False, reason
