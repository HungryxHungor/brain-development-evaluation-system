import base64
from io import BytesIO

from django.db.models import Avg
from django.template.loader import render_to_string
from django.utils import timezone
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from xhtml2pdf import pisa

from assignments.models import DailyAssignment
from evaluations.models import Evaluation


class ProgressReportPdfError(Exception):
    pass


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


def build_progress_report_pdf(*, child, start_date, end_date, progress, school_name):
    chart_figure = Figure(figsize=(7.2, 2.5), dpi=150, facecolor="#ffffff")
    chart_axis = chart_figure.subplots()
    if progress["score_trend"]:
        trend_dates, trend_scores = zip(*progress["score_trend"])
        chart_axis.plot(
            [trend_date.strftime("%b %d") for trend_date in trend_dates],
            trend_scores,
            color="#1f5a85",
            marker="o",
            linewidth=2,
        )
        chart_axis.set_ylim(0, 10)
        chart_axis.set_ylabel("Average score (out of 10)")
        chart_axis.grid(axis="y", color="#dce4ec", linewidth=0.8)
    else:
        chart_axis.text(
            0.5,
            0.5,
            "No evaluated activities in this period",
            horizontalalignment="center",
            verticalalignment="center",
            color="#536273",
            transform=chart_axis.transAxes,
        )
        chart_axis.set_xticks([])
        chart_axis.set_yticks([])

    chart_axis.spines["top"].set_visible(False)
    chart_axis.spines["right"].set_visible(False)
    chart_figure.tight_layout()
    chart_buffer = BytesIO()
    FigureCanvasAgg(chart_figure).print_png(chart_buffer)
    chart_image = base64.b64encode(chart_buffer.getvalue()).decode("ascii")

    html = render_to_string(
        "reports/progress_report_pdf.html",
        {
            "school_name": school_name,
            "child": child,
            "start_date": start_date,
            "end_date": end_date,
            "generated_date": timezone.localdate(),
            "progress": progress,
            "trend_chart_data_uri": chart_image,
        },
    )
    pdf_buffer = BytesIO()
    result = pisa.CreatePDF(html, dest=pdf_buffer, encoding="utf-8")
    if result.err:
        raise ProgressReportPdfError("The progress report PDF could not be generated.")
    return pdf_buffer.getvalue()
