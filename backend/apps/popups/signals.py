from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Popup, PopupSettings
from .services import invalidate_popup_config_cache


@receiver(post_save, sender=Popup)
@receiver(post_delete, sender=Popup)
@receiver(post_save, sender=PopupSettings)
@receiver(post_delete, sender=PopupSettings)
def _on_popup_config_change(sender, **kwargs):
    invalidate_popup_config_cache()
