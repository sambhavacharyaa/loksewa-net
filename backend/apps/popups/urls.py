from django.urls import path

from . import views

urlpatterns = [
    path("event/", views.popup_event, name="popup_event"),
]
