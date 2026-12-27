from django.urls import path

from . import views

# No `app_name` here — `templates/base.html`'s side-nav/bottom-nav already
# reference the old placeholder as bare `{% url 'notes' %}` (no namespace);
# keeping these flat avoids touching nav markup that has nothing else to
# do with this change.
urlpatterns = [
    path("", views.notes_list, name="notes"),
    path("<slug:level_slug>/", views.notes_level, name="notes_level"),
    path("<slug:level_slug>/<slug:chapter_slug>/", views.notes_chapter, name="notes_chapter"),
    path("<slug:level_slug>/<slug:chapter_slug>/quiz/submit/", views.notes_quiz_submit, name="notes_quiz_submit"),
    path("<slug:level_slug>/<slug:chapter_slug>/mark-read/", views.notes_mark_read, name="notes_mark_read"),
    path("<slug:level_slug>/<slug:chapter_slug>/report/", views.notes_mistake_report, name="notes_mistake_report"),
]
