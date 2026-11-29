from django.contrib import admin

from .models import Attempt, AttemptAnswer, MockTest, MockTestQuestion, TopicMastery

admin.site.register(MockTest)
admin.site.register(MockTestQuestion)
admin.site.register(Attempt)
admin.site.register(AttemptAnswer)
admin.site.register(TopicMastery)
