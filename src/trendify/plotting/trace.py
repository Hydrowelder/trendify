"""
`Trace2D`: an xy line built from flat `x`/`y` arrays, styled with a `Pen`, and optionally
marked at intervals with a single shared `Marker` (mirroring matplotlib's native
`markevery`).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Self

import numpy as np
from pydantic import ConfigDict, model_validator

from trendify.base.pen import Pen
from trendify.formats.format2d import AxisScale, XYData
from trendify.plotting._angles import axes_vertices
from trendify.plotting._region import add_painted, add_region, pin
from trendify.plotting.figure import PlotlyFigure
from trendify.styling.fill import FillDirection, FillStyle
from trendify.styling.interp import InterpMode
from trendify.styling.marker import Marker
from trendify.typing import VecN

if TYPE_CHECKING:
    from matplotlib.axes import Axes

__all__ = ["Trace2D"]

logger = logging.getLogger(__name__)


class Trace2D(XYData):
    """An xy line, optionally marked at intervals and shaded to a baseline or second curve."""

    model_config = ConfigDict(extra="forbid")

    x: VecN
    """x values"""

    y: VecN
    """y values"""

    pen: Pen = Pen()
    """Style and label information for drawing to matplotlib axes. Only the label information
    is used in Grafana. Eventually style information will be used in Grafana."""

    interp: InterpMode = InterpMode.LINEAR
    """How the line is drawn between points: straight, a smooth spline, or steps."""

    marker: Marker | None = None
    """Shared marker style drawn along the line (e.g. one marker every `markevery` points).
    `None` draws a plain line with no markers."""

    markevery: int | None = None
    """Draw a marker every Nth point when `marker` is set (passed straight through to
    matplotlib's `Axes.plot(markevery=...)`); `None` marks every point."""

    fill: FillStyle | None = None
    """Shades the region between the line and `fill_to` in this style. `None` shades
    nothing. With `pen=Pen(linestyle=None)` only the shading is drawn."""

    fill_to: FillDirection | float | VecN = 0.0
    """The other edge of the shaded region: a constant y value, one y value per x to shade
    the band between two curves, or a `FillDirection` to shade all the way up, down, left,
    or right to the edge of the plot. Only used when `fill` is set."""

    @model_validator(mode="after")
    def _fill_to_matches_x(self) -> Self:
        if np.ndim(self.fill_to) and np.size(self.fill_to) != len(self.x):
            raise ValueError(
                "`fill_to` needs one value per x value, or a single number"
            )
        return self

    @property
    def draws_only_fill(self) -> bool:
        """Whether this trace is just shading, with neither a line nor markers."""
        return self.fill is not None and not self.pen.has_line and self.marker is None

    def fill_outlines(self) -> list[np.ndarray]:
        """
        Returns:
            (list[np.ndarray]): one closed `(N, 2)` outline of the shaded region for each
                unbroken stretch of data, since a gap in the data splits the shading.
                With a `FillDirection` as `fill_to`, the far side is at `±inf`.

        """
        x = np.asarray(self.x, dtype=float)
        y = np.asarray(self.y, dtype=float)
        direction = self.fill_to if isinstance(self.fill_to, FillDirection) else None
        base = np.broadcast_to(
            np.asarray(0.0 if direction else self.fill_to, dtype=float), x.shape
        )
        finite = np.isfinite(x) & np.isfinite(y) & np.isfinite(base)
        # `(start, stop)` of each run of finite points
        edges = np.diff(np.concatenate(([False], finite, [False])))
        outlines = []
        for start, stop in np.flatnonzero(edges).reshape(-1, 2):
            if stop - start < 2:
                continue
            upper, _ = self.interp.interpolate(x[start:stop], y[start:stop])
            if direction is None:
                lower, _ = self.interp.interpolate(x[start:stop], base[start:stop])
                far_side = lower[::-1]
            else:
                column, infinity = direction.toward
                far_side = upper[[-1, 0]]
                far_side[:, column] = infinity
            outlines.append(np.vstack([upper, far_side, upper[:1]]))
        return outlines

    def plot_to_ax(self, ax: Axes) -> None:
        """
        Plots xy data from trace to a matplotlib axes object.

        Args:
            ax (Axes): axes to which xy data should be plotted

        """
        self.plot_fill(ax)
        self.plot_line(ax)

    def plot_fill(self, ax: Axes) -> None:
        """
        Draws just the shaded region, if any.

        Args:
            ax (Axes): axes to draw onto

        """
        if self.fill is None:
            return
        outlines = [axes_vertices(ax, o) for o in self.fill_outlines()]
        if not outlines:
            return
        add_painted(
            lambda **properties: add_region(ax, outlines, **properties),
            self.fill.patch_kwargs(self.pen.color),
            edgecolor="none",
            linewidth=0,
            zorder=self.pen.zorder,
            # The line carries the legend entry, unless there is none.
            label=self.pen.label if self.draws_only_fill else None,
        )

    def plot_line(self, ax: Axes) -> None:
        """
        Draws the line and markers, without any shading.

        Args:
            ax (Axes): axes to draw onto

        """
        if self.draws_only_fill:
            return
        vertices, stride = self.interp.interpolate(self.x, self.y)
        kwargs = self.pen.as_scatter_plot_kwargs()
        if self.marker is not None:
            kwargs["marker"] = self.marker.symbol
            kwargs["markersize"] = self.marker.size
            kwargs["markerfacecolor"] = self.marker.color
            kwargs["markeredgecolor"] = self.marker.color
            # Counted in data points, skipping the vertices interpolation adds between.
            kwargs["markevery"] = stride * (
                self.markevery if self.markevery is not None else 1
            )
        vertices = axes_vertices(ax, vertices)
        ax.plot(vertices[:, 0], vertices[:, 1], **kwargs)

    def add_to_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        legend_key = (
            f"{self.pen.label}_{self.pen.color}_{self.pen._convert_linestyle_to_plotly()}"
            if self.pen
            else None
        )
        # Prepare metadata for the tooltip
        metadata_html = (
            "<br>".join([f"{key}: {value}" for key, value in self.metadata.items()])
            if self.metadata
            else ""
        )

        # Define hovertemplate for the tooltip
        hovertemplate = (
            f"<b>{self.pen.label if self.pen else ''}</b><br>"
            "x: %{x}<br>"
            "y: %{y}<br>"
            f"{metadata_html}<extra></extra>"
        )

        # `markevery` (subsampling markers along the line) has no direct Plotly equivalent
        # for a single trace, so Plotly renders a marker at every point when `marker` is set.
        mode_parts = []
        if self.pen.linestyle is not None:
            mode_parts.append("lines")
        if self.marker is not None:
            mode_parts.append("markers")

        if self.fill is not None:
            self._add_fill_to_plotly(plotly_figure, legend_key)
        if self.draws_only_fill:
            return plotly_figure

        x, y = self.x, self.y
        marker_size = self.marker.size if self.marker else None
        line_shape = None
        if self.interp != InterpMode.LINEAR:
            if plotly_figure.polar and self.interp != InterpMode.SPLINE:
                # Polar traces only offer linear and spline, so steps are sent as vertices,
                # with markers sized away everywhere but on the data points.
                vertices, stride = self.interp.interpolate(x, y)
                x, y = vertices[:, 0], vertices[:, 1]
                if marker_size is not None:
                    on_data = np.arange(len(vertices)) % stride == 0
                    marker_size = np.where(on_data, marker_size, 0)
            else:
                line_shape = self.interp.value

        plotly_figure.add_xy_trace(
            x,
            y,
            name=self.pen.label if self.pen else None,
            mode="+".join(mode_parts) if mode_parts else "lines",
            line=dict(
                color=self.pen.rgba if self.pen else None,
                width=self.pen.size if self.pen else None,
                dash=self.pen._convert_linestyle_to_plotly() if self.pen else None,
                shape=line_shape,
            ),
            marker=dict(
                color=self.marker.rgba if self.marker else self.pen.rgba,
                size=marker_size,
                symbol=self.marker.plotly_symbol if self.marker else None,
            ),
            zorder=int(self.pen.zorder),
            hovertemplate=hovertemplate,
            hoverlabel=dict(
                bgcolor=(self.pen.rgba if self.pen else None),
                font=dict(color=self.pen.get_contrast_color()),
            ),
            legendgroup=legend_key,
            showlegend=(
                True if legend_key not in plotly_figure.legend_groups else False
            ),
        )

        if legend_key and legend_key not in plotly_figure.legend_groups:
            plotly_figure.legend_groups.add(legend_key)
        return plotly_figure

    def _add_fill_to_plotly(
        self, plotly_figure: PlotlyFigure, legend_key: str | None
    ) -> None:
        """
        Adds the shaded region as its own closed trace, in the line's legend group so the two
        are toggled together.
        """
        assert self.fill is not None
        outlines = self.fill_outlines()
        if not outlines:
            return
        open_side: tuple[str, int] | None = None
        if isinstance(self.fill_to, FillDirection):
            column, infinity = self.fill_to.toward
            sign = 1 if infinity > 0 else -1
            if plotly_figure.polar:
                span = (
                    plotly_figure.radial_span()
                    if column
                    else (0.0, plotly_figure.full_turn)
                )
                far = span[sign > 0]
            else:
                axis = "y" if column else "x"
                points = np.concatenate(outlines)
                for index, name in enumerate("xy"):
                    plotly_figure.add_region_values(name, points[:, index])
                far = plotly_figure.open_end(axis, sign)
                open_side = (axis, sign)
            outlines = [pin(o, (far, far), (far, far)) for o in outlines]
        format2d = plotly_figure.format2d
        if format2d is not None and format2d.scale_y == AxisScale.LOG:
            # A log axis has nowhere to put zero or below, so shade down to the lowest data.
            heights = np.concatenate([o[:, 1] for o in outlines])
            floor = heights[heights > 0].min() if (heights > 0).any() else 1.0
            for outline in outlines:
                outline[:, 1] = np.where(outline[:, 1] > 0, outline[:, 1], floor)
        x: list[float | None] = []
        y: list[float | None] = []
        for outline in outlines:
            if x:  # `None` breaks the trace, and each piece is closed on its own
                x.append(None)
                y.append(None)
            x.extend(outline[:, 0].tolist())
            y.extend(outline[:, 1].tolist())

        label = self.pen.label
        in_legend = (
            self.draws_only_fill
            and label is not None
            and legend_key not in plotly_figure.legend_groups
        )
        if open_side is not None:
            plotly_figure.add_open_side(*open_side, trace=True)
        plotly_figure.add_xy_trace(
            x,
            y,
            fixed=True,
            name=label,
            mode="lines",
            line=dict(width=0),
            zorder=int(self.pen.zorder) - 1,  # under every line at the same z-order
            text=label or "",
            hoveron="fills",
            hoverinfo="text" if self.draws_only_fill and label else "skip",
            legendgroup=legend_key,
            showlegend=in_legend,
            **self.fill.plotly_kwargs(self.pen.color, polar=plotly_figure.polar),
        )
        if in_legend and legend_key:
            plotly_figure.legend_groups.add(legend_key)
