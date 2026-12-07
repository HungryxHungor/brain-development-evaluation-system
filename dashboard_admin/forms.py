from django import forms

from accounts.forms import style_fields
from accounts.models import ApprovalStatus, Role


class UserEditForm(forms.Form):
    full_name = forms.CharField(max_length=150, required=False, label="Full name")
    role = forms.ChoiceField(
        choices=[
            (Role.TEACHER.value, Role.TEACHER.label),
            (Role.PARENT.value, Role.PARENT.label),
        ],
        label="Role",
    )
    approval_status = forms.ChoiceField(choices=ApprovalStatus.choices, label="Approval status")

    def __init__(self, *args, target, **kwargs):
        super().__init__(*args, **kwargs)
        self.target = target
        self.initial = {
            "full_name": target.full_name,
            "role": target.role,
            "approval_status": target.approval_status,
        }
        if target.role == Role.ADMIN:
            # Administrator accounts: only the full name is editable.
            del self.fields["role"]
            del self.fields["approval_status"]
        style_fields(self)


class CategoryForm(forms.Form):
    name = forms.CharField(max_length=100, label="Category name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

class DateRangeForm(forms.Form):
    date_from = forms.DateField(
        required=False,
        label="From",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )
    date_to = forms.DateField(
        required=False,
        label="To",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )

    def clean(self):
        cleaned = super().clean()
        date_from, date_to = cleaned.get("date_from"), cleaned.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise forms.ValidationError("The 'From' date must not be after the 'To' date.")
        return cleaned