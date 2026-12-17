from django import forms
from django.contrib import admin

from .models import Comment, CommentVote, ContentStatus, Contribution, Post, PostVote


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "body", "author__email", "author__name")
    actions = ["hide_posts", "unhide_posts"]

    @admin.action(description="Hide selected posts")
    def hide_posts(self, request, queryset):
        count = queryset.update(status=ContentStatus.HIDDEN)
        self.message_user(request, f"Hid {count} post(s).")

    @admin.action(description="Unhide selected posts")
    def unhide_posts(self, request, queryset):
        count = queryset.update(status=ContentStatus.VISIBLE)
        self.message_user(request, f"Unhid {count} post(s).")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("author", "post", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("body", "author__email", "author__name")
    actions = ["hide_comments", "unhide_comments"]

    @admin.action(description="Hide selected comments")
    def hide_comments(self, request, queryset):
        count = queryset.update(status=ContentStatus.HIDDEN)
        self.message_user(request, f"Hid {count} comment(s).")

    @admin.action(description="Unhide selected comments")
    def unhide_comments(self, request, queryset):
        count = queryset.update(status=ContentStatus.VISIBLE)
        self.message_user(request, f"Unhid {count} comment(s).")


admin.site.register(PostVote)
admin.site.register(CommentVote)


class ContributionAdminForm(forms.ModelForm):
    """Enforces the gamification brief's "manual point adjustment with a
    required reason" rule — only `kind="manual_adjustment"` (what an
    admin types in by hand here) requires a note; every other kind is
    written by application code, which always supplies its own `ref_key`
    for idempotency instead."""

    class Meta:
        model = Contribution
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("kind") == "manual_adjustment" and not cleaned.get("note"):
            raise forms.ValidationError({"note": "A reason is required for a manual point adjustment."})
        return cleaned


@admin.register(Contribution)
class ContributionAdmin(admin.ModelAdmin):
    form = ContributionAdminForm
    list_display = ("user", "points", "kind", "ref_key", "created_at")
    list_filter = ("kind",)
    search_fields = ("user__email", "user__username", "user__name", "ref_key", "note")
    autocomplete_fields = ["user"]
