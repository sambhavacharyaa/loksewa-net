from django.contrib import admin

from .models import Comment, CommentVote, Contribution, Post, PostVote

admin.site.register(Post)
admin.site.register(Comment)
admin.site.register(PostVote)
admin.site.register(CommentVote)
admin.site.register(Contribution)
