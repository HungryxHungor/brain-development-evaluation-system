from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import ApprovalStatus, Role, User
from .services import get_login_block_message


def style_fields(form):
    for field in form.fields.values():
        css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
        field.widget.attrs["class"] = f"{field.widget.attrs.get('class', '')} {css}".strip()


class RegistrationForm(UserCreationForm):
    full_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField(label="Email")
    role = forms.ChoiceField(
        label="I am registering as",
        choices=[
            (Role.TEACHER.value, Role.TEACHER.label),
            (Role.PARENT.value, Role.PARENT.label),
        ],
    )
    registration_note = forms.CharField(
        required=False,
        label="Note for the administrator (optional)",
        help_text="Parents: write your child's full name to help the admin link your account.",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "full_name", "email", "role", "registration_note")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]  # only TEACHER/PARENT can pass validation
        user.approval_status = ApprovalStatus.PENDING
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user


class ApprovedAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        message = get_login_block_message(user)
        if message:
            raise forms.ValidationError(message, code="not_approved")


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "email"]  # role, username and approval_status are never editable here
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
        }