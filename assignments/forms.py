from django import forms
from django.utils import timezone
from .services import activities_for_teacher, children_for_teacher, classrooms_for_teacher
from .services import activities_for_teacher, children_for_teacher


class ActivityMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.title} (age {obj.age_group}, {obj.category.name})"


class AssignmentForm(forms.Form):
    child = forms.ModelChoiceField(
        queryset=None,
        empty_label="Select a child",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )
    activities = ActivityMultipleChoiceField(
        queryset=None,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        help_text="Choose 2 to 3 activities (maximum 3 per child per day).",
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher
        self.fields["child"].queryset = children_for_teacher(teacher)
        activity_qs = activities_for_teacher(teacher)

        if not self.is_bound:
            # Validate preselection from ?child= / ?activity= against owned querysets.
            child = None
            child_id = self.initial.get("child")
            if child_id:
                child = self.fields["child"].queryset.filter(pk=child_id).first()
            if child is None:
                self.initial.pop("child", None)
            else:
                activity_qs = activity_qs.filter(age_group=child.classroom.age_group)

            ids = self.initial.get("activities") or []
            self.initial["activities"] = list(
                activity_qs.filter(pk__in=ids).values_list("pk", flat=True)
            )

        self.fields["activities"].queryset = activity_qs


class ClassroomAssignmentForm(forms.Form):
    classroom = forms.ModelChoiceField(
        queryset=None,
        empty_label="Select a classroom",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )
    activities = ActivityMultipleChoiceField(
        queryset=None,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        help_text="Choose 2 to 3 activities. Children who already have too many for the day are skipped.",
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher
        self.fields["classroom"].queryset = classrooms_for_teacher(teacher)
        activity_qs = activities_for_teacher(teacher)

        if not self.is_bound:
            room = None
            room_id = self.initial.get("classroom")
            if room_id:
                room = self.fields["classroom"].queryset.filter(pk=room_id).first()
            if room is None:
                self.initial.pop("classroom", None)
            else:
                activity_qs = activity_qs.filter(age_group=room.age_group)

            ids = self.initial.get("activities") or []
            self.initial["activities"] = list(
                activity_qs.filter(pk__in=ids).values_list("pk", flat=True)
            )

        self.fields["activities"].queryset = activity_qs