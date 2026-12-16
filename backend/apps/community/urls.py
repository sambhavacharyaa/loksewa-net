from django.urls import path

from . import views

app_name = "community"
urlpatterns = [
    path("new/", views.new_post, name="new_post"),
    path("search/", views.search, name="search"),
    path("rank/", views.leaderboard, name="leaderboard"),
    path("favorites/", views.favorites, name="favorites"),
    # str, not slug: Post.slug is allow_unicode=True (most post titles
    # will be Devanagari), and the built-in `slug` converter is
    # ASCII-only and would 404 on them.
    path("post/<str:slug>/", views.post_detail, name="post_detail"),
    path("post/<str:slug>/edit/", views.edit_post, name="edit_post"),
    path("post/<str:slug>/delete/", views.delete_post, name="delete_post"),
    path("post/<str:slug>/comment/", views.add_comment, name="add_comment"),
    path("post/<uuid:post_id>/vote/", views.vote_post, name="vote_post"),
    path("post/<uuid:post_id>/favorite/", views.toggle_favorite, name="toggle_favorite"),
    path("comment/<uuid:comment_id>/vote/", views.vote_comment, name="vote_comment"),
    path("comment/<uuid:comment_id>/edit/", views.edit_comment, name="edit_comment"),
    path("comment/<uuid:comment_id>/delete/", views.delete_comment, name="delete_comment"),
    path("report/<str:kind>/<uuid:ref_id>/", views.report, name="report"),
]
