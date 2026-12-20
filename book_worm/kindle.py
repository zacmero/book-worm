"""Send ebooks to Kindle via SMTP."""

from email.message import EmailMessage
import mimetypes
from pathlib import Path
import smtplib


def send_to_kindle(
    file_path: Path,
    sender_email: str,
    kindle_email: str,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
) -> None:
    """Email an ebook attachment to a Kindle address using STARTTLS SMTP."""
    if not smtp_password:
        raise ValueError(
            "SMTP_PASSWORD is empty. Set it in .env (Microsoft App Password for Hotmail/Outlook)."
        )

    msg = EmailMessage()
    msg["From"] = sender_email
    msg["To"] = kindle_email
    msg["Subject"] = f"Kindle book: {file_path.stem}"
    msg.set_content(f"Sent by book-worm: {file_path.name}")

    ctype, _ = mimetypes.guess_type(file_path.name)
    maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
    msg.add_attachment(
        file_path.read_bytes(),
        maintype=maintype,
        subtype=subtype,
        filename=file_path.name,
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
