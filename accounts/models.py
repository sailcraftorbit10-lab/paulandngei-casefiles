from django.db import models
from django.contrib.auth.models import User

class UserProfile(models.Model):
    ROLES = [
        ("admin", "Administrator"),
        ("partner", "Partner"),
        ("advocate", "Advocate"),
        ("clerk", "Clerk"),
        ("secretary", "Secretary"),
        ("finance", "Finance Officer"),
        ("auditor", "Auditor"),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(choices=ROLES, max_length=20, default="advocate")
    phone = models.CharField(max_length=20, blank=True)
    department = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.role}"

    def can_edit(self):
        return self.role in ["admin", "partner", "advocate", "clerk", "secretary"]

    def can_delete(self):
        return self.role in ["admin", "partner"]


# --- Plan limit: the admin account plus the other users ---
from django.conf import settings as _settings
from django.contrib.auth.models import User as _User
from django.core.exceptions import ValidationError as _ValidationError
from django.db.models.signals import pre_save as _pre_save
from django.dispatch import receiver as _receiver


@_receiver(_pre_save, sender=_User)
def enforce_user_limit(sender, instance, **kwargs):
    limit = getattr(_settings, "MAX_USERS", None)
    if limit and instance._state.adding and _User.objects.count() >= limit:
        raise _ValidationError("The user limit for this plan has been reached.")
