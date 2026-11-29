from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"


def build_google_oauth_url(request) -> str:
    """Shared by the sign-in page and the global sign-in modal (both need
    a real OAuth redirect URL, not just a link to the sign-in page)."""
    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    return GOOGLE_AUTH_URL + "?" + urlencode(
        {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
            "prompt": "select_account",
        }
    )
