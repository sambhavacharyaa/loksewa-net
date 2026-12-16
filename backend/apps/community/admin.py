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
admin.site.register(Contribution)
