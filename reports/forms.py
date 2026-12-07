from django import forms

from accounts.forms import style_fields


class ReportDateForm(forms.Form):
    date = forms.DateField(
        label="Choose a date",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)
