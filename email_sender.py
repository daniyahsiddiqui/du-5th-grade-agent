import json
import os
import re
import smtplib
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'config.json')
ENV_PATH = os.path.join(os.path.dirname(__file__), '.env')


def _load_dotenv_if_present():
    if not os.path.exists(ENV_PATH):
        return
    try:
        with open(ENV_PATH, 'r', encoding='utf-8') as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith('#') or '=' not in s:
                    continue
                k, v = s.split('=', 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


def load_config():
    _load_dotenv_if_present()
    raw_port = (os.environ.get("SMTP_PORT") or "").strip()
    config = {
        "sender_email": os.environ.get("SENDER_EMAIL", ""),
        "sender_password": os.environ.get("SENDER_PASSWORD") or os.environ.get("GMAIL_APP_PASSWORD", ""),
        "recipient_email": os.environ.get("RECIPIENT_EMAIL", ""),
        "smtp_host": os.environ.get("SMTP_HOST") or "smtp.gmail.com",
        "smtp_port": int(raw_port) if raw_port.isdigit() else 587,
        "form_url": os.environ.get("SUBSCRIPTION_FORM_URL", ""),
    }

    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                file_config = json.load(f)
                for k, v in file_config.items():
                    if v and not config.get(k):
                        config[k] = v
        except Exception as e:
            print(f"[CONFIG WARNING] Could not read {CONFIG_PATH}: {e}")

    return config


def parse_recipients(recipient_input):
    if isinstance(recipient_input, list):
        return [r.strip() for r in recipient_input if isinstance(r, str) and r.strip()]
    if isinstance(recipient_input, str):
        return [r.strip() for r in recipient_input.split(",") if r.strip()]
    return []


def send_weekly_email(
    subject,
    html_content,
    text_content,
    recipient_override=None,
    attachment_path=None,
    inline_images=None,
):
    """
    Send an HTML + plain-text email with optional file attachments and optional CID inline images.
    - attachment_path: str | list[str | tuple[str, str]]  where tuple is (disk_path, attachment_filename)
    - inline_images: list[dict] with keys {'cid': str, 'path': str, 'filename': str}
    """
    cfg = load_config()
    sender = (cfg.get("sender_email") or "").strip()
    password = (cfg.get("sender_password") or "").strip()
    raw_recipient = recipient_override or cfg.get("recipient_email", "")
    recipients = parse_recipients(raw_recipient)
    smtp_host = cfg.get("smtp_host", "smtp.gmail.com")
    smtp_port = int(cfg.get("smtp_port", 587))

    if not sender or not password or not recipients:
        msg = (
            "[EMAIL DISPATCH] Email not sent because SMTP credentials or recipient email are not configured.\n"
            f"Sender: {'SET' if sender else 'MISSING'}, Password: {'SET' if password else 'MISSING'}, "
            f"Recipients: {len(recipients)} configured."
        )
        print(msg)
        return False, msg

    clean_html = re.sub(
        r'<button class="print-btn no-print"[^>]*>.*?</button>',
        '',
        html_content,
        flags=re.DOTALL,
    )

    recipients_str = ", ".join(recipients)
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = f"DU Homework Digest <{sender}>"
    msg["To"] = recipients_str

    alt_part = MIMEMultipart("alternative")
    alt_part.attach(MIMEText(text_content, "plain", "utf-8"))
    alt_part.attach(MIMEText(clean_html, "html", "utf-8"))

    if inline_images:
        related_part = MIMEMultipart("related")
        related_part.attach(alt_part)
        for img in inline_images:
            img_path = img.get("path")
            cid = img.get("cid")
            fname = img.get("filename") or (os.path.basename(img_path) if img_path else "dashboard.png")
            if img_path and cid and os.path.exists(img_path):
                with open(img_path, "rb") as f:
                    mime_img = MIMEImage(f.read(), _subtype="png", name=fname)
                    mime_img.add_header("Content-ID", f"<{cid}>")
                    mime_img.add_header("Content-Disposition", "inline", filename=fname)
                    related_part.attach(mime_img)
        msg.attach(related_part)
    else:
        msg.attach(alt_part)

    attachments = attachment_path if isinstance(attachment_path, list) else ([attachment_path] if attachment_path else [])
    for item in attachments:
        if isinstance(item, (tuple, list)) and len(item) == 2:
            att_path, custom_name = item
        else:
            att_path, custom_name = item, (os.path.basename(item) if item else "")
        if att_path and os.path.exists(att_path):
            try:
                with open(att_path, "rb") as f:
                    fname = custom_name or os.path.basename(att_path)
                    part = MIMEApplication(f.read(), Name=fname)
                    part['Content-Disposition'] = f'attachment; filename="{fname}"'
                    msg.attach(part)
                    print(f"[EMAIL DISPATCH] Attached '{fname}' for {recipients_str}.")
            except Exception as ea:
                print(f"[EMAIL WARNING] Could not attach file {att_path}: {ea}")

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
                server.login(sender, password)
                server.sendmail(sender, recipients, msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(sender, password)
                server.sendmail(sender, recipients, msg.as_string())

        success_msg = f"Email sent successfully to {recipients_str} via {smtp_host}:{smtp_port}!"
        print(f"[EMAIL SUCCESS] {success_msg}")
        return True, success_msg
    except Exception as e:
        err_msg = f"Failed to send email to {recipients_str}: {e}"
        print(f"[EMAIL ERROR] {err_msg}")
        return False, err_msg
