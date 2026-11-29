from django.contrib import admin

from .models import Explanation, Question


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("stem_ne", "syllabus_node", "source", "status", "created_at")
    list_filter = ("status", "source", "syllabus_node__exam")
    search_fields = ("stem_ne", "stem_en")


admin.site.register(Explanation)
