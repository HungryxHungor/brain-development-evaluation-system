from django import forms

from children.models import AgeGroup

from .models import Activity, ActivityCategory


class ActivityForm(forms.ModelForm):
    category = forms.ModelChoiceField(queryset=ActivityCategory.objects.order_by("name"))

    class Meta:
        model = Activity
        fields = [
            "title", "description", "instructions", "materials", "objective",
            "category", "age_group", "difficulty", "est_minutes", "reference_url",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "instructions": forms.Textarea(attrs={"rows": 5}),
            "materials": forms.Textarea(attrs={"rows": 2}),
            "objective": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = css


class ActivityFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    category = forms.ModelChoiceField(
        queryset=ActivityCategory.objects.order_by("name"),
        required=False,
        empty_label="All categories",
    )
    age_group = forms.TypedChoiceField(
        choices=[("", "All ages")] + list(AgeGroup.choices),
        coerce=int,
        empty_value=None,
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["q"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Title or description"}
        )
        self.fields["category"].widget.attrs["class"] = "form-select"
        self.fields["age_group"].widget.attrs["class"] = "form-select"


class TeacherActivityForm(forms.ModelForm):
    category = forms.ModelChoiceField(
        queryset=ActivityCategory.objects.order_by("name"),
        empty_label="Select a category",
    )

    class Meta:
        model = Activity
        fields = [
            "title",
            "description",
            "instructions",
            "materials",
            "objective",
            "category",
            "age_group",
            "difficulty",
            "est_minutes",
            "reference_url",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "instructions": forms.Textarea(attrs={"rows": 4}),
            "materials": forms.Textarea(attrs={"rows": 2}),
            "objective": forms.Textarea(attrs={"rows": 2}),
        }
        help_texts = {
            "reference_url": "Optional. If you paste a link, the activity is marked as Internet-sourced.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reference_url"].required = False
        self.fields["materials"].required = False
        for name, field in self.fields.items():
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = css