from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "name", "image", "preferred_locale", "is_admin"]
        read_only_fields = fields
