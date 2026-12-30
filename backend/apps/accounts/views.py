import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import quote, urlencode

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from apps.exams.models import Exam

from .models import Entitlement, MagicLinkToken, SocialAccount, User
from .services import build_google_oauth_url

USERNAME_RE = re.compile(r"[a-z0-9_]{3,20}")

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _get_or_create_entitlement(user: User) -> None:
    Entitlement.objects.get_or_create(user=user)


def sign_in(request):
    """There is no standalone sign-in page anymore — the global modal in
    base.html is the only sign-in UI, everywhere. This URL still exists
    (it's still `settings.LOGIN_URL`, so `@login_required` and any old
    link to it still need somewhere real to go) but it never renders a
    page: it redirects to home with a `signin=1` flag that
    `static/js/auth-modal.js` reads on load to open the overlay there.
    The common case — clicking an in-app sign-in link — never even
    reaches this view; `auth-modal.js` intercepts the click first."""
    target = reverse("home") + "?signin=1"
    next_url = request.GET.get("next")
    if next_url:
        target += f"&next={quote(next_url)}"
    return redirect(target)


def google_callback(request):
    code = request.GET.get("code")
    if not code:
        return redirect("accounts:sign_in")

    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    token_response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    if not token_response.ok:
        return render(request, "accounts/sign_in_error.html", {"detail": token_response.text}, status=400)

    google_access_token = token_response.json().get("access_token")
    userinfo = requests.get(
        GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {google_access_token}"}, timeout=10
    ).json()
    email = userinfo.get("email")
    if not email:
        return render(request, "accounts/sign_in_error.html", {"detail": "Google account has no email"}, status=400)

    user, created = User.objects.get_or_create(
        email=email, defaults={"name": userinfo.get("name"), "image": userinfo.get("picture")}
    )
    if created:
        user.set_unusable_password()
        user.email_verified_at = timezone.now()
        user.save()
    SocialAccount.objects.get_or_create(
        provider="google", provider_account_id=userinfo["sub"], defaults={"user": user}
    )
    _get_or_create_entitlement(user)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


@require_http_methods(["POST"])
def magic_link_request(request):
    email = (request.POST.get("email") or "").strip().lower()
    if not email:
        # The modal's email input is `required`, so a real browser never
        # submits this empty — this is just a defensive fallback for a
        # bypassed/malformed POST. Re-open the modal rather than render a
        # page that no longer exists.
        return redirect(reverse("home") + "?signin=1")

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    MagicLinkToken.objects.create(
        email=email, token_hash=token_hash, expires_at=timezone.now() + timedelta(minutes=15)
    )

    verify_path = reverse("accounts:magic_link_verify")
    link = request.build_absolute_uri(f"{verify_path}?{urlencode({'token': raw_token, 'email': email})}")

    if settings.EMAIL_HOST:
        send_mail(
            subject="Your loksewa.net sign-in link",
            message=f"Sign in here (expires in 15 minutes): {link}",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
        )
    else:
        # No SMTP configured (local dev) — print rather than silently do
        # nothing, so the flow stays testable end to end.
        print(f"[magic-link] no EMAIL_HOST configured. Link for {email}: {link}", flush=True)

    return render(request, "accounts/verify_request.html")


def magic_link_verify(request):
    raw_token = request.GET.get("token")
    email = (request.GET.get("email") or "").strip().lower()
    if not raw_token or not email:
        return render(request, "accounts/sign_in_error.html", {"detail": "Missing token or email"}, status=400)

    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    try:
        link_token = MagicLinkToken.objects.get(
            token_hash=token_hash, email=email, purpose=MagicLinkToken.Purpose.SIGNIN
        )
    except MagicLinkToken.DoesNotExist:
        return render(request, "accounts/sign_in_error.html", {"detail": "Invalid or already-used link"}, status=400)

    if link_token.used_at is not None:
        return render(request, "accounts/sign_in_error.html", {"detail": "This link has already been used"}, status=400)
    if link_token.expires_at < timezone.now():
        return render(request, "accounts/sign_in_error.html", {"detail": "This link has expired"}, status=400)

    link_token.used_at = timezone.now()
    link_token.save()

    user, created = User.objects.get_or_create(email=email)
    if created:
        user.set_unusable_password()
    user.email_verified_at = timezone.now()
    user.save()
    _get_or_create_entitlement(user)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


@require_http_methods(["POST"])
def sign_out(request):
    logout(request)
    return redirect("home")


@require_http_methods(["POST"])
def password_sign_in(request):
    """The password-based alternative to Google/magic-link, in the same
    sign-in modal — see base.html's #auth-modal. Deliberately returns the
    same error for "no such email" and "wrong password" (no
    account-enumeration signal), same principle as password_reset_request
    below."""
    email = (request.POST.get("email") or "").strip().lower()
    password = request.POST.get("password") or ""
    user = authenticate(request, username=email, password=password)
    if user is None:
        messages.error(request, "Incorrect email or password.")
        return redirect(reverse("home") + "?signin=1")
    login(request, user)
    return redirect("home")


@login_required
@require_http_methods(["POST"])
def set_password(request):
    """Backs both the optional password field in the "finish your
    account" overlay and the Settings page's set/change-password form
    (base.html's #complete-profile-modal and templates/accounts/
    profile.html) — same rule either way: a current password is only
    required if the user already has a usable one (a Google/magic-link
    user setting their first password doesn't have one yet to confirm)."""
    next_url = request.POST.get("next") or reverse("accounts:profile")
    user = request.user
    current_password = request.POST.get("current_password") or ""
    new_password = request.POST.get("new_password") or ""
    confirm_password = request.POST.get("confirm_password") or ""

    if not new_password and not confirm_password:
        # Optional everywhere it appears — a blank submit (e.g. the
        # finish-account form's other fields being the ones actually
        # being saved) is a no-op, not an error.
        return redirect(next_url)
    if user.has_usable_password() and not user.check_password(current_password):
        messages.error(request, "Your current password is incorrect.")
        return redirect(next_url)
    if new_password != confirm_password:
        messages.error(request, "New passwords do not match.")
        return redirect(next_url)
    try:
        validate_password(new_password, user=user)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return redirect(next_url)

    user.set_password(new_password)
    user.save()
    update_session_auth_hash(request, user)  # a password change would otherwise log them out mid-session
    messages.success(request, "Password saved.")
    return redirect(next_url)


@require_http_methods(["POST"])
def password_reset_request(request):
    """"Forgot password" — reuses MagicLinkToken (purpose=password_reset)
    and the same email-sending path as magic_link_request, rather than a
    near-duplicate token/email mechanism."""
    email = (request.POST.get("email") or "").strip().lower()
    if email and User.objects.filter(email=email).exists():
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        MagicLinkToken.objects.create(
            email=email,
            token_hash=token_hash,
            purpose=MagicLinkToken.Purpose.PASSWORD_RESET,
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        verify_path = reverse("accounts:password_reset_verify")
        link = request.build_absolute_uri(f"{verify_path}?{urlencode({'token': raw_token, 'email': email})}")
        if settings.EMAIL_HOST:
            send_mail(
                subject="Reset your loksewa.net password",
                message=f"Reset your password here (expires in 15 minutes): {link}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
            )
        else:
            print(f"[password-reset] no EMAIL_HOST configured. Link for {email}: {link}", flush=True)
    # Same response whether or not the email has an account — no
    # account-enumeration signal via a differing response.
    return render(request, "accounts/password_reset_sent.html")


def password_reset_verify(request):
    raw_token = request.POST.get("token") or request.GET.get("token")
    email = (request.POST.get("email") or request.GET.get("email") or "").strip().lower()
    token_hash = hashlib.sha256((raw_token or "").encode()).hexdigest()
    try:
        link_token = MagicLinkToken.objects.get(
            token_hash=token_hash, email=email, purpose=MagicLinkToken.Purpose.PASSWORD_RESET
        )
    except MagicLinkToken.DoesNotExist:
        return render(request, "accounts/sign_in_error.html", {"detail": "Invalid or already-used link"}, status=400)
    if link_token.used_at is not None:
        return render(request, "accounts/sign_in_error.html", {"detail": "This link has already been used"}, status=400)
    if link_token.expires_at < timezone.now():
        return render(request, "accounts/sign_in_error.html", {"detail": "This link has expired"}, status=400)

    if request.method == "POST":
        new_password = request.POST.get("new_password") or ""
        confirm_password = request.POST.get("confirm_password") or ""
        context = {"token": raw_token, "email": email}
        if new_password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, "accounts/password_reset_verify.html", context)
        user = get_object_or_404(User, email=email)
        try:
            validate_password(new_password, user=user)
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
            return render(request, "accounts/password_reset_verify.html", context)

        user.set_password(new_password)
        user.email_verified_at = user.email_verified_at or timezone.now()
        user.save()
        link_token.used_at = timezone.now()
        link_token.save()
        _get_or_create_entitlement(user)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, "Password set — you're signed in.")
        return redirect("home")

    return render(request, "accounts/password_reset_verify.html", {"token": raw_token, "email": email})


def public_profile(request, username):
    """Anyone's profile, not just your own — what a post/comment author's
    name links to. `profile()` below stays the separate `request.user`-only
    view with its edit form and sign-out button; mixing the two would mean
    gating every field on "is this the owner looking" for no real benefit."""
    from apps.community.services import get_user_total_points, list_posts_by_author

    profile_user = get_object_or_404(User, username=username)
    return render(
        request,
        "accounts/public_profile.html",
        {
            "profile_user": profile_user,
            "points": get_user_total_points(profile_user),
            "posts": list_posts_by_author(profile_user, viewer=request.user),
        },
    )


@login_required
def profile(request):
    from apps.community.services import get_user_total_points, list_posts_by_author
    from apps.gamification.models import UserBadge
    from apps.gamification.services import get_level_for_points
    from apps.quiz.models import TopicMastery
    from apps.quiz.services import get_current_streak

    mastery = (
        TopicMastery.objects.filter(user=request.user)
        .select_related("syllabus_node")
        .order_by("-last_seen_at")[:10]
    )
    points = get_user_total_points(request.user)
    return render(
        request,
        "accounts/profile.html",
        {
            "streak": get_current_streak(request.user),
            "points": points,
            "level": get_level_for_points(points),
            "badges": UserBadge.objects.filter(user=request.user).select_related("badge"),
            "mastery": mastery,
            "exams": Exam.objects.all().order_by("title_ne"),
            "posts": list_posts_by_author(request.user, viewer=request.user),
        },
    )


@login_required
def check_username(request):
    """Backs the real-time tick/cross next to the username field (both
    the completion overlay and the profile settings form) — same rules
    `update_profile` enforces server-side on submit, just exposed as a
    cheap read so the UI doesn't make someone fill the rest of the form
    before finding out their first choice was taken."""
    username = (request.GET.get("username") or "").strip().lower()
    if not USERNAME_RE.fullmatch(username):
        return JsonResponse({"available": False, "reason": "invalid"})
    taken = User.objects.exclude(pk=request.user.pk).filter(username=username).exists()
    return JsonResponse({"available": not taken})


@login_required
@require_http_methods(["POST"])
def update_profile(request):
    """Backs both the mandatory "finish your account" overlay (shown
    globally whenever `request.user.needs_profile_completion`, see
    base.html) and the editable settings form on the profile page
    itself — same required/optional fields either way, so one view
    and one template partial cover both."""
    next_url = request.POST.get("next") or reverse("accounts:profile")
    name = (request.POST.get("name") or "").strip()
    username = (request.POST.get("username") or "").strip().lower()
    bio = (request.POST.get("bio") or "").strip()
    exam_id = request.POST.get("preparing_exam_id") or None
    avatar = request.FILES.get("avatar")

    if not name or not username:
        messages.error(request, "Name and username are required.")
        return redirect(next_url)
    if not USERNAME_RE.fullmatch(username):
        messages.error(
            request, "Username must be 3-20 characters: lowercase letters, numbers, and underscores only."
        )
        return redirect(next_url)
    if User.objects.exclude(pk=request.user.pk).filter(username=username).exists():
        messages.error(request, "That username is already taken.")
        return redirect(next_url)
    if exam_id and not Exam.objects.filter(id=exam_id).exists():
        exam_id = None

    user = request.user
    user.name = name
    user.username = username
    user.bio = bio or None
    user.preparing_exam_id = exam_id
    if avatar:
        user.avatar = avatar
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        # The `exists()` check above has a real gap: two people submitting
        # the same free username at the same instant can both pass it
        # before either has saved. The database's own unique constraint on
        # `username` is what actually prevents the duplicate — this just
        # turns that into a normal error message instead of a 500. The
        # nested atomic() matters here: without it, Postgres leaves the
        # whole request's transaction unusable after this error, and even
        # the redirect below's session write would fail.
        messages.error(request, "That username is already taken.")
    return redirect(next_url)
