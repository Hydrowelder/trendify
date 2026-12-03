"""
`SingleAxisFigure` (matplotlib) and `PlotlyFigure` (Plotly) wrap a figure/axes pair and know how
to apply a `Format2D`/`Grid` to it and save it to disk. These are the two rendering targets
every `PlottableData2D` subclass draws itself onto (`plot_to_ax` for matplotlib, `add_to_plotly`
for Plotly).
"""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self, cast

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import plotly.graph_objects as go
from matplotlib.colors import to_rgba
from matplotlib.ticker import FuncFormatter
from pydantic import ConfigDict

from trendify.base.helpers import Tag
from trendify.color import to_css_rgba
from trendify.formats.format2d import AngleUnit, AxisScale, PlottableData2D
from trendify.plotting._angles import axes_x, expect_degrees, pi_label, takes_degrees
from trendify.plotting._region import legend_handle

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from matplotlib.legend import Legend as MplLegend

    from trendify.formats.format2d import Format2D
    from trendify.styling.grid import Grid
    from trendify.styling.legend import Legend


__all__ = ["PlotlyFigure", "SingleAxisFigure"]

logger = logging.getLogger(__name__)

_CLEAR = "rgba(0,0,0,0)"

INHERIT_TEXT_COLOR = "trendify:inherit-text-color"
"""Matplotlib artist `gid` marking text with no color of its own, so it takes
`Format2D.text_color`."""

OVERLAY_META = "trendify:overlay"
"""Plotly trace `meta` marking a reference overlay with no metadata, which the viewer's
metadata filter leaves visible (see `metadata-filter.ts`)."""


def _numbers(values: Any) -> np.ndarray:
    """`values` as floats, or nothing for data that isn't numeric, such as categories."""
    if values is None:
        return np.empty(0)
    try:
        return np.asarray(values, dtype=float).ravel()
    except (TypeError, ValueError):
        return np.empty(0)


def _scale_alpha(color: Any, scale: float) -> tuple[float, float, float, float]:
    r, g, b, a = to_rgba(color)
    return (r, g, b, a * scale)


# This pipeline only ever renders headlessly (batch CLI/worker processes, no interactive
# window), so pin the backend explicitly before the first figure is ever created. Left
# unset, pyplot's lazy backend auto-selection probes for a live GUI display on the very
# first `plt.figure()` call (`matplotlib._c_internal_utils.display_is_valid`), which is a
# multi-second stall on some systems for a check whose answer we don't care about anyway.
matplotlib.use("Agg")


@dataclass
class SingleAxisFigure:
    """
    Data class storing a matlab figure and axis.  The stored tag data in this class is so-far unused.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    tag: Tag
    """Figure tag. Not yet used."""

    fig: Figure
    """Matplotlib figure."""

    ax: Axes
    """Matplotlib axis to which data will be plotted."""

    @classmethod
    def new(cls, tag: Tag, format2d: Format2D | None = None) -> Self:
        """
        Creates new figure and axis.  Returns new instance of this class.

        Args:
            tag (Tag): tag (not yet used)
            format2d (Format2D | None): the format that will be applied later. Needed up
                front for a polar plot, since the axes' projection is fixed at creation.

        Returns:
            (Type[Self]): New single axis figure

        """
        fig = plt.figure()
        polar = format2d is not None and format2d.is_polar
        ax = fig.add_subplot(1, 1, 1, projection="polar" if polar else None)
        if polar and format2d is not None and format2d.angle_unit == AngleUnit.DEGREES:
            expect_degrees(ax)
        return cls(
            tag=tag,
            fig=fig,
            ax=ax,
        )

    def apply_format(self, format2d: Format2D) -> Self:
        """
        Applies format to figure and axes labels and limits

        Args:
            format2d (Format2D): format information to apply to the single axis figure

        """
        polar = self.ax.name == "polar"
        degrees = polar and format2d.angle_unit == AngleUnit.DEGREES
        if format2d.is_polar != polar or takes_degrees(self.ax) != degrees:
            raise ValueError(
                "This figure doesn't match `Format2D.plot_type` and `angle_unit`. Create "
                "it with `SingleAxisFigure.new(tag, format2d)`."
            )

        if format2d.title_ax is not None:
            self.ax.set_title(format2d.title_ax)
        if format2d.title_fig is not None:
            suptitle = self.fig.suptitle(format2d.title_fig)
            if format2d.text_color is not None:
                suptitle.set_color(format2d.text_color)

        leg = None
        if format2d.legend is not None and format2d.legend.visible:
            with warnings.catch_warnings(action="ignore", category=UserWarning):
                handles, labels = self.ax.get_legend_handles_labels()
                by_label = dict(zip(labels, handles))
                if by_label:
                    sorted_items = sorted(by_label.items(), key=lambda item: item[0])
                    labels_sorted, handles_sorted = zip(*sorted_items)

                    kwargs = format2d.legend.to_kwargs()

                    leg = self.ax.legend(
                        handles=[legend_handle(h) for h in handles_sorted],
                        labels=labels_sorted,
                        bbox_to_anchor=format2d.legend.bbox_to_anchor,
                        **kwargs,
                    )
                    leg.set_zorder(level=format2d.legend.zorder)
                    self._color_legend(leg, format2d.legend, format2d)

        if format2d.label_x is not None:
            self.ax.set_xlabel(xlabel=format2d.label_x)
        if format2d.label_y is not None:
            self.ax.set_ylabel(ylabel=format2d.label_y)

        lower_x, upper_x = (axes_x(self.ax, value) for value in format2d.lim_x)
        self.ax.set_xlim(left=lower_x, right=upper_x)
        self.ax.set_ylim(bottom=format2d.lim_y[0], top=format2d.lim_y[1])

        # Setting a scale resets that axis' ticks, so a polar angle axis is left alone.
        if not polar:
            self.ax.set_xscale(format2d.scale_x.value)
        self.ax.set_yscale(format2d.scale_y.value)
        if polar and format2d.angle_labels == AngleUnit.RADIANS:
            self.ax.xaxis.set_major_formatter(FuncFormatter(pi_label))

        if format2d.grid is not None:
            self.apply_grid(format2d.grid)

        if format2d.equal_aspect:
            # Widening the limits would override fixed ones, so those reshape the box.
            if not format2d.has_limits:
                # Setting limits to `None` above still marked them fixed, which matplotlib
                # warns about when it then widens them.
                self.ax.set_autoscale_on(True)
            self.ax.set_aspect(
                "equal", adjustable="box" if format2d.has_limits else "datalim"
            )

        self._apply_colors(format2d)

        self.fig.set_size_inches(format2d.figure_width, format2d.figure_height)
        self.fig.tight_layout(rect=(0, 0.03, 1, 0.95))
        return self

    def _apply_colors(self, format2d: Format2D) -> None:
        if format2d.background_color is not None:
            self.fig.patch.set_facecolor(format2d.background_color)
        if format2d.has_background:
            # The axes patch sits on top of the figure patch, so it's cleared unless given
            # its own color: repeating a translucent figure color here would stack it and
            # make the plot area more opaque than the margins around it.
            plot_color = format2d.plot_background_color
            self.ax.patch.set_facecolor("none" if plot_color is None else plot_color)

        if format2d.text_color is not None:
            for text in (self.ax.title, self.ax.xaxis.label, self.ax.yaxis.label):
                text.set_color(format2d.text_color)
            self.ax.tick_params(which="both", labelcolor=format2d.text_color)
            for text in self.ax.texts:
                if text.get_gid() == INHERIT_TEXT_COLOR:
                    text.set_color(format2d.text_color)
                    arrow = getattr(text, "arrow_patch", None)
                    if arrow is not None:
                        arrow.set_color(format2d.text_color)

        if format2d.axis_color is not None:
            for spine in self.ax.spines.values():
                spine.set_edgecolor(format2d.axis_color)
            self.ax.tick_params(which="both", color=format2d.axis_color)

    @staticmethod
    def _color_legend(leg: MplLegend, legend: Legend, format2d: Format2D) -> None:
        frame = leg.get_frame()
        # `framealpha` is stored as a patch-wide alpha, which would override the alpha of
        # any color given, so it's cleared here and multiplied into each color instead.
        frame.set_alpha(None)
        face: Any = legend.facecolor
        if face is None:
            face = "none" if format2d.has_background else frame.get_facecolor()
        frame.set_facecolor(_scale_alpha(face, legend.framealpha))
        frame.set_edgecolor(_scale_alpha(legend.edgecolor, legend.framealpha))
        if format2d.text_color is not None:
            for text in (*leg.get_texts(), leg.get_title()):
                text.set_color(format2d.text_color)

    def apply_grid(self, grid: Grid) -> None:
        self.ax.set_axisbelow(True)

        # Major grid
        if grid.major.show:
            self.ax.grid(
                visible=True,
                which="major",
                color=grid.major.pen.color,
                linestyle=grid.major.pen.linestyle,
                linewidth=grid.major.pen.size,
                alpha=grid.major.pen.alpha,
                zorder=grid.zorder,
            )
        else:
            self.ax.grid(visible=False, which="major")

        # Minor ticks and grid
        if grid.enable_minor_ticks:
            self.ax.minorticks_on()
        else:
            self.ax.minorticks_off()

        if grid.minor.show:
            self.ax.grid(
                visible=True,
                which="minor",
                color=grid.minor.pen.color,
                linestyle=grid.minor.pen.linestyle,
                linewidth=grid.minor.pen.size,
                alpha=grid.minor.pen.alpha,
                zorder=grid.zorder,
            )
        else:
            self.ax.grid(visible=False, which="minor")

    def savefig(self, path: Path, dpi: int | None = None) -> Self:
        """
        Wrapper on matplotlib savefig method. Saves figure to given path, at the given `dpi`
        for raster output. `dpi` is meaningless for vector output (e.g. `.svg`), so `None`
        leaves it unset and matplotlib infers the format from `path`'s suffix either way.

        Returns:
            (Self): Returns self

        """
        logger.debug(f"Saving matplotlib figure for {self.tag = } to {path} ({dpi = })")
        is_jpeg = Path(path).suffix.lower() in (".jpg", ".jpeg")
        if is_jpeg and to_rgba(self.fig.patch.get_facecolor())[3] < 1:
            logger.warning(
                f"Background of {self.tag = } is translucent but JPEG has no alpha channel, "
                f"so it's blended against white in '{path}'. Use a '.png' or '.svg' "
                f"renderer to keep the transparency."
            )
        if dpi is not None:
            self.fig.savefig(path, dpi=dpi)
        else:
            self.fig.savefig(path)
        return self

    def __del__(self):
        """
        Closes stored matplotlib figure before deleting reference to object.
        """
        plt.close(self.fig)


@dataclass
class PlotlyFigure:
    """
    Data class storing a Plotly figure alongside the legend groups added to it so far.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    tag: Tag
    """Figure tag. Not yet used."""

    fig: go.Figure
    """Plotly figure."""

    legend_groups: set[str] = field(default_factory=set)
    """Legend group keys already added to `fig`, used to avoid duplicate legend entries when
    multiple records share a style."""

    format2d: Format2D | None = None
    """The format that will be applied, when known as records are added."""

    fixed_traces: set[int] = field(default_factory=set)
    """Indices into `fig.data` of traces whose own style the viewer's display settings must
    not override."""

    overlay_traces: set[int] = field(default_factory=set)
    """Indices into `fig.data` of reference overlays (shapes and the like), which are fixed
    traces that the viewer's metadata filter also leaves visible."""

    data_annotations: list[int] = field(default_factory=list)
    """Indices into `fig.layout.annotations` of annotations with a data coordinate."""

    open_sides: set[tuple[str, int]] = field(default_factory=set)
    """`(axis, direction)` pairs along which some region runs off the plot."""

    open_traces: set[int] = field(default_factory=set)
    """Indices into `fig.data` of traces that reach far past the data."""

    span_shapes: set[int] = field(default_factory=set)
    """Indices into `fig.layout.shapes` of `AxSpan` bands."""

    region_values: dict[str, list[float]] = field(default_factory=dict)
    """Real coordinates, per axis, of regions whose traces or shapes reach past them."""

    @classmethod
    def new(cls, tag: Tag, format2d: Format2D | None = None) -> Self:
        """
        Creates new figure and axis.  Returns new instance of this class.

        Args:
            tag (Tag): tag (not yet used)
            format2d (Format2D | None): the format that will be applied later. Needed up
                front for a polar plot, since it changes which traces records add.

        Returns:
            (Type[Self]): New single axis figure

        """
        fig = go.Figure()
        return cls(tag=tag, fig=fig, format2d=format2d)

    @property
    def polar(self) -> bool:
        """Whether records are drawn in polar coordinates."""
        return self.format2d is not None and self.format2d.is_polar

    @property
    def full_turn(self) -> float:
        """One full turn in the unit this figure's angles are given in."""
        return 2 * np.pi if self.format2d is None else self.format2d.full_turn

    def add_xy_trace(
        self,
        x: Any,
        y: Any,
        *,
        overlay: bool = False,
        fixed: bool = False,
        **properties: Any,
    ) -> None:
        """
        Adds a line, marker, or text trace in data coordinates: `go.Scatter`, or on a polar
        figure `go.Scatterpolar` with `x` as the angle and `y` as the radius.

        Args:
            x (Any): x values
            y (Any): y values
            overlay (bool): whether this is a reference overlay rather than data
            fixed (bool): whether the viewer's display settings must leave its style alone
                (implied by `overlay`)
            **properties (Any): other trace properties

        """
        index = len(cast(Any, self.fig.data))
        if overlay:
            self.overlay_traces.add(index)
        if overlay or fixed:
            self.fixed_traces.add(index)
        if self.format2d is None or not self.format2d.is_polar:
            self.fig.add_trace(go.Scatter(x=x, y=y, **properties))
            return
        properties.pop("zorder", None)  # polar traces have no z-order
        template = properties.get("hovertemplate")
        if template:
            properties["hovertemplate"] = template.replace(
                "x: %{x}", "angle: %{theta}"
            ).replace("y: %{y}", "radius: %{r}")
        self.fig.add_trace(
            go.Scatterpolar(
                theta=x, r=y, thetaunit=self.format2d.angle_unit.value, **properties
            )
        )

    def add_data_annotation(self, **properties: Any) -> None:
        """
        Adds a layout annotation placed in data coordinates (cartesian figures only). Pass
        `xref` or `yref` to place that one coordinate relative to the plot area instead.
        """
        self.data_annotations.append(len(cast(Any, self.fig.layout).annotations))
        self.fig.add_annotation(**{"xref": "x", "yref": "y", **properties})

    def add_span(
        self, axis: str, lower: float | None, upper: float | None, **properties: Any
    ) -> None:
        """
        Adds a band across a cartesian figure between two values along `axis` (`"x"` or
        `"y"`), as a layout shape spanning the whole plot area the other way. A bound of
        `None` runs off the plot.
        """
        self.add_region_values(axis, [v for v in (lower, upper) if v is not None])
        ends: dict[str, float] = {}
        for key, value, direction in (("0", lower, -1), ("1", upper, 1)):
            if value is None:
                value = self.open_end(axis, direction)
                self.add_open_side(axis, direction)
            ends[axis + key] = value
        self.span_shapes.add(len(cast(Any, self.fig.layout).shapes))
        add = self.fig.add_hrect if axis == "y" else self.fig.add_vrect
        add(**ends, **properties)

    def add_region_values(self, axis: str, values: Any) -> None:
        """Records real coordinates along `axis` of a region that reaches past them."""
        numbers = _numbers(values)
        self.region_values.setdefault(axis, []).extend(
            numbers[np.isfinite(numbers)].tolist()
        )

    def add_open_side(self, axis: str, direction: int, *, trace: bool = False) -> None:
        """
        Notes that a region runs off the plot along `axis`, toward `direction` (`1` or
        `-1`). With `trace`, the next trace added is the one that does.
        """
        self.open_sides.add((axis, direction))
        if trace:
            self.open_traces.add(len(cast(Any, self.fig.data)))

    def _is_log(self, axis: str) -> bool:
        if self.format2d is None:
            return False
        scale = self.format2d.scale_x if axis == "x" else self.format2d.scale_y
        return scale == AxisScale.LOG

    def extent(self, axis: str) -> tuple[float, float]:
        """
        Smallest and largest real coordinate along `axis` (`"x"` or `"y"`) of what's on a
        cartesian figure, ignoring the far ends of regions that run off the plot.
        """
        found = [_numbers(self.region_values.get(axis, []))]
        histogram_count = 0
        for index, trace in enumerate(cast(Any, self.fig.data)):
            if index in self.open_traces:
                continue
            found.append(_numbers(getattr(trace, axis, None)))
            if trace.type == "histogram":
                histogram_count += len(trace.x)
        if axis == "y" and histogram_count:
            # Plotly does the binning, so the most any bar could hold stands in.
            found.append(np.array([0.0, histogram_count]))
        layout = cast(Any, self.fig.layout)
        for index, shape in enumerate(layout.shapes):
            if index not in self.span_shapes and getattr(shape, f"{axis}ref") == axis:
                found.append(
                    _numbers([getattr(shape, f"{axis}0"), getattr(shape, f"{axis}1")])
                )
        for index in self.data_annotations:
            annotation = layout.annotations[index]
            if getattr(annotation, f"{axis}ref") == axis:
                found.append(_numbers([getattr(annotation, axis)]))
        values = np.concatenate(found)
        values = values[np.isfinite(values)]
        if self._is_log(axis):
            values = values[values > 0]
            return (
                (float(values.min()), float(values.max()))
                if values.size
                else (1.0, 10.0)
            )
        if not values.size:
            return (0.0, 1.0)
        return (float(values.min()), float(values.max()))

    def open_end(self, axis: str, direction: int) -> float:
        """
        A coordinate far past the data toward `direction` along `axis`, standing in for
        infinity, which Plotly has no way to express.
        """
        low, high = self.extent(axis)
        if self._is_log(axis):
            return high * 1e30 if direction > 0 else low * 1e-30
        reach = 100 * ((high - low) or abs(high) or 1.0)
        return high + reach if direction > 0 else low - reach

    def _limit_autorange(self) -> None:
        """Keeps Plotly's automatic axis ranges from following the far ends of regions."""
        for axis in {axis for axis, _ in self.open_sides}:
            low, high = self.extent(axis)
            # Both sides are capped: Plotly pads in proportion to the whole span it saw, so
            # one far end would otherwise push the opposite limit away from the data too.
            if self._is_log(axis):
                pad = (high / low) ** 0.06 if high > low else 10**0.5
                bounds = dict(clipmin=low / pad, clipmax=high * pad)
            else:
                pad = 0.06 * (high - low) if high > low else 1.0
                bounds = dict(clipmin=low - pad, clipmax=high + pad)
            self.fig.update_layout({f"{axis}axis": {"autorangeoptions": bounds}})

    def anchor_autorange(self) -> None:
        """
        Plotly ranges its axes from traces, so a cartesian figure holding only lines, bands,
        or text gets an invisible trace covering them.
        """
        if self.polar or len(cast(Any, self.fig.data)):
            return
        x, y = self.extent("x"), self.extent("y")
        self.add_xy_trace(
            list(x),
            list(y),
            overlay=True,
            mode="markers",
            marker=dict(opacity=0),
            hoverinfo="skip",
            showlegend=False,
        )

    def move_traces_to_back(self, start: int) -> None:
        """Moves the traces from index `start` onward behind all the others."""
        data = list(cast(Any, self.fig.data))
        order = [*range(start, len(data)), *range(start)]
        self.fig.data = [data[i] for i in order]
        moved = {old: new for new, old in enumerate(order)}
        self.fixed_traces = {moved[i] for i in self.fixed_traces}
        self.overlay_traces = {moved[i] for i in self.overlay_traces}
        self.open_traces = {moved[i] for i in self.open_traces}

    def radial_span(self) -> tuple[float, float]:
        """
        Inner and outer radius of a polar figure, from `Format2D.lim_y` where set and
        otherwise from the traces added so far.
        """
        radii = np.concatenate(
            [np.empty(0)]
            + [np.asarray(trace.r, dtype=float) for trace in cast(Any, self.fig.data)]
        )
        radii = radii[np.isfinite(radii)]
        log = self.format2d is not None and self.format2d.scale_y == AxisScale.LOG
        if log:
            radii = radii[radii > 0]
        lower, upper = (None, None) if self.format2d is None else self.format2d.lim_y
        if upper is None:
            upper = float(radii.max()) if radii.size else 1.0
        if lower is None:
            lowest = float(radii.min()) if radii.size else upper / 10
            lower = lowest if log else min(0.0, lowest)
        return lower, upper

    def apply_format(self, format2d: Format2D) -> Self:
        """
        Applies format to Plotly figure layout including axes labels and limits

        Args:
            format2d (Format2D): format information to apply to the figure

        """
        if format2d.is_polar != self.polar:
            raise ValueError(
                "This figure's coordinates don't match `Format2D.plot_type`. Create it "
                "with `PlotlyFigure.new(tag, format2d)`."
            )
        layout_updates: dict[str, Any] = {}

        # `title_fig` maps to Plotly's main `title.text` (matches matplotlib's
        # `fig.suptitle`); `title_ax` maps to Plotly's `title.subtitle.text` (matches
        # matplotlib's `ax.set_title` sitting just below it), rather than concatenating
        # both into one string.
        title: dict[str, Any] = {}
        if format2d.title_fig is not None:
            title["text"] = format2d.title_fig
        if format2d.title_ax is not None:
            title["subtitle"] = {"text": format2d.title_ax}
        if title:
            layout_updates["title"] = title

        if not self.polar:
            layout_updates.update(self._cartesian_axes(format2d))

        # Set legend
        legend = format2d.legend
        legend_updates: dict[str, Any] = {}
        if legend is not None:
            layout_updates["showlegend"] = legend.visible
            legend_updates = dict(
                title=legend.title,
                bordercolor=to_css_rgba(legend.edgecolor, legend.framealpha),
                **legend.plotly_location,
            )
        # Plotly's legend box defaults to the paper color, so over a custom background it's
        # cleared unless given its own color: a translucent one would otherwise stack.
        if legend is not None and legend.facecolor is not None:
            legend_updates["bgcolor"] = to_css_rgba(legend.facecolor, legend.framealpha)
        elif format2d.has_background:
            legend_updates["bgcolor"] = _CLEAR
        if legend_updates:
            layout_updates["legend"] = legend_updates

        # Set colors, layered the same way as on the matplotlib figure
        if format2d.background_color is not None:
            layout_updates["paper_bgcolor"] = to_css_rgba(format2d.background_color)
        plot_color: str | None = None
        if format2d.plot_background_color is not None:
            plot_color = to_css_rgba(format2d.plot_background_color)
        elif format2d.background_color is not None:
            plot_color = _CLEAR
        if format2d.text_color is not None:
            layout_updates["font"] = {"color": to_css_rgba(format2d.text_color)}

        if self.polar:
            layout_updates["polar"] = self._polar_axes(format2d, plot_color)
        elif plot_color is not None:
            layout_updates["plot_bgcolor"] = plot_color

        if format2d.equal_aspect:
            yaxis = layout_updates.setdefault("yaxis", {})
            yaxis.update(scaleanchor="x", scaleratio=1)
            if format2d.has_limits:  # reshape the plot area rather than move the limits
                yaxis["constrain"] = "domain"
                layout_updates.setdefault("xaxis", {})["constrain"] = "domain"

        # Apply grid if specified
        if format2d.grid is not None and not self.polar:
            self.apply_grid(format2d.grid)

        # Update layout
        self.fig.update_layout(**layout_updates)

        if self.polar:
            # Plotly's angle axis has no title of its own.
            if format2d.label_x is not None:
                self.fig.add_annotation(
                    text=format2d.label_x,
                    xref="paper",
                    yref="paper",
                    x=0.5,
                    y=0,
                    yshift=-20,
                    yanchor="top",
                    showarrow=False,
                )
            return self

        self._place_annotations_on_log_axes(format2d)
        if format2d.axis_color is not None:
            color = to_css_rgba(format2d.axis_color)
            # Plotly draws no axis lines or tick marks by default, so they're switched on to
            # have something to color, boxed in on all four sides like the matplotlib axes.
            axis: dict[str, Any] = {
                "showline": True,
                "mirror": True,
                "linecolor": color,
                "ticks": "outside",
                "tickcolor": color,
            }
            if format2d.grid is not None and format2d.grid.enable_minor_ticks:
                axis["minor"] = {"ticks": "outside", "tickcolor": color}
            self.fig.update_xaxes(**axis)
            self.fig.update_yaxes(**axis)
        return self

    def _polar_axes(self, format2d: Format2D, plot_color: str | None) -> dict[str, Any]:
        """Plotly's `layout.polar` for `format2d`."""
        radial: dict[str, Any] = {"type": format2d.scale_y.value}
        angular: dict[str, Any] = {"thetaunit": format2d.angle_labels.value}
        if format2d.label_y is not None:
            radial["title"] = {"text": format2d.label_y}
        if format2d.lim_y != (None, None):
            log = format2d.scale_y == AxisScale.LOG
            radial["range"] = [
                float(np.log10(v)) if log and v is not None else v
                for v in format2d.lim_y
            ]
        for axis in (radial, angular):
            if format2d.grid is not None:
                major = format2d.grid.major
                axis["showgrid"] = major.show
                if major.show:
                    axis["gridcolor"] = major.pen.rgba
                    axis["gridwidth"] = major.pen.size
                    axis["griddash"] = major.pen._convert_linestyle_to_plotly()
            if format2d.axis_color is not None:
                axis["linecolor"] = axis["tickcolor"] = to_css_rgba(format2d.axis_color)

        polar: dict[str, Any] = {"radialaxis": radial, "angularaxis": angular}
        start, end = format2d.lim_x
        if start is not None and end is not None:
            if format2d.angle_unit == AngleUnit.RADIANS:
                start, end = np.rad2deg([start, end])
            polar["sector"] = [float(start), float(end)]
        if plot_color is not None:
            polar["bgcolor"] = plot_color
        return polar

    def _place_annotations_on_log_axes(self, format2d: Format2D) -> None:
        """Plotly takes an annotation's position on a log axis as a power of ten."""
        for index in self.data_annotations:
            annotation = cast(Any, self.fig.layout).annotations[index]
            for axis, scale in (("x", format2d.scale_x), ("y", format2d.scale_y)):
                # A coordinate relative to the plot area isn't on the axis' scale.
                if scale != AxisScale.LOG or annotation[f"{axis}ref"] != axis:
                    continue
                value = annotation[axis]
                if value > 0:
                    annotation[axis] = float(np.log10(value))
                else:  # a log axis has no place for it
                    annotation.visible = False

    def _cartesian_axes(self, format2d: Format2D) -> dict[str, Any]:
        """Plotly's `layout.xaxis`/`layout.yaxis` titles, ranges, and scales."""
        layout_updates: dict[str, Any] = {}

        # Set axis labels
        if format2d.label_x is not None:
            layout_updates["xaxis"] = cast(dict[str, Any], {"title": format2d.label_x})
        if format2d.label_y is not None:
            layout_updates["yaxis"] = cast(dict[str, Any], {"title": format2d.label_y})

        # Set axis ranges
        def _log10(v: float | None) -> float | None:
            return None if v is None else float(np.log10(v))

        if format2d.lim_x[0] is not None or format2d.lim_x[1] is not None:
            if "xaxis" not in layout_updates:
                layout_updates["xaxis"] = cast(dict[str, Any], {})

            if format2d.scale_x == AxisScale.LOG:
                layout_updates["xaxis"]["range"] = [
                    _log10(format2d.lim_x[0]),
                    _log10(format2d.lim_x[1]),
                ]
            elif format2d.scale_x == AxisScale.LINEAR:
                # Deliberately checks LINEAR explicitly rather than falling through an
                # unconditional else, so a third AxisScale value can't silently reuse the
                # log-scaled range below.
                layout_updates["xaxis"]["range"] = [
                    format2d.lim_x[0],
                    format2d.lim_x[1],
                ]

        if format2d.lim_y[0] is not None or format2d.lim_y[1] is not None:
            if "yaxis" not in layout_updates:
                layout_updates["yaxis"] = cast(dict[str, Any], {})
            if format2d.scale_y == AxisScale.LOG:
                layout_updates["yaxis"]["range"] = [
                    _log10(format2d.lim_y[0]),
                    _log10(format2d.lim_y[1]),
                ]
            elif format2d.scale_y == AxisScale.LINEAR:
                # Same reasoning as the x-axis branch above.
                layout_updates["yaxis"]["range"] = [
                    format2d.lim_y[0],
                    format2d.lim_y[1],
                ]

        # Set axis scales
        if format2d.scale_x is not None:
            if "xaxis" not in layout_updates:
                layout_updates["xaxis"] = cast(dict[str, Any], {})
            layout_updates["xaxis"]["type"] = format2d.scale_x.value

        if format2d.scale_y is not None:
            if "yaxis" not in layout_updates:
                layout_updates["yaxis"] = cast(dict[str, Any], {})
            layout_updates["yaxis"]["type"] = format2d.scale_y.value

        return layout_updates

    def apply_grid(self, grid: Grid) -> None:
        """
        Applies grid settings to the Plotly figure

        Args:
            grid (Grid): Grid configuration to apply

        """
        # Major grid

        xaxis_updates = {
            "showgrid": grid.major.show,
            "gridcolor": grid.major.pen.rgba if grid.major.show else None,
            "gridwidth": grid.major.pen.size if grid.major.show else None,
            "griddash": "solid" if grid.major.pen.linestyle == "-" else "dash",
        }

        yaxis_updates = {
            "showgrid": grid.major.show,
            "gridcolor": grid.major.pen.rgba if grid.major.show else None,
            "gridwidth": grid.major.pen.size if grid.major.show else None,
            "griddash": "solid" if grid.major.pen.linestyle == "-" else "dash",
        }

        # Minor ticks and grid
        if grid.enable_minor_ticks:
            xaxis_updates["minor"] = {
                "showgrid": grid.minor.show,
                "gridcolor": grid.minor.pen.rgba if grid.minor.show else None,
                "gridwidth": grid.minor.pen.size if grid.minor.show else None,
                "griddash": "solid" if grid.minor.pen.linestyle == "-" else "dash",
            }
            yaxis_updates["minor"] = {
                "showgrid": grid.minor.show,
                "gridcolor": grid.minor.pen.rgba if grid.minor.show else None,
                "gridwidth": grid.minor.pen.size if grid.minor.show else None,
                "griddash": "solid" if grid.minor.pen.linestyle == "-" else "dash",
            }

        self.fig.update_xaxes(**xaxis_updates)
        self.fig.update_yaxes(**yaxis_updates)

    def add_record(self, record: PlottableData2D) -> PlotlyFigure:
        """
        Add a record to the figure. Every trace `record.add_to_plotly` adds (there's always at
        most one -- `AxLine` adds none, since it renders as a layout shape instead) gets
        `record.metadata` attached as its Plotly `meta` attribute: not rendered by Plotly
        itself, but present verbatim in `to_plotly_json()`'s output, which is how the viewer's
        `/api/plot` response lets the dashboard filter traces by metadata client-side without
        a separate endpoint or a schema change (see `viewer/templates/.../metadata-filter.ts`).

        Args:
            record (PlottableData2D): Record to add to figure

        Returns:
            Self: Returns self for method chaining

        """
        # `fig.data`'s dynamically-generated attributes defeat pyright's static analysis here
        # the same way `fig.layout`'s do in test_figure.py's `_layout` helper -- `Any` is a
        # deliberate, narrow escape hatch at this one boundary, not a blanket opt-out. Read
        # fresh (not cached across `add_to_plotly`): `fig.data` is an immutable tuple, so
        # `add_trace` rebinds it to a new, longer one rather than mutating in place.
        n_before = len(cast(Any, self.fig.data))
        record.add_to_plotly(self)
        for index in range(n_before, len(cast(Any, self.fig.data))):
            if record.metadata:
                cast(Any, self.fig.data)[index].meta = record.metadata
            elif index in self.overlay_traces:
                cast(Any, self.fig.data)[index].meta = OVERLAY_META
        self._limit_autorange()
        return self
