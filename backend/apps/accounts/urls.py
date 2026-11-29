from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import GoogleExchangeView, MagicLinkRequestView, MagicLinkVerifyView, MeView

urlpatterns = [
    path("auth/google/exchange/", GoogleExchangeView.as_view()),
    path("auth/magic-link/request/", MagicLinkRequestView.as_view()),
    path("auth/magic-link/verify/", MagicLinkVerifyView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/me/", MeView.as_view()),
]
