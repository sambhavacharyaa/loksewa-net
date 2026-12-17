from django.urls import path

from . import views

app_name = "gamification"
urlpatterns = [
    path("", views.rewards, name="rewards"),
    path("<uuid:reward_id>/redeem/", views.redeem, name="redeem"),
]
