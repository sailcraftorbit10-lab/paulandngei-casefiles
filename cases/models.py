from django.db import models
from django.contrib.auth.models import User
from clients.models import Client


class Case(models.Model):
    STATUS_CHOICES = [
        ("open", "Open"),
        ("closed", "Closed"),
        ("execution", "Execution"),
    ]

    ACTIVITY_CHOICES = [
        ("hearing", "Hearing"),
        ("mention", "Mention"),
        ("pretrial", "Pretrial Conference"),
        ("interparties", "Interparties Hearing"),
        ("judgement", "Judgement"),
        ("ruling", "Ruling"),
        ("other", "Other"),
    ]
    CATEGORY_CHOICES = [
        ("civil", "Civil"),
        ("criminal", "Criminal"),
        ("succession", "Succession"),
        ("commercial", "Commercial"),
        ("land", "Land"),
        ("family", "Family"),
        ("employment", "Employment"),
        ("constitutional", "Constitutional"),
    ]
    DEPARTMENT_CHOICES = [
        ("legal", "Legal"),
        ("corp_fin", "Corporate Finance"),
        ("both", "Legal and Corporate Finance"),
    ]
    PRIORITY_CHOICES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("urgent", "Urgent"),
    ]
    case_number = models.CharField(max_length=100, unique=True, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField()
    category = models.CharField(choices=CATEGORY_CHOICES, max_length=50)
    status = models.CharField(choices=STATUS_CHOICES, max_length=20, default="open")
    priority = models.CharField(choices=PRIORITY_CHOICES, max_length=20, default="medium")
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, null=True, blank=True, related_name="cases")
    advocate = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="cases")
    COURT_RANK_CHOICES = [
        ("supreme_court", "Supreme Court"),
        ("court_of_appeal", "Court of Appeal"),
        ("high_court", "High Court"),
        ("tribunal", "Tribunal"),
        ("magistrate_court", "Magistrate Court"),
        ("small_claims_court", "Small Claims Court"),
        ("other", "Other"),
    ]
    court = models.CharField(max_length=200, blank=True)
    court_rank = models.CharField(choices=COURT_RANK_CHOICES, max_length=50, blank=True)
    court_rank_other = models.CharField(max_length=200, blank=True)
    judiciary_case_number = models.CharField(max_length=200, blank=True)
    filing_date = models.DateField(null=True, blank=True)
    upcoming_activity = models.CharField(choices=[
        ("hearing", "Hearing"),
        ("mention", "Mention"),
        ("pretrial", "Pretrial Conference"),
        ("interparties", "Interparties Hearing"),
        ("judgement", "Judgement"),
        ("ruling", "Ruling"),
        ("notice_to_issue", "Notice to Issue"),
        ("other", "Other"),
    ], max_length=50, blank=True)
    upcoming_activity_other = models.CharField(max_length=200, blank=True)
    upcoming_activity_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    department = models.CharField(choices=DEPARTMENT_CHOICES, max_length=20, default="legal")
    decretal_sum = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    execution_costs = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    date_of_instruction = models.DateField(null=True, blank=True)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.case_number} - {self.title}"

    def save(self, *args, **kwargs):
        if not self.case_number:
            if self.date_of_instruction:
                # Handle both string and date object
                if hasattr(self.date_of_instruction, "year"):
                    year = self.date_of_instruction.year
                else:
                    from datetime import datetime
                    year = datetime.strptime(str(self.date_of_instruction), "%Y-%m-%d").year
            else:
                from django.utils import timezone
                year = timezone.now().year
            # Count cases in same year and restart numbering
            same_year_cases = Case.objects.filter(
                case_number__endswith=f"/{year}"
            ).count()
            next_id = same_year_cases + 1
            self.case_number = f"PN/{next_id:03d}/{year}"
        super().save(*args, **kwargs)

    def get_collaborators(self):
        return self.collaborators.select_related("user")

    def has_access(self, user):
        if self.advocate == user:
            return True
        return self.collaborators.filter(user=user).exists()

    def get_user_permission(self, user):
        if self.advocate == user:
            return "full"
        collab = self.collaborators.filter(user=user).first()
        return collab.permission if collab else None


class CaseCollaborator(models.Model):
    PERMISSION_CHOICES = [
        ("view", "View Only"),
        ("full", "Full Access"),
    ]
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="collaborators")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="collaborations")
    permission = models.CharField(choices=PERMISSION_CHOICES, max_length=10, default="view")
    added_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="shared_cases")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("case", "user")

    def __str__(self):
        return f"{self.user} on {self.case.case_number} ({self.permission})"


class CaseNote(models.Model):
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="case_notes")
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    note = models.TextField()
    next_action = models.TextField(blank=True)
    deadline = models.DateField(null=True, blank=True)
    is_done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="completed_case_notes")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Note on {self.case.case_number} by {self.author}"


class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=200)
    model_name = models.CharField(max_length=100)
    object_id = models.IntegerField(null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} - {self.action} at {self.timestamp}"


class NonLitigation(models.Model):
    STATUS_CHOICES = [
        ("open", "Open"),
        ("closed", "Closed"),
        ("execution", "Execution"),
    ]
    DEPARTMENT_CHOICES = [
        ("legal", "Legal"),
        ("corp_fin", "Corporate Finance"),
        ("both", "Legal and Corporate Finance"),
    ]
    TYPE_CHOICES = [
        ("conveyance", "Conveyance"),
        ("demand_letter", "Demand Letter"),
        ("succession", "Succession"),
        ("commercial", "Commercial"),
        ("employment", "Employment"),
        ("family", "Family"),
        ("advisory", "Advisory"),
        ("other", "Other"),
    ]
    file_number = models.CharField(max_length=100, unique=True, blank=True, null=True)
    client = models.ForeignKey(Client, on_delete=models.SET_NULL, null=True, blank=True, related_name="non_litigations")
    project_title = models.CharField(max_length=200, blank=True)
    project_type = models.CharField(choices=TYPE_CHOICES, max_length=50, default="advisory")
    project_type_other = models.CharField(max_length=200, blank=True)
    task_brief = models.TextField()
    status = models.CharField(choices=STATUS_CHOICES, max_length=20, default="open")
    priority = models.CharField(choices=[("low","Low"),("medium","Medium"),("high","High"),("urgent","Urgent")], max_length=20, default="medium")
    department = models.CharField(choices=DEPARTMENT_CHOICES, max_length=20, default="legal")
    staff_responsible = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="non_litigations")
    date_of_instruction = models.DateField(null=True, blank=True)
    date_of_client_meeting = models.DateField(null=True, blank=True)
    next_meeting = models.DateField(null=True, blank=True)
    application_deadline = models.DateField(null=True, blank=True)
    phase_1_notes = models.TextField(blank=True)
    phase_2_notes = models.TextField(blank=True)
    phase_3_notes = models.TextField(blank=True)
    activity_notes = models.TextField(blank=True)
    phase_1_done = models.BooleanField(default=False)
    phase_2_done = models.BooleanField(default=False)
    phase_3_done = models.BooleanField(default=False)
    activity_done = models.BooleanField(default=False)
    is_urgent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.client} - {self.project_title or self.task_brief[:50]}"

    def save(self, *args, **kwargs):
        if not self.file_number:
            if self.date_of_instruction:
                if hasattr(self.date_of_instruction, "year"):
                    year = self.date_of_instruction.year
                else:
                    from datetime import datetime
                    year = datetime.strptime(str(self.date_of_instruction), "%Y-%m-%d").year
            else:
                from django.utils import timezone
                year = timezone.now().year
            same_year_count = NonLitigation.objects.filter(
                file_number__endswith=f"/{year}"
            ).count()
            next_id = same_year_count + 1
            self.file_number = f"PN/NL/{next_id:03d}/{year}"
        super().save(*args, **kwargs)


class NonLitCollaborator(models.Model):
    nonlit = models.ForeignKey(NonLitigation, on_delete=models.CASCADE, related_name="collaborators")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    added_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="nonlit_shares")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("nonlit", "user")

    def __str__(self):
        return f"{self.user.get_full_name()} on {self.nonlit.project_title}"


class CaseActivity(models.Model):
    ACTIVITY_TYPES = [
        ("hearing", "Hearing"),
        ("mention", "Mention"),
        ("pretrial", "Pretrial Conference"),
        ("interparties", "Interparties Hearing"),
        ("judgement", "Judgement"),
        ("ruling", "Ruling"),
        ("order", "Court Order"),
        ("notices", "Notices"),
        ("other", "Other"),
    ]
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="activities")
    activity_type = models.CharField(choices=ACTIVITY_TYPES, max_length=50)
    activity_type_other = models.CharField(max_length=200, blank=True)
    activity_date = models.DateField()
    court_name = models.CharField(max_length=200, blank=True, help_text="Court where appearance took place")
    parties_present = models.TextField(blank=True, help_text="Parties present at the appearance")
    court_orders = models.TextField(blank=True, help_text="What orders were given by the court")
    next_action = models.TextField(blank=True, help_text="What needs to be done next")
    next_date = models.DateField(null=True, blank=True, help_text="Next court date")
    deadline = models.DateField(null=True, blank=True, help_text="Deadline for next action")
    recorded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="completed_activities")

    class Meta:
        ordering = ["-activity_date"]

    def __str__(self):
        return f"{self.case.case_number} - {self.get_activity_type_display()} on {self.activity_date}"


class Task(models.Model):
    nonlit = models.ForeignKey(NonLitigation, on_delete=models.CASCADE, related_name="tasks")
    description = models.TextField()
    deadline = models.DateField()
    is_done = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="created_tasks")
    created_at = models.DateTimeField(auto_now_add=True)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="completed_tasks")

    class Meta:
        ordering = ["deadline"]

    def __str__(self):
        return f"{self.nonlit} - {self.description[:40]} (due {self.deadline})"
