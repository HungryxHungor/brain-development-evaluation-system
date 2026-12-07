from django import forms
from django.utils import timezone

from . import services
from .models import Child, Classroom


class BootstrapFormMixin:
    def _style_fields(self):
        for field in self.fields.values():
            widget = field.widget
            css = "form-select" if isinstance(widget, forms.Select) else "form-control"
            widget.attrs["class"] = f'{widget.attrs.get("class", "")} {css}'.strip()


def _user_label(user):
    return user.full_name or user.get_username()


class ClassroomForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Classroom
        fields = ["name", "age_group", "teacher"]

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if getattr(user, "role", None) == services.ADMIN:
            self.fields["teacher"].queryset = services.approved_teachers()
            self.fields["teacher"].label_from_instance = _user_label
        else:
            # Teachers cannot choose the owner; the view sets it to themselves.
            del self.fields["teacher"]
        self._style_fields()


class ChildForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Child
        fields = ["full_name", "date_of_birth", "classroom", "parent"]
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["classroom"].queryset = services.classrooms_for_user(user)
        self.fields["parent"].queryset = services.approved_parents(
            include_pk=self.instance.parent_id if self.instance.pk else None
        )
        self.fields["parent"].label_from_instance = _user_label
        self.fields["parent"].required = False
        self.fields["parent"].help_text = "Approved parent accounts only."
        self.fields["classroom"].help_text = "The child's age group comes from the classroom."
        self._style_fields()

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        if dob > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob