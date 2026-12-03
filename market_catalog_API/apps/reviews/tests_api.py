from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIRequestFactory, APITestCase

from apps.products.models import Category, Product
from apps.reviews.models import Review
from apps.reviews.permissions import IsReviewAuthorOrReadOnly


class ReviewAPIFixture(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("alice@example.test", "pass")
        cls.bob = User.objects.create_user("bob@example.test", "pass")
        cls.admin = User.objects.create_user(
            "admin@example.test", "pass", is_staff=True
        )
        category = Category.objects.create(title="Books", slug="books")
        cls.book = Product.objects.create(
            category=category, title="Django book", slug="django-book",
            sku="BOOK-1", description="A test product", price="25.00",
        )
        cls.other_book = Product.objects.create(
            category=category, title="Python book", slug="python-book",
            sku="BOOK-2", description="Another test product", price="20.00",
        )
        cls.review = Review.objects.create(
            user=cls.alice, product=cls.book, rating=4, comment="Good."
        )
        cls.hidden = Review.objects.create(
            user=cls.bob, product=cls.book, rating=1, comment="Spam.",
            is_approved=False,
        )

    def list_url(self):
        return reverse("review-list")

    def detail_url(self, review):
        return reverse("review-detail", args=[review.pk])

    def ids(self, response):
        return [item["id"] for item in response.data]


class ReviewReadTests(ReviewAPIFixture):
    def test_anonymous_user_sees_only_approved_reviews(self):
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.ids(response), [self.review.pk])

    def test_author_also_sees_own_hidden_review(self):
        self.client.force_authenticate(self.bob)
        response = self.client.get(self.list_url())
        self.assertCountEqual(
            self.ids(response), [self.review.pk, self.hidden.pk]
        )

    def test_staff_sees_every_review(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.list_url())
        self.assertCountEqual(
            self.ids(response), [self.review.pk, self.hidden.pk]
        )

    def test_hidden_review_is_not_found_for_other_users(self):
        self.client.force_authenticate(self.alice)
        response = self.client.get(self.detail_url(self.hidden))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_user_can_retrieve_approved_review(self):
        response = self.client.get(self.detail_url(self.review))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["author"], "alice@example.test")
        self.assertEqual(response.data["product"], self.book.pk)
        self.assertNotIn("user", response.data)

    def test_list_can_be_filtered_by_product(self):
        Review.objects.create(
            user=self.bob, product=self.other_book, rating=5, comment="Nice."
        )
        response = self.client.get(
            self.list_url(), {"product": self.other_book.pk}
        )
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["product"], self.other_book.pk)

    def test_invalid_product_filter_is_rejected(self):
        response = self.client.get(self.list_url(), {"product": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_numeric_id_is_not_found(self):
        response = self.client.get(self.list_url() + "/abc")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ReviewCreateTests(ReviewAPIFixture):
    def test_anonymous_user_cannot_create_review(self):
        response = self.client.post(
            self.list_url(),
            {"product": self.other_book.pk, "rating": 5, "comment": "Hi."},
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(Review.objects.count(), 2)

    def test_authenticated_user_creates_review_as_themselves(self):
        self.client.force_authenticate(self.alice)
        response = self.client.post(
            self.list_url(),
            {
                "product": self.other_book.pk,
                "rating": 5,
                "comment": "Great.",
                "user": self.bob.pk,
                "is_approved": False,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        review = Review.objects.get(pk=response.data["id"])
        self.assertEqual(review.user, self.alice)
        self.assertTrue(review.is_approved)
        self.assertEqual(response.data["author"], "alice@example.test")

    def test_user_cannot_review_same_product_twice(self):
        self.client.force_authenticate(self.alice)
        response = self.client.post(
            self.list_url(),
            {"product": self.book.pk, "rating": 3, "comment": "Again."},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["non_field_errors"],
            ["You have already reviewed this product."],
        )

    def test_rating_must_be_between_one_and_five(self):
        self.client.force_authenticate(self.alice)
        for rating in (0, 6):
            with self.subTest(rating=rating):
                response = self.client.post(
                    self.list_url(),
                    {
                        "product": self.other_book.pk,
                        "rating": rating,
                        "comment": "Bad rating.",
                    },
                )
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
                self.assertIn("rating", response.data)

    def test_required_fields_are_validated(self):
        self.client.force_authenticate(self.alice)
        response = self.client.post(self.list_url(), {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            set(response.data), {"product", "rating", "comment"}
        )


class ReviewUpdateTests(ReviewAPIFixture):
    def test_author_can_replace_review(self):
        self.client.force_authenticate(self.alice)
        response = self.client.put(
            self.detail_url(self.review),
            {"product": self.book.pk, "rating": 5, "comment": "Even better."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 5)
        self.assertEqual(self.review.comment, "Even better.")

    def test_author_can_partially_update_review(self):
        self.client.force_authenticate(self.alice)
        response = self.client.patch(
            self.detail_url(self.review), {"rating": 2}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 2)
        self.assertEqual(self.review.comment, "Good.")

    def test_author_cannot_move_review_to_another_product(self):
        self.client.force_authenticate(self.alice)
        response = self.client.patch(
            self.detail_url(self.review), {"product": self.other_book.pk}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("product", response.data)

    def test_other_user_cannot_update_review(self):
        self.client.force_authenticate(self.bob)
        response = self.client.patch(
            self.detail_url(self.review), {"rating": 1}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 4)

    def test_staff_cannot_rewrite_someone_elses_review(self):
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            self.detail_url(self.review), {"comment": "Changed."}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_user_cannot_update_review(self):
        response = self.client.patch(
            self.detail_url(self.review), {"rating": 1}
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class ReviewDeleteTests(ReviewAPIFixture):
    def test_author_can_delete_review(self):
        self.client.force_authenticate(self.alice)
        response = self.client.delete(self.detail_url(self.review))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Review.objects.filter(pk=self.review.pk).exists())

    def test_other_user_cannot_delete_review(self):
        self.client.force_authenticate(self.bob)
        response = self.client.delete(self.detail_url(self.review))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Review.objects.filter(pk=self.review.pk).exists())

    def test_staff_can_delete_any_review(self):
        self.client.force_authenticate(self.admin)
        response = self.client.delete(self.detail_url(self.hidden))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Review.objects.filter(pk=self.hidden.pk).exists())


class ReviewPermissionTests(ReviewAPIFixture):
    def setUp(self):
        self.permission = IsReviewAuthorOrReadOnly()
        self.factory = APIRequestFactory()

    def make_request(self, method, user):
        request = getattr(self.factory, method)("/")
        request.user = user
        return request

    def test_has_permission(self):
        cases = [
            ("get", AnonymousUser(), True),
            ("post", AnonymousUser(), False),
            ("post", self.alice, True),
            ("delete", self.bob, True),
        ]
        for method, user, expected in cases:
            with self.subTest(method=method, user=user):
                request = self.make_request(method, user)
                self.assertIs(
                    self.permission.has_permission(request, None), expected
                )

    def test_has_object_permission(self):
        cases = [
            ("get", self.bob, True),
            ("patch", self.alice, True),
            ("patch", self.bob, False),
            ("patch", self.admin, False),
            ("delete", self.alice, True),
            ("delete", self.bob, False),
            ("delete", self.admin, True),
        ]
        for method, user, expected in cases:
            with self.subTest(method=method, user=user):
                request = self.make_request(method, user)
                self.assertIs(
                    self.permission.has_object_permission(
                        request, None, self.review
                    ),
                    expected,
                )
