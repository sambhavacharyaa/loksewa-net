from django.contrib import admin
from django.utils.safestring import mark_safe

from .models import Chapter, ChapterMCQ, ChapterProgress, ChapterQuizResult, ChapterStatus, MistakeReport, MistakeReportStatus, Paper
from .services import compute_reading_time_minutes, render_body


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_display = ("name_ne", "exam", "slug", "exam_marks", "order")
    list_filter = ("exam",)
    search_fields = ("name_ne", "name_en", "slug")
    ordering = ["exam", "order"]


class ChapterMCQInline(admin.TabularInline):
    model = ChapterMCQ
    extra = 0
    fields = ("order", "question_ne", "options", "correct_option_key", "explanation_ne")


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = ("title_ne", "paper", "status", "reading_time_minutes", "has_mcqs", "content_updated_at")
    list_filter = ("status", "paper__exam")
    search_fields = ("title_ne", "title_en", "slug")
    autocomplete_fields = ["paper"]
    inlines = [ChapterMCQInline]
    readonly_fields = ("body_html_preview", "created_at", "updated_at")
    actions = ["publish_selected"]

    fields = (
        "paper", "slug", "title_ne", "title_en", "syllabus_unit",
        "body_md", "body_html_preview", "meta_description", "sources",
        "status", "content_updated_at", "order", "pdf",
        "created_at", "updated_at",
    )

    def has_mcqs(self, obj):
        return obj.has_mcqs()
    has_mcqs.boolean = True

    def body_html_preview(self, obj):
        """Rendered after each save, not keystroke-live — good enough to
        sanity-check a Markdown edit without a JS-heavy admin widget."""
        if not obj or not obj.pk:
            return "(save to preview)"
        return mark_safe(f'<div style="max-width:720px;border:1px solid #ddd;padding:1rem;border-radius:8px">{obj.body_html or ""}</div>')
    body_html_preview.short_description = "Rendered preview (as of last save)"

    def save_model(self, request, obj, form, change):
        if "body_md" in form.changed_data and obj.body_md:
            obj.body_html = render_body(obj.body_md)
            obj.reading_time_minutes = compute_reading_time_minutes(obj.body_md)
            from django.utils import timezone

            obj.content_updated_at = timezone.now()
        super().save_model(request, obj, form, change)

    @admin.action(description="Publish selected chapters (only if ready)")
    def publish_selected(self, request, queryset):
        published = 0
        for chapter in queryset:
            ok, reasons = chapter.is_publishable()
            if ok:
                chapter.status = ChapterStatus.PUBLISHED
                chapter.save(update_fields=["status"])
                published += 1
            else:
                self.message_user(request, f"{chapter.title_ne}: not published — {', '.join(reasons)}", level="warning")
        if published:
            self.message_user(request, f"Published {published} chapter(s).")


@admin.register(MistakeReport)
class MistakeReportAdmin(admin.ModelAdmin):
    list_display = ("chapter", "short_message", "contact", "status", "created_at")
    list_filter = ("status",)
    actions = ["mark_resolved"]

    def short_message(self, obj):
        return obj.message[:80]

    @admin.action(description="Mark resolved")
    def mark_resolved(self, request, queryset):
        queryset.update(status=MistakeReportStatus.RESOLVED)


@admin.register(ChapterQuizResult)
class ChapterQuizResultAdmin(admin.ModelAdmin):
    list_display = ("user", "chapter", "best_score", "last_score", "attempts_count", "updated_at")
    search_fields = ("user__email", "user__username", "chapter__title_ne")
    autocomplete_fields = ["user", "chapter"]

    def has_add_permission(self, request):
        return False


@admin.register(ChapterProgress)
class ChapterProgressAdmin(admin.ModelAdmin):
    list_display = ("user", "chapter", "completed_at")
    search_fields = ("user__email", "user__username", "chapter__title_ne")
    autocomplete_fields = ["user", "chapter"]

    def has_add_permission(self, request):
        return False
