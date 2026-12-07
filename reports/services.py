from django.db.models import Avg

from assignments.models import DailyAssignment
from evaluations.models import Evaluation


def get_child_progress(child, start_date, end_date):
    """Return date-bounded progress metrics for a child."""
    assignments = DailyAssignment.objects.filter(
        child=child,
        date__range=(start_date, end_date),
    )
    evaluations = Evaluation.objects.filter(assignment__in=assignments)

    total_assigned = assignments.count()
    total_evaluated = evaluations.count()
    completion_rate = (
        round(total_evaluated / total_assigned * 100, 2) if total_assigned else 0
    )
    averages = evaluations.aggregate(
        average_score=Avg("score"),
        average_time_taken_sec=Avg("time_taken_sec"),
        average_attempts=Avg("attempts"),
    )

    category_scores = (
        evaluations.values("assignment__activity__category__name")
        .annotate(average_score=Avg("score"))
        .order_by("assignment__activity__category__name")
    )
    score_trend = (
        evaluations.values("assignment__date")
        .annotate(average_score=Avg("score"))
        .order_by("assignment__date")
    )
    latest_evaluations = evaluations.order_by("-evaluated_at", "-pk")

    return {
        "total_assigned": total_assigned,
        "total_evaluated": total_evaluated,
        "completion_rate": completion_rate,
        "average_score": (
            float(averages["average_score"]) if averages["average_score"] is not None else 0
        ),
        "average_score_per_category": {
            row["assignment__activity__category__name"]: float(row["average_score"])
            for row in category_scores
        },
        "score_trend": [
            (row["assignment__date"], float(row["average_score"]))
            for row in score_trend
        ],
        "average_time_taken_sec": (
            float(averages["average_time_taken_sec"])
            if averages["average_time_taken_sec"] is not None
            else 0
        ),
        "average_attempts": (
            float(averages["average_attempts"]) if averages["average_attempts"] is not None else 0
        ),
        "latest_observations": list(
            latest_evaluations.exclude(observations="").values_list("observations", flat=True)[:5]
        ),
        "latest_suggestions": list(
            latest_evaluations.exclude(suggestions="").values_list("suggestions", flat=True)[:5]
        ),
        "latest_home_activities": list(
            latest_evaluations.exclude(home_activity="").values_list("home_activity", flat=True)[:5]
        ),
    }
