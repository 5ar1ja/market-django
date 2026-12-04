import logging

from celery import shared_task
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.utils import timezone

from apps.reviews.constants import (
    MODERATION_TIMEOUT,
    NEW_REVIEW_MESSAGE,
    NEW_REVIEW_SUBJECT,
    OVERDUE_REVIEW_LINE,
    OVERDUE_REVIEWS_MESSAGE,
    OVERDUE_REVIEWS_SUBJECT,
)
from apps.reviews.models import Review

logger = logging.getLogger(__name__)


def get_admin_emails():
    admins = get_user_model().objects.filter(is_staff=True, is_active=True)
    return list(admins.exclude(email="").values_list("email", flat=True))


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def notify_admins_about_new_review(review_id):
    review = (
        Review.objects.select_related("user", "product")
        .filter(pk=review_id)
        .first()
    )
    recipients = get_admin_emails()
    if review is None or not recipients:
        return 0
    send_mail(
        subject=NEW_REVIEW_SUBJECT.format(product=review.product),
        message=NEW_REVIEW_MESSAGE.format(
            author=review.user,
            product=review.product,
            rating=review.rating,
            comment=review.comment,
            review_id=review.pk,
        ),
        from_email=None,
        recipient_list=recipients,
    )
    return len(recipients)


@shared_task
def find_overdue_reviews():
    deadline = timezone.now() - MODERATION_TIMEOUT
    reviews = list(
        Review.objects.filter(is_approved=False, created_at__lte=deadline)
        .select_related("user", "product")
        .order_by("created_at", "id")
    )
    if not reviews:
        return []
    logger.warning("%d review(s) wait for moderation too long", len(reviews))
    recipients = get_admin_emails()
    if recipients:
        lines = "\n".join(
            OVERDUE_REVIEW_LINE.format(
                review_id=review.pk,
                product=review.product,
                author=review.user,
                created=review.created_at,
            )
            for review in reviews
        )
        send_mail(
            subject=OVERDUE_REVIEWS_SUBJECT.format(count=len(reviews)),
            message=OVERDUE_REVIEWS_MESSAGE.format(
                hours=int(MODERATION_TIMEOUT.total_seconds() // 3600),
                lines=lines,
            ),
            from_email=None,
            recipient_list=recipients,
        )
    return [review.pk for review in reviews]
