from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.auths import otp_store
from apps.auths.serializers import UserBaseSerializer
from apps.auths.tasks import cleanup_expired_otps, send_password_changed_email


User = get_user_model()

LOCMEM_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}


class CustomUserModelTests(TestCase):
    def test_create_user_normalizes_full_email_to_lowercase(self):
        user = User.objects.create_user(
            email="Alice.Smith@Example.COM",
            password="StrongPassword123!",
        )
        self.assertEqual(user.email, "alice.smith@example.com")
        self.assertTrue(user.check_password("StrongPassword123!"))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email="", password="StrongPassword123!")

    def test_create_superuser_sets_flags(self):
        admin = User.objects.create_superuser(
            email="Admin@Example.COM",
            password="StrongPassword123!",
        )
        self.assertEqual(admin.email, "admin@example.com")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)

    def test_create_superuser_rejects_false_staff_or_superuser(self):
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@example.com",
                password="StrongPassword123!",
                is_staff=False,
            )
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@example.com",
                password="StrongPassword123!",
                is_superuser=False,
            )


class UserSerializerTests(TestCase):
    def test_user_base_serializer_instantiates_without_typing_all_bug(self):
        user = User.objects.create_user(
            email="base@example.com",
            password="StrongPassword123!",
        )
        serializer = UserBaseSerializer(user)
        data = serializer.data
        self.assertEqual(data["email"], "base@example.com")
        self.assertNotIn("password", data)


@override_settings(CACHES=LOCMEM_CACHES)
class UserAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.password = "StrongPass987!"
        self.user = User.objects.create_user(
            email="alice@example.com",
            password=self.password,
            first_name="Alice",
            last_name="Walker",
            phone_number="+77001112233",
            preferred_language="ru",
        )
        self.other = User.objects.create_user(
            email="bob@example.com",
            password=self.password,
            first_name="Bob",
            last_name="Miller",
        )
        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            password=self.password,
        )

    def _auth_jwt(self, user):
        response = self.client.post(
            reverse("user-login"),
            {"email": user.email, "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {response.data['access']}"
        )

    def test_register_and_login_with_mixed_case_email(self):
        response = self.client.post(
            reverse("user-list"),
            {
                "email": "NewUser@Example.COM",
                "password": "ComplexPassword789!",
                "first_name": "New",
                "last_name": "User",
                "preferred_language": "kk",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], "newuser@example.com")

        login_response = self.client.post(
            reverse("user-login"),
            {
                "email": "NEWUSER@example.com",
                "password": "ComplexPassword789!",
            },
            format="json",
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        self.assertIn("access", login_response.data)

    def test_register_rejects_duplicate_email_case_insensitively(self):
        response = self.client.post(
            reverse("user-list"),
            {
                "email": "ALICE@Example.com",
                "password": "ComplexPassword789!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_register_rejects_weak_password(self):
        response = self.client.post(
            reverse("user-list"),
            {
                "email": "weak@example.com",
                "password": "123",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_login_rejects_invalid_credentials(self):
        response = self.client.post(
            reverse("user-login"),
            {"email": "alice@example.com", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_rejects_inactive_user(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        response = self.client.post(
            reverse("user-login"),
            {"email": self.user.email, "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_requires_authentication_and_returns_profile(self):
        unauth = self.client.get(reverse("user-me"))
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self._auth_jwt(self.user)
        response = self.client.get(reverse("user-me"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "alice@example.com")
        self.assertEqual(response.data["preferred_language"], "ru")

    def test_list_requires_admin(self):
        unauth = self.client.get(reverse("user-list"))
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self._auth_jwt(self.user)
        non_admin = self.client.get(reverse("user-list"))
        self.assertEqual(non_admin.status_code, status.HTTP_403_FORBIDDEN)

        self._auth_jwt(self.admin)
        admin_resp = self.client.get(reverse("user-list"))
        self.assertEqual(admin_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(admin_resp.data), 3)

    def test_details_and_retrieve_owner_only(self):
        self._auth_jwt(self.user)

        own_details = self.client.get(
            reverse("user-details", args=[self.user.pk])
        )
        self.assertEqual(own_details.status_code, status.HTTP_200_OK)
        self.assertEqual(own_details.data["email"], "alice@example.com")

        own_retrieve = self.client.get(
            reverse("user-detail", args=[self.user.pk])
        )
        self.assertEqual(own_retrieve.status_code, status.HTTP_200_OK)
        self.assertEqual(own_retrieve.data["email"], "alice@example.com")

        other_details = self.client.get(
            reverse("user-details", args=[self.other.pk])
        )
        self.assertEqual(other_details.status_code, status.HTTP_403_FORBIDDEN)

        other_retrieve = self.client.get(
            reverse("user-detail", args=[self.other.pk])
        )
        self.assertEqual(other_retrieve.status_code, status.HTTP_403_FORBIDDEN)

    def test_non_numeric_user_id_returns_404(self):
        self._auth_jwt(self.user)
        resp_details = self.client.get("/api/v1/users/abc/details")
        self.assertEqual(resp_details.status_code, status.HTTP_404_NOT_FOUND)
        resp_detail = self.client.get("/api/v1/users/abc")
        self.assertEqual(resp_detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_partial_update_and_update_owner_only(self):
        self._auth_jwt(self.user)

        forbidden = self.client.patch(
            reverse("user-detail", args=[self.other.pk]),
            {"first_name": "Hacked"},
            format="json",
        )
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        with patch("apps.auths.views._schedule_password_changed_email") as mock_sched:
            patch_resp = self.client.patch(
                reverse("user-detail", args=[self.user.pk]),
                {
                    "email": "Alice.Updated@Example.COM",
                    "first_name": "Alicia",
                    "preferred_language": "kk",
                },
                format="json",
            )
            self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
            mock_sched.assert_not_called()

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "alice.updated@example.com")
        self.assertEqual(self.user.first_name, "Alicia")
        self.assertEqual(self.user.preferred_language, "kk")

        with patch("apps.auths.views._schedule_password_changed_email") as mock_sched:
            put_resp = self.client.put(
                reverse("user-detail", args=[self.user.pk]),
                {
                    "email": "alice.updated@example.com",
                    "password": "AnotherStrongPassword999!",
                    "first_name": "Alice",
                    "last_name": "Walker",
                },
                format="json",
            )
            self.assertEqual(put_resp.status_code, status.HTTP_200_OK)
            mock_sched.assert_called_once_with(self.user.pk)

        dup_email_resp = self.client.patch(
            reverse("user-detail", args=[self.user.pk]),
            {"email": "BOB@Example.com"},
            format="json",
        )
        self.assertEqual(dup_email_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", dup_email_resp.data)

        weak_pw_resp = self.client.patch(
            reverse("user-detail", args=[self.user.pk]),
            {"password": "123"},
            format="json",
        )
        self.assertEqual(weak_pw_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", weak_pw_resp.data)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("AnotherStrongPassword999!"))

    def test_update_password_schedules_celery_task_on_commit(self):
        self._auth_jwt(self.user)
        with patch("apps.auths.views.send_password_changed_email.apply_async") as mock_async:
            with self.captureOnCommitCallbacks(execute=True):
                ok_resp = self.client.put(
                    reverse("user-update-password"),
                    {
                        "old_password": self.password,
                        "new_password": "NewStrongPassword456!",
                    },
                    format="json",
                )
            self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
            mock_async.assert_called_once_with(args=[self.user.pk], countdown=10)

    def test_update_password_endpoint(self):
        self._auth_jwt(self.user)

        wrong_old = self.client.put(
            reverse("user-update-password"),
            {
                "old_password": "WrongPassword123!",
                "new_password": "NewStrongPassword456!",
            },
            format="json",
        )
        self.assertEqual(wrong_old.status_code, status.HTTP_400_BAD_REQUEST)

        weak_new = self.client.put(
            reverse("user-update-password"),
            {
                "old_password": self.password,
                "new_password": "123",
            },
            format="json",
        )
        self.assertEqual(weak_new.status_code, status.HTTP_400_BAD_REQUEST)

        with patch("apps.auths.views._schedule_password_changed_email") as mock_sched:
            ok_resp = self.client.put(
                reverse("user-update-password"),
                {
                    "old_password": self.password,
                    "new_password": "NewStrongPassword456!",
                },
                format="json",
            )
            self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
            mock_sched.assert_called_once_with(self.user.pk)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPassword456!"))

    def test_delete_action_owner_only(self):
        self._auth_jwt(self.user)

        other_delete = self.client.delete(
            reverse("user-delete", args=[self.other.pk])
        )
        self.assertEqual(other_delete.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(pk=self.other.pk).exists())

        own_delete = self.client.delete(
            reverse("user-delete", args=[self.user.pk])
        )
        self.assertEqual(own_delete.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())

    def test_destroy_endpoint_admin_only(self):
        self._auth_jwt(self.user)
        non_admin = self.client.delete(
            reverse("user-detail", args=[self.other.pk])
        )
        self.assertEqual(non_admin.status_code, status.HTTP_403_FORBIDDEN)

        self._auth_jwt(self.admin)
        admin_del = self.client.delete(
            reverse("user-detail", args=[self.other.pk])
        )
        self.assertEqual(admin_del.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=self.other.pk).exists())


@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class AuthsTasksAndSignalsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="notify@example.com",
            password="StrongPassword123!",
            first_name="Damir",
            preferred_language="en",
        )

    def test_send_password_changed_email_formats_name(self):
        result = send_password_changed_email(self.user.pk)
        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["notify@example.com"])
        self.assertEqual(email.subject, "Your password was changed")
        self.assertIn("Hi Damir,", email.body)
        self.assertNotIn("{name}", email.body)

    def test_send_password_changed_email_falls_back_when_no_first_name(self):
        self.user.first_name = ""
        self.user.save(update_fields=["first_name"])
        result = send_password_changed_email(self.user.pk)
        self.assertTrue(result)
        self.assertIn("Hi there,", mail.outbox[0].body)

    def test_send_password_changed_email_missing_user_returns_false(self):
        self.assertFalse(send_password_changed_email(999999))
        self.assertEqual(len(mail.outbox), 0)

    def test_language_signals_update_and_clear_cache(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.user.preferred_language = "kk"
            self.user.save()

        self.assertEqual(cache.get(f"market:user-language:{self.user.pk}"), "kk")

        user_pk = self.user.pk
        with self.captureOnCommitCallbacks(execute=True):
            self.user.delete()

        self.assertIsNone(cache.get(f"market:user-language:{user_pk}"))


class OTPStoreTests(TestCase):
    def test_store_otp_rejects_non_positive_ttl(self):
        with self.assertRaises(ValueError):
            otp_store.store_otp("user@example.com", "123456", ttl_seconds=0)
        with self.assertRaises(ValueError):
            otp_store.store_otp("user@example.com", "123456", ttl_seconds=-5)

    def test_store_verify_delete_and_cleanup_otp(self):
        storage = {}
        expiry_index = {}

        class FakePipeline:
            def __init__(self, client):
                self.client = client
                self.ops = []
                self.watching = None

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def watch(self, key):
                self.watching = key

            def unwatch(self):
                self.watching = None

            def get(self, key):
                return storage.get(key)

            def multi(self):
                self.ops = []

            def set(self, key, val, ex=None):
                self.ops.append(("set", key, val))

            def zadd(self, idx, mapping):
                self.ops.append(("zadd", mapping))

            def delete(self, key):
                self.ops.append(("delete", key))

            def zrem(self, idx, key):
                self.ops.append(("zrem", key))

            def execute(self):
                for op in self.ops:
                    if op[0] == "set":
                        storage[op[1]] = op[2]
                    elif op[0] == "zadd":
                        expiry_index.update(op[1])
                    elif op[0] == "delete":
                        storage.pop(op[1], None)
                    elif op[0] == "zrem":
                        expiry_index.pop(op[1], None)
                self.ops = []

        fake_client = MagicMock()
        fake_client.pipeline.side_effect = lambda transaction=True: FakePipeline(fake_client)
        fake_client.eval.side_effect = lambda script, numkeys, idx, now: sum(
            1
            for k, exp in list(expiry_index.items())
            if exp <= now and (storage.pop(k, None) is not None or True) and expiry_index.pop(k, None) is not None
        )

        with patch("apps.auths.otp_store._redis_client", return_value=fake_client):
            otp_store.store_otp("alice@example.com", "654321", ttl_seconds=60)
            self.assertFalse(otp_store.verify_otp("alice@example.com", "000000"))
            self.assertTrue(otp_store.verify_otp("alice@example.com", "654321"))
            # Replay must fail after successful verification
            self.assertFalse(otp_store.verify_otp("alice@example.com", "654321"))

            otp_store.store_otp("bob@example.com", "111222", ttl_seconds=60)
            otp_store.delete_otp("bob@example.com")
            self.assertFalse(otp_store.verify_otp("bob@example.com", "111222"))

            with patch("apps.auths.otp_store.time.time", return_value=1000):
                otp_store.store_otp("expired@example.com", "999999", ttl_seconds=10)
            with patch("apps.auths.otp_store.time.time", return_value=1020):
                removed = cleanup_expired_otps()
            self.assertEqual(removed, 1)
            self.assertFalse(otp_store.verify_otp("expired@example.com", "999999"))
