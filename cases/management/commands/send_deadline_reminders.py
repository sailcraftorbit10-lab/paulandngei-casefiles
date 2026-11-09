from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from cases.models import Case, NonLitigation, CaseActivity
from notifications.models import Notification


def _recipients(address):
    shared = getattr(settings, "FIRM_SHARED_EMAIL", "")
    out = []
    for a in (address, shared):
        if a and a.lower() not in [x.lower() for x in out]:
            out.append(a)
    return out


class Command(BaseCommand):
    help = "Send 3-day and 1-day deadline reminders (email + in-app) for cases and non-litigation matters"

    def notify(self, user, message, link):
        already_notified = Notification.objects.filter(
            user=user, message=message
        ).exists()
        if not already_notified:
            Notification.objects.create(user=user, message=message, link=link)

    def already_sent(self, user, message):
        """True when this person was already sent exactly this reminder. The in-app notice is written right after each successful send."""
        return Notification.objects.filter(user=user, message=message).exists()

    def handle(self, *args, **options):
        today = date.today()
        three_days = today + timedelta(days=3)
        one_day = today + timedelta(days=1)

        sent_count = 0
        skipped = 0
        notified_cases = set()

        for target_date, label in [(three_days, "3 days"), (one_day, "1 day")]:
            cases = Case.objects.filter(
                upcoming_activity_date=target_date,
                is_archived=False,
                advocate__isnull=False,
            ).exclude(advocate__email="")

            for case in cases:
                if not case.advocate.email:
                    continue
                subject = f"Reminder: {case.case_number} - Upcoming Activity in {label}"
                body = (
                    f"Dear {case.advocate.get_full_name() or case.advocate.username},\n\n"
                    f"This is a reminder that the case below has an upcoming activity in {label}:\n\n"
                    f"Case Number: {case.case_number}\n"
                    f"Title: {case.title}\n"
                    f"Activity: {case.get_upcoming_activity_display() if hasattr(case, 'get_upcoming_activity_display') else case.upcoming_activity}\n"
                    f"Date: {case.upcoming_activity_date}\n"
                    f"Court: {case.court}\n\n"
                    f"Please prepare accordingly.\n\n"
                    f"- Paul and Ngei CaseFiles"
                )
                notif_msg = f"Reminder: {case.case_number} - upcoming activity in {label} ({case.upcoming_activity_date})"
                if self.already_sent(case.advocate, notif_msg):
                    skipped += 1
                    notified_cases.add((case.id, target_date))
                    self.stdout.write(f"Skipped (already sent earlier): {notif_msg}")
                    continue
                try:
                    send_mail(subject, body, None, _recipients(case.advocate.email), fail_silently=False)
                    sent_count += 1
                    notified_cases.add((case.id, target_date))
                    self.notify(case.advocate, notif_msg, f"/cases/{case.pk}/")
                    self.stdout.write(self.style.SUCCESS(f"Sent: {case.case_number} -> {case.advocate.email}"))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Failed: {case.case_number} -> {e}"))

        for target_date, label in [(three_days, "3 days"), (one_day, "1 day")]:
            matters = NonLitigation.objects.filter(
                application_deadline=target_date,
                staff_responsible__isnull=False,
            ).exclude(staff_responsible__email="")

            for matter in matters:
                if not matter.staff_responsible.email:
                    continue
                subject = f"Reminder: {matter.project_title} - Deadline in {label}"
                body = (
                    f"Dear {matter.staff_responsible.get_full_name() or matter.staff_responsible.username},\n\n"
                    f"This is a reminder that the non-litigation matter below has a deadline in {label}:\n\n"
                    f"Project: {matter.project_title}\n"
                    f"Deadline: {matter.application_deadline}\n\n"
                    f"Please prepare accordingly.\n\n"
                    f"- Paul and Ngei CaseFiles"
                )
                notif_msg = f"Reminder: {matter.project_title} - deadline in {label} ({matter.application_deadline})"
                if self.already_sent(matter.staff_responsible, notif_msg):
                    skipped += 1
                    self.stdout.write(f"Skipped (already sent earlier): {notif_msg}")
                    continue
                try:
                    send_mail(subject, body, None, _recipients(matter.staff_responsible.email), fail_silently=False)
                    sent_count += 1
                    self.notify(matter.staff_responsible, notif_msg, f"/non-litigation/{matter.pk}/")
                    self.stdout.write(self.style.SUCCESS(f"Sent: {matter.project_title} -> {matter.staff_responsible.email}"))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Failed: {matter.project_title} -> {e}"))

        for target_date, label in [(three_days, "3 days"), (one_day, "1 day")]:
            activities = CaseActivity.objects.filter(
                deadline=target_date,
                is_done=False,
                case__is_archived=False,
                case__advocate__isnull=False,
            ).exclude(case__advocate__email="")

            next_date_activities = CaseActivity.objects.filter(
                next_date=target_date,
                is_done=False,
                case__is_archived=False,
                case__advocate__isnull=False,
            ).exclude(case__advocate__email="")

            all_activities = list(activities) + [a for a in next_date_activities if a not in activities]

            for activity in all_activities:
                case = activity.case
                if (case.id, target_date) in notified_cases:
                    continue
                if not case.advocate.email:
                    continue
                subject = f"Reminder: {case.case_number} - Action Due in {label}"
                body = (
                    f"Dear {case.advocate.get_full_name() or case.advocate.username},\n\n"
                    f"This is a reminder that the case below has a logged action/deadline in {label}:\n\n"
                    f"Case Number: {case.case_number}\n"
                    f"Title: {case.title}\n"
                    f"Next Action: {activity.next_action}\n"
                    f"Deadline: {activity.deadline}\n\n"
                    f"Please prepare accordingly.\n\n"
                    f"- Paul and Ngei CaseFiles"
                )
                notif_msg = f"Reminder: {case.case_number} - action due in {label} ({activity.deadline})"
                if self.already_sent(case.advocate, notif_msg):
                    skipped += 1
                    notified_cases.add((case.id, target_date))
                    self.stdout.write(f"Skipped (already sent earlier): {notif_msg}")
                    continue
                try:
                    send_mail(subject, body, None, _recipients(case.advocate.email), fail_silently=False)
                    sent_count += 1
                    notified_cases.add((case.id, target_date))
                    self.notify(case.advocate, notif_msg, f"/cases/{case.pk}/")
                    self.stdout.write(self.style.SUCCESS(f"Sent (activity): {case.case_number} -> {case.advocate.email}"))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Failed (activity): {case.case_number} -> {e}"))

        if skipped:
            self.stdout.write(f"\nSkipped, already sent earlier: {skipped}")
        self.stdout.write(self.style.SUCCESS(f"\nDone. Total emails sent: {sent_count}"))
