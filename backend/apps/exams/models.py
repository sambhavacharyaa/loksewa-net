import uuid

from django.db import models


class Exam(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(unique=True, max_length=64)  # e.g. "kharidar"
    title_ne = models.CharField(max_length=255)
    title_en = models.CharField(max_length=255)
    description_ne = models.TextField(null=True, blank=True)
    description_en = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title_en


class SyllabusNode(models.Model):
    """A chapter/topic within an exam. Created on demand by the Excel
    importer or the admin UI (both via the same get-or-create helper),
    not pre-seeded — same design as the original build."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="syllabus_nodes")
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="children")
    slug = models.CharField(max_length=255)
    title_ne = models.CharField(max_length=255)
    title_en = models.CharField(max_length=255)
    depth = models.IntegerField(default=0)
    # Materialized path of ancestor ids — avoids a recursive CTE for
    # breadcrumbs / "all descendants", same reasoning as the original.
    path = models.CharField(max_length=512)
    sort_order = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["exam", "slug"], name="syllabus_node_exam_slug_unique"),
        ]
        indexes = [models.Index(fields=["path"])]

    def __str__(self):
        return f"{self.exam.slug}/{self.slug}"
