from django.db import models
from django.contrib.auth.models import User
from cases.models import Case, NonLitigation


class Document(models.Model):
    DOC_TYPES = [
        ("pleading", "Pleading"),
        ("evidence", "Evidence"),
        ("correspondence", "Correspondence"),
        ("court_order", "Court Order"),
        ("contract", "Contract"),
        ("other", "Other"),
    ]
    FIRM_CATEGORIES = [
        ("registration", "Registration & Compliance"),
        ("engagement_letter", "Engagement Letter"),
        ("contract", "Firm Contract"),
        ("policy", "Internal Policy"),
        ("financial", "Financial Document"),
        ("other", "Other"),
    ]
    PARTY_CHOICES = [
        ("our_filings", "Our Filings"),
        ("adverse_party", "Adverse Party"),
        ("court", "Court"),
        ("uncategorized", "Uncategorized"),
    ]
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="documents", null=True, blank=True)
    nonlit = models.ForeignKey(NonLitigation, on_delete=models.CASCADE, related_name="documents", null=True, blank=True)
    is_firm_document = models.BooleanField(default=False)
    firm_category = models.CharField(choices=FIRM_CATEGORIES, max_length=50, blank=True)
    title = models.CharField(max_length=200)
    doc_type = models.CharField(choices=DOC_TYPES, max_length=50)
    doc_type_other = models.CharField(max_length=200, blank=True)
    party = models.CharField(choices=PARTY_CHOICES, max_length=20, default="uncategorized")
    file = models.FileField(upload_to="documents/%Y/%m/")
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} - {self.case.case_number if self.case else (self.nonlit.project_title if self.nonlit else 'No case')}"

    def get_doc_type_display_full(self):
        if self.doc_type == "other" and self.doc_type_other:
            return self.doc_type_other
        return self.get_doc_type_display()

    def is_previewable(self):
        if not self.file:
            return False
        ext = self.file.name.split(".")[-1].lower() if "." in self.file.name else ""
        return ext in ["pdf", "jpg", "jpeg", "png", "gif"]
