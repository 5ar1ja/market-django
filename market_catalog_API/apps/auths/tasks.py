from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import translation
from django.utils.translation import gettext as _

from apps.auths.models import CustomUser
from apps.auths.otp_store import cleanup_expired_otp_entries


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_password_changed_email(user_id: int) -> bool:
    user = (
        CustomUser.objects.filter(pk=user_id)
        .only("email", "first_name", "preferred_language")
        .first()
    )
    if user is None:
        return False

    name = user.first_name or "there"
    with translation.override(user.preferred_language):
        send_mail(
            subject=_("Your password was changed"),
            message=_(
                "Hi {name},\n\n"
                "The password for your account was changed. "
                "If you did not make this change, please contact support."
            ).format(name=name),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
        )
    return True


@shared_task(
    name="apps.auths.cleanup_expired_otps",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def cleanup_expired_otps() -> int:
    return cleanup_expired_otp_entries()
