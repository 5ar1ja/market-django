from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.products.models import Category, Product
from apps.reviews.constants import MODERATION_TIMEOUT
from apps.reviews.models import Review
from apps.reviews.tasks import (
    find_overdue_reviews,
    notify_admins_about_new_review,
)


class ReviewTaskFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("alice@example.test", "pass")
        cls.admin = User.objects.create_user(
            "admin@example.test", "pass", is_staff=True
        )
        User.objects.create_user(
            "former@example.test", "pass", is_staff=True, is_active=False
        )
        category = Category.objects.create(title="Books", slug="books")
        cls.book = Product.objects.create(
            category=category, title="Django book", slug="django-book",
            sku="BOOK-1", description="A test product", price="25.00",
        )

    def make_review(self, age=timedelta(0), **overrides):
        review = Review.objects.create(**{
            "user": self.alice, "product": self.book, "rating": 4,
            "comment": "Useful examples.", "is_approved": False, **overrides,
        })
        Review.objects.filter(pk=review.pk).update(
            created_at=timezone.now() - age
        )
        return review


class NotifyAdminsTaskTests(ReviewTaskFixture):
    def test_active_staff_receive_email_about_new_review(self):
        review = self.make_review()
        sent = notify_admins_about_new_review(review.pk)
        self.assertEqual(sent, 1)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["admin@example.test"])
        self.assertEqual(email.subject, "New review for Django book")
        self.assertIn("alice@example.test rated Django book 4/5", email.body)
        self.assertIn(f"Review #{review.pk}", email.body)

    def test_deleted_review_sends_nothing(self):
        self.assertEqual(notify_admins_about_new_review(999), 0)
        self.assertEqual(mail.outbox, [])

    def test_no_admins_sends_nothing(self):
        review = self.make_review()
        get_user_model().objects.filter(is_staff=True).delete()
        self.assertEqual(notify_admins_about_new_review(review.pk), 0)
        self.assertEqual(mail.outbox, [])


class FindOverdueReviewsTaskTests(ReviewTaskFixture):
    def test_only_old_pending_reviews_are_reported(self):
        bob = get_user_model().objects.create_user("bob@example.test", "x")
        carol = get_user_model().objects.create_user("carol@example.test", "x")
        overdue = self.make_review(age=MODERATION_TIMEOUT + timedelta(hours=1))
        self.make_review(user=bob, age=timedelta(hours=1))
        self.make_review(
            user=carol, age=timedelta(days=3), is_approved=True
        )
        self.assertEqual(find_overdue_reviews(), [overdue.pk])
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["admin@example.test"])
        self.assertEqual(email.subject, "1 review(s) waiting for moderation")
        self.assertIn(f"#{overdue.pk} Django book by alice", email.body)

    def test_nothing_overdue_sends_nothing(self):
        self.make_review(age=timedelta(hours=1))
        self.assertEqual(find_overdue_reviews(), [])
        self.assertEqual(mail.outbox, [])

    def test_task_runs_every_day_by_beat(self):
        entry = settings.CELERY_BEAT_SCHEDULE["find-overdue-reviews"]
        self.assertEqual(entry["task"], find_overdue_reviews.name)


class ReviewCreateQueuesNotificationTests(APITestCase):
    def setUp(self):
        self.alice = get_user_model().objects.create_user(
            "alice@example.test", "pass"
        )
        category = Category.objects.create(title="Books", slug="books")
        self.book = Product.objects.create(
            category=category, title="Django book", slug="django-book",
            sku="BOOK-1", description="A test product", price="25.00",
        )

    @patch("apps.reviews.views.notify_admins_about_new_review.delay")
    def test_new_review_is_pending_and_queues_notification(self, delay):
        self.client.force_authenticate(self.alice)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("review-list"),
                {"product": self.book.pk, "rating": 5, "comment": "Great."},
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["is_approved"])
        delay.assert_called_once_with(response.data["id"])

    @patch("apps.reviews.views.notify_admins_about_new_review.delay")
    def test_invalid_review_queues_nothing(self, delay):
        self.client.force_authenticate(self.alice)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("review-list"), {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        delay.assert_not_called()
