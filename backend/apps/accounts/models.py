import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models

username_validator = RegexValidator(
    regex=r"^[a-z0-9_]{3,20}$",
    message="Username must be 3-20 characters: lowercase letters, numbers, and underscores only.",
)


class UserManager(BaseUserManager):
    """No password-based login — every user signs in via Google OAuth or a
    magic-link email (PLAN.md decision: no SMS cost, no reset flow to
    build). `create_user` always sets an unusable password."""

    def create_user(self, email: str, name: str | None = None, **extra):
        if not email:
            raise ValueError("Users must have an email address")
        user = self.model(email=self.normalize_email(email), name=name, **extra)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra):
        # The one case that DOES use a real password — Django admin
        # access for the owner, independent of the app's own is_admin
        # flag used by the API-facing moderation endpoints.
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_admin", True)
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user


class Locale(models.TextChoices):
    NE = "ne", "Nepali"
    EN = "en", "English"


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    # Handle, e.g. "@ram123" — null until the user completes their account
    # (see `needs_profile_completion`), not derived from email: this app
    # has no self-service signup, so there's no "choose a username" step
    # to piggyback on otherwise.
    username = models.CharField(
        max_length=20, unique=True, null=True, blank=True, validators=[username_validator]
    )
    image = models.URLField(null=True, blank=True)  # Google OAuth picture — never set any other way
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)  # user-uploaded, takes priority over `image`
    bio = models.CharField(max_length=280, null=True, blank=True)
    preparing_exam = models.ForeignKey(
        "exams.Exam", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    email_verified_at = models.DateTimeField(null=True, blank=True)
    preferred_locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.NE)
    # Hand-set directly in the DB or via Django admin — no self-service
    # signup, same as the original Next.js build. Separate from
    # is_staff/is_superuser, which are specifically for Django's own admin
    # site, not the app's moderation endpoints.
    is_admin = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email

    @property
    def avatar_url(self) -> str | None:
        """An uploaded avatar always wins over the Google picture, since
        it's a deliberate choice the user made after signing in with one."""
        if self.avatar:
            return self.avatar.url
        return self.image or None

    @property
    def needs_profile_completion(self) -> bool:
        return not self.name or not self.username


class SocialAccount(models.Model):
    """One row per linked OAuth provider — mirrors Auth.js's own adapter
    shape conceptually, though this project implements its own OAuth
    exchange rather than reusing Auth.js at all."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="social_accounts")
    provider = models.CharField(max_length=32)  # "google"
    provider_account_id = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("provider", "provider_account_id")]


class MagicLinkToken(models.Model):
    """A single-use, short-lived token emailed to the user. Stored
    hashed (sha256) — the DB never holds a usable copy of a live token,
    same principle as a password hash. Also backs the "forgot password"
    email, via `purpose`, rather than a near-duplicate token model."""

    class Purpose(models.TextChoices):
        SIGNIN = "signin", "Sign in"
        PASSWORD_RESET = "password_reset", "Password reset"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField()
    token_hash = models.CharField(max_length=64, unique=True)
    purpose = models.CharField(max_length=20, choices=Purpose.choices, default=Purpose.SIGNIN)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Entitlement(models.Model):
    """Exists from day one even though everything is free at launch —
    PLAN.md §2 decision 6. No migration needed when paid tiers ship."""

    class Plan(models.TextChoices):
        FREE = "free", "Free"
        PRO = "pro", "Pro"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="entitlement")
    plan = models.CharField(max_length=8, choices=Plan.choices, default=Plan.FREE)
    access = ArrayField(models.CharField(max_length=64), default=list, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
