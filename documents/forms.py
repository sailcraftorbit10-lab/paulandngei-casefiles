from django import forms
from .models import Document

class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "doc_type", "party", "file"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "doc_type": forms.Select(attrs={"class": "form-control"}),
            "party": forms.Select(attrs={"class": "form-control"}),
            "file": forms.FileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["party"].required = True
        self.fields["party"].choices = [c for c in Document.PARTY_CHOICES if c[0] != "uncategorized"] + [("uncategorized", "Uncategorized")]

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if file:
            ext = file.name.split(".")[-1].lower()
            allowed = ["pdf", "doc", "docx", "jpg", "jpeg", "png"]
            if ext not in allowed:
                raise forms.ValidationError("Only PDF, Word, and image files are allowed.")
        return file


class FirmDocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "firm_category", "file"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "firm_category": forms.Select(attrs={"class": "form-control"}),
            "file": forms.FileInput(attrs={"class": "form-control"}),
        }

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if file:
            ext = file.name.split(".")[-1].lower()
            allowed = ["pdf", "doc", "docx", "jpg", "jpeg", "png", "xlsx", "xls"]
            if ext not in allowed:
                raise forms.ValidationError("Only PDF, Word, Excel, and image files are allowed.")
        return file
