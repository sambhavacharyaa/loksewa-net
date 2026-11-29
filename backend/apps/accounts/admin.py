from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Entitlement, MagicLinkToken, SocialAccount, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    model = User
    list_display = ("email", "name", "is_admin", "is_staff", "date_joined")
    ordering = ("-date_joined",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("name", "image", "preferred_locale")}),
        ("Permissions", {"fields": ("is_admin", "is_active", "is_staff", "is_superuser")}),
    )
    add_fieldsets = ((None, {"fields": ("email", "password1", "password2")}),)
    search_fields = ("email", "name")


admin.site.register(SocialAccount)
admin.site.register(MagicLinkToken)
admin.site.register(Entitlement)
