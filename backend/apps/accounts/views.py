import hashlib
import secrets
from datetime import timedelta

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Entitlement, MagicLinkToken, SocialAccount, User
from .serializers import UserSerializer

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _issue_tokens(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data}


def _get_or_create_entitlement(user: User) -> None:
    Entitlement.objects.get_or_create(user=user)


class GoogleExchangeView(APIView):
    """Exchanges a Google OAuth authorization `code` for tokens — called
    server-side by Next.js's own OAuth callback route, never directly by
    the browser (PLAN.md: Django never sets a cookie on the browser; it
    only ever returns JSON, and Next.js's own server owns the session
    cookie). Needs a real GOOGLE_OAUTH_CLIENT_ID/SECRET and a real browser
    consent flow to fully exercise — the one thing this endpoint cannot
    be end-to-end tested without, same situation as ANTHROPIC_API_KEY."""

    permission_classes = [AllowAny]

    def post(self, request):
        code = request.data.get("code")
        redirect_uri = request.data.get("redirect_uri")
        if not code or not redirect_uri:
            return Response({"error": "code and redirect_uri are required"}, status=400)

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
            return Response({"error": "google_token_exchange_failed", "detail": token_response.text}, status=400)

        google_access_token = token_response.json().get("access_token")
        userinfo_response = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {google_access_token}"},
            timeout=10,
        )
        if not userinfo_response.ok:
            return Response({"error": "google_userinfo_failed"}, status=400)

        info = userinfo_response.json()
        email = info.get("email")
        if not email:
            return Response({"error": "google account has no email"}, status=400)

        user, created = User.objects.get_or_create(
            email=email,
            defaults={"name": info.get("name"), "image": info.get("picture")},
        )
        if created:
            user.set_unusable_password()
            user.email_verified_at = timezone.now()
            user.save()
        SocialAccount.objects.get_or_create(
            provider="google", provider_account_id=info["sub"], defaults={"user": user}
        )
        _get_or_create_entitlement(user)

        return Response(_issue_tokens(user))


class MagicLinkRequestView(APIView):
    """Sends a one-time sign-in link. Always returns 204 regardless of
    whether the email exists yet — a brand-new email is allowed to sign
    up this way (same as the original Auth.js EmailProvider flow), and
    this also avoids leaking which addresses are already registered."""

    permission_classes = [AllowAny]

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return Response({"error": "email is required"}, status=400)

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        MagicLinkToken.objects.create(
            email=email,
            token_hash=token_hash,
            expires_at=timezone.now() + timedelta(minutes=15),
        )

        link = f"{settings.FRONTEND_URL}/auth/verify?token={raw_token}&email={email}"
        if settings.EMAIL_HOST:
            send_mail(
                subject="Your loksewa.net sign-in link",
                message=f"Sign in here (expires in 15 minutes): {link}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
            )
        else:
            # No SMTP configured (local dev) — log it instead of silently
            # doing nothing, so the flow is still testable end to end.
            print(f"[magic-link] no EMAIL_HOST configured. Link for {email}: {link}")

        return Response(status=status.HTTP_204_NO_CONTENT)


class MagicLinkVerifyView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_token = request.data.get("token")
        email = (request.data.get("email") or "").strip().lower()
        if not raw_token or not email:
            return Response({"error": "token and email are required"}, status=400)

        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        try:
            link_token = MagicLinkToken.objects.get(token_hash=token_hash, email=email)
        except MagicLinkToken.DoesNotExist:
            return Response({"error": "invalid_token"}, status=400)

        if link_token.used_at is not None:
            return Response({"error": "token_already_used"}, status=400)
        if link_token.expires_at < timezone.now():
            return Response({"error": "token_expired"}, status=400)

        link_token.used_at = timezone.now()
        link_token.save()

        user, created = User.objects.get_or_create(email=email)
        if created:
            user.set_unusable_password()
        user.email_verified_at = timezone.now()
        user.save()
        _get_or_create_entitlement(user)

        return Response(_issue_tokens(user))


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)
