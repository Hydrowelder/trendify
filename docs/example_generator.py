"""A complete `RecordGenerator` for the "Writing a Record Generator" user guide."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl

# --8<-- [start:generate_records]
# --8<-- [start:handle]
import trendify


def generate_records(workdir: Path) -> trendify.RecordList:
    """
    Reads this run's `results.csv` and returns examples of every plottable record type,
    plus a table.
    """
    records: trendify.RecordList = []
    df = pl.read_csv(workdir / "results.csv")
    # --8<-- [end:handle]
    run_label = workdir.name

    add_scatter_records(records, df)
    add_trace_records(records, df)
    add_axline_records(records)
    add_summary_point_records(records, df, run_label)
    add_histogram_records(records, df)
    add_table_entries_records(records, df, run_label)

    # Each plot below illustrates one feature, so only one run adds it. Every run's records
    # are drawn together, and 20 copies of a translucent region would stack up solid.
    if run_label == "0":
        add_axspan_records(records, df)
        add_shape_records(records, df)
        add_annotation_records(records, df)
        add_interpolation_records(records, df)
        add_shaded_line_records(records, df)
        add_fill_direction_records(records, df)
        add_fill_style_records(records)
        add_polar_records(records)

    for record in records:
        # render all as SVG instead of JPG
        if isinstance(record, trendify.Format2D):
            record.renderer = trendify.Vector()
    return records


# --8<-- [end:generate_records]


# --8<-- [start:scatter]
def add_scatter_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Maps the relationship between two channels for this run.

    `Scatter2D` plots every raw `(wave_1, wave_2)` coordinate pair from this run as an
    unconnected point, sharing one marker style.
    """
    trendify.Format2D(
        tags=["signature_correlation"], label_x="wave_1", label_y="wave_2"
    ).append_to_list(records)

    trendify.Scatter2D(
        tags=["signature_correlation"],
        x=df["wave_1"].to_numpy(),  # compatible with numpy arrays
        y=df["wave_2"].to_numpy(),
        marker=trendify.Marker(label="wave_1 vs. wave_2", symbol="x", size=10),
    ).append_to_list(records)


# --8<-- [end:scatter]


# --8<-- [start:traces]
def add_trace_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Plots the raw time-series data: one `Trace2D` per channel.

    Because they all share the "time_series" tag, every channel overlays on a single
    unified plot for easy visual comparison.
    """
    # Define line styles
    pens = {
        "wave_1": trendify.Pen(
            label="wave_1",
            color=trendify.Color.ROSE_500,
            zorder=10,
        ),
        "wave_2": trendify.Pen(
            label="wave_2",
            color=trendify.Color.SKY_500,
            zorder=20,
        ),
        "wave_3": trendify.Pen(
            label="wave_3",
            color=trendify.Color.AMBER_500,
            zorder=30,
        ),
    }

    # Loop over columns and add lines
    for column in ["wave_1", "wave_2", "wave_3"]:
        trendify.Trace2D(
            tags=["time_series"],
            x=df["time"].to_numpy(),
            y=df[column].to_numpy(),
            pen=pens[column],
        ).append_to_list(records)


# --8<-- [end:traces]


# --8<-- [start:axline]
def add_axline_records(records: trendify.RecordList) -> None:
    """
    Draws a zero-amplitude static baseline directly across the "time_series" plot.

    This showcases how static annotations like `AxLine` seamlessly layer on top of
    dynamically generated traces sharing the same plot target tag.
    """
    # Define a Format2D with a grid
    trendify.Format2D(
        tags=["time_series"],
        label_x="Time (s)",
        label_y="Signal Amplitude",
        grid=trendify.Grid.from_theme(trendify.GridTheme.MATLAB),
    ).append_to_list(records)

    trendify.AxLine(
        tags=["time_series"],
        value=-1.0,
        orientation=trendify.LineOrientation.HORIZONTAL,
        pen=trendify.Pen(color="gray", size=3, linestyle="--", label="baseline"),
    ).append_to_list(records)


# --8<-- [end:axline]


# --8<-- [start:point]
def add_summary_point_records(
    records: trendify.RecordList, df: pl.DataFrame, run_label: str
) -> None:
    """
    Aggregates one scalar summary per run.

    Unlike raw scatter data, each `Point2D` registers as an independent, hoverable entity.
    As multiple runs are processed, this plot populates a timeline of each run's `wave_1`
    mean across your entire batch history.
    """
    trendify.Format2D(
        tags=["run_means_tracking"], label_x="Run", label_y="wave_1 mean"
    ).append_to_list(records)

    trendify.Point2D(
        tags=["run_means_tracking"],
        x=run_label,
        y=df["wave_1"].to_numpy().mean(),
        marker=trendify.Marker(label="wave_1 run mean", size=20),
    ).append_to_list(records)


# --8<-- [end:point]


# --8<-- [start:histogram]
def add_histogram_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Bins one scalar summary per run into a histogram.

    This extracts the mean value of `wave_1` from the current run and bins it into a
    population histogram shared across all runs, letting you monitor its distribution
    across the batch.
    """
    trendify.Format2D(
        tags=["harmonic_mean_distribution"], label_x="wave_1 mean", label_y="Count"
    ).append_to_list(records)

    trendify.HistogramEntry(
        tags=["harmonic_mean_distribution"],
        value=df["wave_1"].to_numpy().mean(),
        style=trendify.HistogramStyle(label="wave_1 batch mean", bins=10),
    ).append_to_list(records)


# --8<-- [end:histogram]


# --8<-- [start:table]
def add_table_entries_records(
    records: trendify.RecordList, df: pl.DataFrame, run_label: str
) -> None:
    """
    Tabulates multi-channel performance parameters into structured comparative matrices.

    One `TableEntry` is constructed per channel column. Assigning a unique, distinct
    `row` per execution context (the run directory name) ensures cross-run values map
    into explicit comparative rows instead of overwriting a single `(row, col)` storage slot.
    """
    for column in ["wave_1", "wave_2", "wave_3"]:
        trendify.TableEntry(
            tags=["batch_means_table"],
            row=run_label,
            col=column,
            value=df[column].to_numpy().mean(),
            unit="m/s",
        ).append_to_list(records)


# --8<-- [end:table]


# --8<-- [start:axspan]
def add_axspan_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Shades an out-of-spec region and a window in time behind one run's `wave_1`.
    """
    trendify.Format2D(
        tags=["spec_limits"], label_x="Time (s)", label_y="wave_1"
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["spec_limits"],
        x=df["time"].to_numpy(),
        y=df["wave_1"].to_numpy(),
        pen=trendify.Pen(label="wave_1", color=trendify.Color.SLATE_700),
    ).append_to_list(records)

    # everything above the limit: with no `upper`, it runs to the top of the plot
    trendify.AxSpan(
        tags=["spec_limits"],
        orientation=trendify.LineOrientation.HORIZONTAL,
        lower=0.5,
        pen=trendify.Pen(label="out of spec", color=trendify.Color.RED_500),
    ).append_to_list(records)

    # a window in time, with no lines along its sides
    trendify.AxSpan(
        tags=["spec_limits"],
        orientation=trendify.LineOrientation.VERTICAL,
        lower=0.2,
        upper=0.35,
        pen=trendify.Pen(label="burn", color=trendify.Color.ORANGE_500, linestyle=None),
    ).append_to_list(records)


# --8<-- [end:axspan]


# --8<-- [start:shape]
def add_shape_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Draws regions over a scatter of `wave_1` against `wave_2`, one of each geometry.
    `equal_aspect` keeps the circle round.
    """
    tags: trendify.Tags = ["regions"]
    trendify.Format2D(
        tags=tags,
        label_x="wave_1",
        label_y="wave_2",
        equal_aspect=True,
        legend=trendify.Legend(
            loc=trendify.LegendLocation.UPPER_LEFT, bbox_to_anchor=(1.01, 1)
        ),
    ).append_to_list(records)

    trendify.Scatter2D(
        tags=tags,
        x=df["wave_1"].to_numpy(),
        y=df["wave_2"].to_numpy(),
        marker=trendify.Marker(label="samples", size=10, color="black"),
    ).append_to_list(records)

    trendify.Shape2D(
        tags=tags,
        shape=trendify.Rectangle(x0=-0.3, x1=0.3, y0=0.0, y1=0.22),
        pen=trendify.Pen(label="acceptance window", color=trendify.Color.GREEN_600),
        fill=trendify.FillStyle(hatch=trendify.HatchStyle.DIAGONAL),
    ).append_to_list(records)

    trendify.Shape2D(
        tags=tags,
        shape=trendify.Circle(x=0.55, y=0.5, radius=0.18),
        pen=trendify.Pen(label="target", color=trendify.Color.BLUE_600, linestyle="--"),
    ).append_to_list(records)

    trendify.Shape2D(
        tags=tags,
        shape=trendify.Ellipse(x=0.0, y=0.9, width=0.9, height=0.18),
        pen=trendify.Pen(label="spread", color=trendify.Color.VIOLET_600),
        fill=trendify.FillStyle(),  # a light tint of the outline color
    ).append_to_list(records)

    trendify.Shape2D(
        tags=tags,
        shape=trendify.Polygon(x=[-0.65, -0.35, -0.5], y=[0.35, 0.35, 0.68]),
        pen=trendify.Pen(label="keep out", color=trendify.Color.RED_600),
        fill=trendify.FillStyle(color="#DC262640"),
    ).append_to_list(records)


# --8<-- [end:shape]


# --8<-- [start:annotation]
def add_annotation_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Labels the peak of one run's `wave_1` with an arrow, and its first sample without one.
    """
    time = df["time"].to_numpy()
    wave = df["wave_1"].to_numpy()
    peak = int(wave.argmax())

    trendify.Format2D(
        tags=["annotated_peak"], label_x="Time (s)", lim_y=(None, 1.2)
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["annotated_peak"],
        x=time,
        y=wave,
        pen=trendify.Pen(label="wave_1", color=trendify.Color.SKY_600),
    ).append_to_list(records)

    trendify.Annotation2D(
        tags=["annotated_peak"],
        x=time[peak],
        y=wave[peak],
        text=f"peak: {wave[peak]:.2f}",
        offset=(40, 15),  # right and up from the point
        arrow=True,
        ha="left",
        background_color=trendify.Color.AMBER_200,
    ).append_to_list(records)

    trendify.Annotation2D(
        tags=["annotated_peak"],
        x=time[0],
        y=wave[0],
        text="start",
        ha="left",
        va="top",
    ).append_to_list(records)


# --8<-- [end:annotation]


# --8<-- [start:interpolation]
def add_interpolation_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Draws the first few samples of `wave_1` once with each `InterpMode`, stacked upward.
    """
    time = df["time"].head(12).to_numpy()
    wave = df["wave_1"].head(12).to_numpy()
    colors = [
        trendify.Color.SLATE_600,
        trendify.Color.ROSE_500,
        trendify.Color.AMBER_500,
        trendify.Color.EMERALD_600,
        trendify.Color.SKY_600,
        trendify.Color.VIOLET_600,
    ]

    trendify.Format2D(
        tags=["interpolation"],
        label_x="Time (s)",
        figure_width=8,
        legend=trendify.Legend(
            loc=trendify.LegendLocation.UPPER_LEFT, bbox_to_anchor=(1.01, 1)
        ),
    ).append_to_list(records)

    for level, (mode, color) in enumerate(zip(trendify.InterpMode, colors)):
        trendify.Trace2D(
            tags=["interpolation"],
            x=time,
            y=wave + 1.5 * level,
            interp=mode,
            pen=trendify.Pen(label=mode.name, color=color),
            marker=trendify.Marker(color=color, size=6),
        ).append_to_list(records)


# --8<-- [end:interpolation]


# --8<-- [start:shaded]
def add_shaded_line_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Shades under `wave_1` down to a constant, and draws a tolerance band around a copy of it.
    """
    time = df["time"].to_numpy()
    wave = df["wave_1"].to_numpy()

    trendify.Format2D(tags=["shaded_signal"], label_x="Time (s)").append_to_list(
        records
    )

    # shade from the line down to -1
    trendify.Trace2D(
        tags=["shaded_signal"],
        x=time,
        y=wave,
        fill=trendify.FillStyle(),
        fill_to=-1.0,
        pen=trendify.Pen(label="area to -1", color=trendify.Color.SKY_600),
    ).append_to_list(records)

    # a band with no line of its own: `fill_to` is a second curve
    trendify.Trace2D(
        tags=["shaded_signal"],
        x=time,
        y=wave + 2.2,
        fill_to=wave + 1.8,
        fill=trendify.FillStyle(color="#F9731640"),
        pen=trendify.Pen(linestyle=None, label="tolerance"),
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["shaded_signal"],
        x=time,
        y=wave + 2.0,
        pen=trendify.Pen(label="nominal", color=trendify.Color.ORANGE_600),
    ).append_to_list(records)


# --8<-- [end:shaded]


# --8<-- [start:fill_direction]
def add_fill_direction_records(records: trendify.RecordList, df: pl.DataFrame) -> None:
    """
    Shades everything outside a pair of limit curves, all the way to the edges of the plot.
    """
    time = df["time"].to_numpy()
    limit = 0.8 + 0.4 * time

    trendify.Format2D(
        tags=["limit_curves"],
        label_x="Time (s)",
        figure_width=8,
        legend=trendify.Legend(
            loc=trendify.LegendLocation.UPPER_LEFT, bbox_to_anchor=(1.01, 1)
        ),
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["limit_curves"],
        x=time,
        y=df["wave_1"].to_numpy(),
        pen=trendify.Pen(label="wave_1", color=trendify.Color.SLATE_700),
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["limit_curves"],
        x=time,
        y=limit,
        fill=trendify.FillStyle(),
        fill_to=trendify.FillDirection.UP,
        pen=trendify.Pen(label="upper limit", color=trendify.Color.RED_500),
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["limit_curves"],
        x=time,
        y=-limit,
        fill=trendify.FillStyle(hatch=trendify.HatchStyle.BACK_DIAGONAL),
        fill_to=trendify.FillDirection.DOWN,
        pen=trendify.Pen(label="lower limit", color=trendify.Color.BLUE_500),
    ).append_to_list(records)


# --8<-- [end:fill_direction]


# --8<-- [start:fill_style]
def add_fill_style_records(records: trendify.RecordList) -> None:
    """
    One rectangle per `HatchStyle`, and below them a plain color and a bare pattern.
    """
    tags: trendify.Tags = ["fill_styles"]
    pen = trendify.Pen(color=trendify.Color.INDIGO_600)
    trendify.Format2D(
        tags=tags, legend=None, lim_y=(-0.1, 2.35), figure_width=9, figure_height=3.5
    ).append_to_list(records)

    def swatch(x: float, y: float, name: str, fill: trendify.FillStyle) -> None:
        trendify.Shape2D(
            tags=tags,
            shape=trendify.Rectangle(x0=x, x1=x + 0.85, y0=y, y1=y + 0.8),
            pen=pen,
            fill=fill,
        ).append_to_list(records)
        trendify.Annotation2D(
            tags=tags, x=x + 0.425, y=y + 0.82, text=name, font_size=8
        ).append_to_list(records)

    for i, hatch in enumerate(trendify.HatchStyle):
        swatch(i, 1.2, hatch.name, trendify.FillStyle(hatch=hatch))

    # the last two digits of a hex color are its opacity
    swatch(0, 0, "color", trendify.FillStyle(color="#22C55E80"))
    # a pattern alone on a clear background, packed tighter
    swatch(
        1,
        0,
        "pattern only",
        trendify.FillStyle(
            color="none", hatch=trendify.HatchStyle.CROSS, hatch_density=3
        ),
    )


# --8<-- [end:fill_style]


# --8<-- [start:polar]
def add_polar_records(records: trendify.RecordList) -> None:
    """
    A three-lobed pattern on polar axes, with a reference circle and a shaded sector.
    """
    angle = np.linspace(0, 2 * np.pi, 200)

    trendify.Format2D(
        tags=["antenna"],
        plot_type=trendify.PlotType.POLAR,
        figure_width=6,
        figure_height=6,
        legend=trendify.Legend(loc=trendify.LegendLocation.LOWER_RIGHT),
    ).append_to_list(records)

    trendify.Trace2D(
        tags=["antenna"],
        x=angle,  # radians
        y=2 + np.sin(3 * angle),  # radius
        # a z-order above the polar grid, which would otherwise be drawn over the lines
        pen=trendify.Pen(
            label="gain", color=trendify.Color.SKY_600, size=1.5, zorder=3
        ),
    ).append_to_list(records)

    # a horizontal line is a circle of constant radius
    trendify.AxLine(
        tags=["antenna"],
        value=2.4,
        orientation=trendify.LineOrientation.HORIZONTAL,
        pen=trendify.Pen(
            label="requirement", color=trendify.Color.RED_500, size=1.5, zorder=3
        ),
    ).append_to_list(records)

    # a vertical span is a wedge between two angles
    trendify.AxSpan(
        tags=["antenna"],
        orientation=trendify.LineOrientation.VERTICAL,
        lower=np.pi,
        upper=1.25 * np.pi,
        pen=trendify.Pen(
            label="blind sector", color=trendify.Color.SLATE_500, linestyle=None
        ),
    ).append_to_list(records)


# --8<-- [end:polar]
