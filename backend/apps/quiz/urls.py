from django.urls import path

from . import views

app_name = "quiz"
urlpatterns = [
    path("", views.index, name="index"),
    path("daily/", views.daily_quiz, name="daily"),
    path("topic/<uuid:syllabus_node_id>/", views.topic_quiz, name="topic"),
    path("mocks/", views.mock_list, name="mock_list"),
    path("mocks/<uuid:mock_test_id>/", views.mock_detail, name="mock_detail"),
    path("attempt/<uuid:attempt_id>/submit/", views.submit, name="submit"),
    path("result/<uuid:attempt_id>/", views.result, name="result"),
]
