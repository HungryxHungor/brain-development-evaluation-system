from django import forms

from accounts.forms import style_fields

from .models import Evaluation


class AssignmentDateForm(forms.Form):
    date = forms.DateField(
        label="Assignment date",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


class EvaluationForm(forms.ModelForm):
    class Meta:
        model = Evaluation
        fields = (
            "score",
            "time_taken_sec",
            "attempts",
            "completion_status",
            "observations",
            "developmental_objective",
            "suggestions",
            "home_activity",
        )
        widgets = {
            "observations": forms.Textarea(attrs={"rows": 3}),
            "developmental_objective": forms.Textarea(attrs={"rows": 3}),
            "suggestions": forms.Textarea(attrs={"rows": 3}),
            "home_activity": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["score"].widget.attrs.update({"min": 0, "max": 10, "step": 1})
        self.fields["time_taken_sec"].widget.attrs.update({"min": 0, "step": 1})
        self.fields["attempts"].widget.attrs.update({"min": 1, "step": 1})
        style_fields(self)
