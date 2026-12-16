import logging
from email.message import EmailMessage
from smtplib import SMTP, SMTP_SSL, SMTPException
from ssl import create_default_context

from ..content import CLINIC

log = logging.getLogger(__name__)

def notify_clinic(settings):
    if settings.demo_mode or not all((settings.smtp_host, settings.smtp_from, settings.smtp_to)):
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = settings.smtp_to
    message["Subject"] = f'New {CLINIC["brand"]} appointment request'
    message.set_content("A new request is available. Sign into the clinic dashboard to review it.\n"
                        f"{settings.origin}/admin")
    context = create_default_context()
    try:
        if settings.smtp_implicit_tls:
            connection = SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10, context=context)
        else:
            connection = SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
        with connection as smtp:
            if not settings.smtp_implicit_tls:
                smtp.starttls(context=context)
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, SMTPException, ValueError):
        log.warning("Clinic SMTP notification could not be delivered.")
