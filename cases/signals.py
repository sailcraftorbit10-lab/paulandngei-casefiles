from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Case, CaseActivity

@receiver(post_save, sender=Case)
def create_notice_activity(sender, instance, created, **kwargs):
    if instance.upcoming_activity == "notice_to_issue":
        already_logged = CaseActivity.objects.filter(
            case=instance,
            activity_type="notices",
            activity_date=instance.upcoming_activity_date,
        ).exists()
        if not already_logged:
            CaseActivity.objects.create(
                case=instance,
                activity_type="notices",
                activity_date=instance.upcoming_activity_date or instance.filing_date,
                next_action="Notice to Issue flagged from case record",
                recorded_by=instance.advocate,
            )
