from django.shortcuts import get_object_or_404, render

from .models import Notice, NoticeStatus


def notice_detail(request, slug):
    notice = get_object_or_404(Notice, slug=slug, status=NoticeStatus.PUBLISHED)
    return render(request, "notices/notice_detail.html", {"notice": notice})
