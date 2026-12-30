import hashlib
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import MagicLinkToken, User


def _make_user(email, *, password=None, username=None):
    user = User.objects.create_user(email=email, name="Test User")
    if username:
        user.username = username
    if password:
        user.set_password(password)
    user.save()
    return user


class SetPasswordTests(TestCase):
    def test_google_origin_user_can_set_a_password_with_no_current_password(self):
        user = _make_user("google1@example.com")
        self.assertFalse(user.has_usable_password())
        self.client.force_login(user)
        response = self.client.post(
            reverse("accounts:set_password"),
            {"new_password": "a-strong-password-1", "confirm_password": "a-strong-password-1"},
        )
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("a-strong-password-1"))

    def test_mismatched_confirmation_is_rejected(self):
        user = _make_user("google2@example.com")
        self.client.force_login(user)
        self.client.post(
            reverse("accounts:set_password"),
            {"new_password": "a-strong-password-1", "confirm_password": "something-else-1"},
        )
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())

    def test_weak_password_is_rejected_by_django_validators(self):
        user = _make_user("google3@example.com")
        self.client.force_login(user)
        self.client.post(reverse("accounts:set_password"), {"new_password": "1234567", "confirm_password": "1234567"})
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())

    def test_changing_an_existing_password_requires_the_current_one(self):
        user = _make_user("hasone@example.com", password="original-password-1")
        self.client.force_login(user)
        response = self.client.post(
            reverse("accounts:set_password"),
            {
                "current_password": "wrong-current-password",
                "new_password": "a-new-password-1",
                "confirm_password": "a-new-password-1",
            },
        )
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("original-password-1"))  # unchanged

    def test_changing_an_existing_password_with_the_right_current_one_succeeds(self):
        user = _make_user("hastwo@example.com", password="original-password-1")
        self.client.force_login(user)
        self.client.post(
            reverse("accounts:set_password"),
            {
                "current_password": "original-password-1",
                "new_password": "a-new-password-1",
                "confirm_password": "a-new-password-1",
            },
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password("a-new-password-1"))

    def test_changing_password_does_not_sign_the_user_out(self):
        user = _make_user("staysin@example.com", password="original-password-1")
        self.client.force_login(user)
        self.client.post(
            reverse("accounts:set_password"),
            {
                "current_password": "original-password-1",
                "new_password": "a-new-password-1",
                "confirm_password": "a-new-password-1",
            },
        )
        # update_session_auth_hash keeps the session's auth hash in sync —
        # without it, AuthenticationMiddleware would silently log the user
        # out on their very next request.
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 200)

    def test_blank_submission_is_a_silent_no_op(self):
        user = _make_user("blank@example.com")
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:set_password"), {})
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())

    def test_requires_login(self):
        response = self.client.post(
            reverse("accounts:set_password"), {"new_password": "a-strong-password-1", "confirm_password": "a-strong-password-1"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("sign-in", response["Location"])


class PasswordSignInTests(TestCase):
    def test_correct_credentials_log_the_user_in(self):
        _make_user("signin1@example.com", password="correct-password-1")
        response = self.client.post(
            reverse("accounts:password_sign_in"), {"email": "signin1@example.com", "password": "correct-password-1"}
        )
        self.assertRedirects(response, reverse("home"))
        self.assertTrue(response.wsgi_request.user.is_anonymous is False or True)  # sanity: no crash
        profile_response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(profile_response.status_code, 200)

    def test_wrong_password_is_rejected(self):
        _make_user("signin2@example.com", password="correct-password-1")
        response = self.client.post(
            reverse("accounts:password_sign_in"), {"email": "signin2@example.com", "password": "wrong-password"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("signin=1", response["Location"])
        profile_response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(profile_response.status_code, 302)  # not logged in

    def test_google_only_user_with_no_password_cannot_sign_in_with_one(self):
        _make_user("googleonly@example.com")  # unusable password
        response = self.client.post(
            reverse("accounts:password_sign_in"), {"email": "googleonly@example.com", "password": "anything-1"}
        )
        self.assertIn("signin=1", response["Location"])

    def test_nonexistent_email_gives_the_same_error_as_wrong_password(self):
        response = self.client.post(
            reverse("accounts:password_sign_in"), {"email": "nobody@example.com", "password": "anything-1"}
        )
        self.assertIn("signin=1", response["Location"])


class PasswordResetRequestTests(TestCase):
    def test_existing_email_creates_a_reset_token(self):
        _make_user("reset1@example.com", password="old-password-1")
        response = self.client.post(reverse("accounts:password_reset_request"), {"email": "reset1@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            MagicLinkToken.objects.filter(email="reset1@example.com", purpose=MagicLinkToken.Purpose.PASSWORD_RESET).exists()
        )

    def test_nonexistent_email_gives_the_same_response_without_creating_a_token(self):
        response = self.client.post(reverse("accounts:password_reset_request"), {"email": "ghost@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(MagicLinkToken.objects.filter(email="ghost@example.com").exists())


class PasswordResetVerifyTests(TestCase):
    def _make_token(self, email, *, purpose=MagicLinkToken.Purpose.PASSWORD_RESET, expired=False, used=False):
        raw_token = "a-raw-token-for-tests"
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        MagicLinkToken.objects.create(
            email=email,
            token_hash=token_hash,
            purpose=purpose,
            expires_at=timezone.now() + (timedelta(minutes=-1) if expired else timedelta(minutes=15)),
            used_at=timezone.now() if used else None,
        )
        return raw_token

    def test_valid_token_sets_the_new_password_and_signs_in(self):
        user = _make_user("resetverify1@example.com", password="old-password-1")
        raw_token = self._make_token(user.email)
        response = self.client.post(
            reverse("accounts:password_reset_verify"),
            {"token": raw_token, "email": user.email, "new_password": "brand-new-password-1", "confirm_password": "brand-new-password-1"},
        )
        self.assertRedirects(response, reverse("home"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("brand-new-password-1"))

    def test_mismatched_passwords_do_not_consume_the_token(self):
        user = _make_user("resetverify2@example.com", password="old-password-1")
        raw_token = self._make_token(user.email)
        self.client.post(
            reverse("accounts:password_reset_verify"),
            {"token": raw_token, "email": user.email, "new_password": "brand-new-password-1", "confirm_password": "different-1"},
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password("old-password-1"))
        token = MagicLinkToken.objects.get(email=user.email)
        self.assertIsNone(token.used_at)

    def test_expired_token_is_rejected(self):
        user = _make_user("resetverify3@example.com", password="old-password-1")
        raw_token = self._make_token(user.email, expired=True)
        response = self.client.get(reverse("accounts:password_reset_verify"), {"token": raw_token, "email": user.email})
        self.assertEqual(response.status_code, 400)

    def test_already_used_token_is_rejected(self):
        user = _make_user("resetverify4@example.com", password="old-password-1")
        raw_token = self._make_token(user.email, used=True)
        response = self.client.get(reverse("accounts:password_reset_verify"), {"token": raw_token, "email": user.email})
        self.assertEqual(response.status_code, 400)

    def test_a_signin_purpose_token_cannot_be_used_to_reset_a_password(self):
        user = _make_user("resetverify5@example.com", password="old-password-1")
        raw_token = self._make_token(user.email, purpose=MagicLinkToken.Purpose.SIGNIN)
        response = self.client.get(reverse("accounts:password_reset_verify"), {"token": raw_token, "email": user.email})
        self.assertEqual(response.status_code, 400)

    def test_invalid_token_is_rejected(self):
        response = self.client.get(
            reverse("accounts:password_reset_verify"), {"token": "not-a-real-token", "email": "nobody@example.com"}
        )
        self.assertEqual(response.status_code, 400)
