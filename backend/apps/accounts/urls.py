from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("sign-in/", views.sign_in, name="sign_in"),
    path("google/callback/", views.google_callback, name="google_callback"),
    path("magic-link/request/", views.magic_link_request, name="magic_link_request"),
    path("magic-link/verify/", views.magic_link_verify, name="magic_link_verify"),
    path("sign-out/", views.sign_out, name="sign_out"),
    path("password/sign-in/", views.password_sign_in, name="password_sign_in"),
    path("password/set/", views.set_password, name="set_password"),
    path("password/forgot/", views.password_reset_request, name="password_reset_request"),
    path("password/reset/", views.password_reset_verify, name="password_reset_verify"),
    path("you/", views.profile, name="profile"),
    path("you/edit/", views.update_profile, name="update_profile"),
    path("you/check-username/", views.check_username, name="check_username"),
    path("u/<str:username>/", views.public_profile, name="public_profile"),
]
