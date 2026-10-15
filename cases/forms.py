from django import forms
from django.contrib.auth.models import User
from .models import Case, CaseNote
from clients.models import Client


class CaseForm(forms.ModelForm):
    client_mode = forms.ChoiceField(
        choices=[("existing", "Select Existing Client"), ("new", "Create New Client")],
        widget=forms.RadioSelect,
        initial="existing",
        required=False,
        label="Client"
    )
    existing_client = forms.ModelChoiceField(
        queryset=Client.objects.filter(is_active=True).order_by("first_name"),
        required=False,
        label="Select Client",
        empty_label="-- Choose a client --"
    )
    new_client_first_name = forms.CharField(max_length=100, required=False, label="First Name")
    new_client_last_name = forms.CharField(max_length=100, required=False, label="Last Name")
    new_client_email = forms.EmailField(required=False, label="Email")
    new_client_phone = forms.CharField(max_length=20, required=False, label="Phone Number")

    class Meta:
        model = Case
        fields = [
            "title", "description", "category", "status",
            "priority", "advocate", "court",
            "filing_date", "notes", "department",
            "court_rank", "court_rank_other", "judiciary_case_number",
            "upcoming_activity", "upcoming_activity_other", "upcoming_activity_date",
        ]
        widgets = {
            "filing_date": forms.DateInput(attrs={"type": "date"}),
            "upcoming_activity_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['filing_date'].required = False
        self.fields["advocate"].queryset = User.objects.filter(
            profile__role__in=["admin", "partner", "advocate"]
        ).order_by("first_name")
        self.fields["advocate"].label = "Assigned Advocate"
        self.fields["advocate"].required = False
        for field in self.fields.values():
            if not isinstance(field.widget, (forms.RadioSelect, forms.CheckboxInput)):
                field.widget.attrs.update({"class": "form-control"})
        self.fields["category"].widget.attrs.update({"class": "form-select"})
        self.fields["status"].widget.attrs.update({"class": "form-select"})
        self.fields["priority"].widget.attrs.update({"class": "form-select"})
        self.fields["advocate"].widget.attrs.update({"class": "form-select"})
        self.fields["existing_client"].widget.attrs.update({"class": "form-select"})
        self.fields["court_rank"].widget.attrs.update({"class": "form-select"})
        self.fields["upcoming_activity"].widget.attrs.update({"class": "form-select"})
        self.fields["department"].widget.attrs.update({"class": "form-select"})
        self.fields["filing_date"].required = False
        self.fields["upcoming_activity"].required = False
        self.fields["court_rank"].required = False

    def clean(self):
        cleaned_data = super().clean()
        mode = cleaned_data.get("client_mode", "existing")
        if mode == "new":
            if not cleaned_data.get("new_client_first_name"):
                self.add_error("new_client_first_name", "First name is required.")
            if not cleaned_data.get("new_client_last_name"):
                self.add_error("new_client_last_name", "Last name is required.")
        else:
            if not cleaned_data.get("existing_client"):
                self.add_error("existing_client", "Please select a client.")
        return cleaned_data

    def get_or_create_client(self):
        mode = self.cleaned_data.get("client_mode", "existing")
        if mode == "new":
            email = self.cleaned_data.get("new_client_email", "")
            first = self.cleaned_data.get("new_client_first_name")
            last = self.cleaned_data.get("new_client_last_name")
            phone = self.cleaned_data.get("new_client_phone", "")
            if email:
                client, _ = Client.objects.get_or_create(
                    email=email,
                    defaults={"first_name": first, "last_name": last, "phone": phone}
                )
            else:
                client = Client.objects.create(
                    first_name=first, last_name=last, phone=phone,
                    email=f"{first.lower()}.{last.lower()}@placeholder.com"
                )
            return client
        else:
            return self.cleaned_data.get("existing_client")


class CaseNoteForm(forms.ModelForm):
    class Meta:
        model = CaseNote
        fields = ["note"]
        widgets = {
            "note": forms.Textarea(attrs={
                "rows": 3,
                "class": "form-control",
                "placeholder": "Add a note about this case..."
            })
        }
