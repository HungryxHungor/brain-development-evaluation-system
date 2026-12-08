import base64
from io import BytesIO

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure


def build_score_chart_data_uri(score_trend):
    figure = Figure(figsize=(7.2, 2.8), dpi=150, facecolor="#ffffff")
    axis = figure.subplots()

    if score_trend:
        dates, scores = zip(*score_trend)
        axis.plot(
            [report_date.strftime("%b %d") for report_date in dates],
            scores,
            color="#1f6b78",
            marker="o",
            linewidth=2,
            markersize=4,
        )
        axis.set_ylim(0, 10)
        axis.set_ylabel("Average score")
        axis.set_xlabel("Report date")
        axis.grid(axis="y", color="#dce5e8", linewidth=0.7)
        axis.tick_params(axis="x", labelrotation=25)
    else:
        axis.text(
            0.5,
            0.5,
            "No evaluated activities in this report period",
            ha="center",
            va="center",
            color="#52636a",
            transform=axis.transAxes,
        )
        axis.set_axis_off()

    figure.tight_layout()
    image_buffer = BytesIO()
    FigureCanvasAgg(figure).print_png(image_buffer)
    encoded_image = base64.b64encode(image_buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded_image}"
