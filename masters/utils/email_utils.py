from django.core.mail import send_mail
from django.conf import settings

def send_email_notification(subject, message):
    try:
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [settings.EMAIL_HOST_USER],  # Отправляем самому себе
            fail_silently=False,
        )
        return True
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Ошибка отправки email: {e}")
        return False