"""
`AxSpan`: a shaded band across the whole plot, such as a spec limit region or an event
window. Either side can be left open to shade all the way to the edge.
"""

from __future__ import annotations

import logging

import numpy as np
from matplotlib.axes import Axes
from pydantic import ConfigDict, model_validator

from trendify.base.pen import Pen
from trendify.formats.format2d import PlottableData2D
from trendify.plotting._angles import axes_vertices
from trendify.plotting._region import add_painted, add_region, follow_polar_arcs
from trendify.plotting.axline import AxLine, LineOrientation
from trendify.plotting.figure import PlotlyFigure
from trendify.styling.fill import FillStyle

__all__ = ["AxSpan"]

logger = logging.getLogger(__name__)


class AxSpan(PlottableData2D):
    """
    A band spanning the plot between two values. A horizontal span runs across the plot's
    width between two y values, and a vertical one runs up its height between two x values.
    On a polar plot these are a ring between two radii and a wedge between two angles.
    """

    orientation: LineOrientation
    """Direction the band runs, as for `AxLine`."""

    lower: float | None = None
    """Lower bound: y for a horizontal span, x for a vertical one. `None` shades all the way
    to the bottom or left edge."""

    upper: float | None = None
    """Upper bound. `None` shades all the way to the top or right edge."""

    fill: FillStyle = FillStyle()
    """Paint of the band."""

    pen: Pen = Pen()
    """Style of the lines drawn along the bounds, plus the legend label, z-order, and the
    color a default `fill` is tinted from. `Pen(linestyle=None)` draws no lines."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _ordered_bounds(self) -> AxSpan:
        if self.lower is None and self.upper is None:
            raise ValueError("a span needs a `lower` bound, an `upper` bound, or both")
        if self.lower is not None and self.upper is not None:
            if self.lower > self.upper:
                self.lower, self.upper = self.upper, self.lower
        return self

    @property
    def _horizontal(self) -> bool:
        return self.orientation == LineOrientation.HORIZONTAL

    @property
    def _bounds(self) -> list[float]:
        return [value for value in (self.lower, self.upper) if value is not None]

    def _edge_lines(self) -> list[AxLine]:
        if not self.pen.has_line:
            return []
        pen = self.pen.model_copy(update={"label": None})  # the band has the label
        return [
            AxLine(tags=self.tags, value=value, orientation=self.orientation, pen=pen)
            for value in self._bounds
        ]

    def _outline(
        self, across: tuple[float, float], along: tuple[float, float]
    ) -> np.ndarray:
        """Closed rectangle, with `across` along the bounded axis."""
        (a0, a1), (b0, b1) = along, across
        corners = np.array([[a0, b0], [a1, b0], [a1, b1], [a0, b1], [a0, b0]])
        return corners if self._horizontal else corners[:, ::-1]

    def plot_to_ax(self, ax: Axes) -> None:
        """
        Draws the span on a matplotlib axes object.

        Args:
            ax (Axes): axes to draw onto

        """
        across = (
            -np.inf if self.lower is None else self.lower,
            np.inf if self.upper is None else self.upper,
        )
        outline = axes_vertices(ax, self._outline(across, (-np.inf, np.inf)))
        add_painted(
            lambda **properties: add_region(ax, [outline], **properties),
            self.fill.patch_kwargs(self.pen.color),
            edgecolor="none",
            linewidth=0,
            zorder=self.pen.zorder,
            label=self.pen.label,
        )
        for line in self._edge_lines():
            line.plot_to_ax(ax)
        ax.autoscale_view()

    def add_to_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        """Add the span to a plotly figure"""
        label = self.pen.label
        legend_key = f"{label}_{self.pen.color}_{self.fill}_span" if label else None
        in_legend = (
            legend_key is not None and legend_key not in plotly_figure.legend_groups
        )

        if plotly_figure.polar:
            inner, outer = plotly_figure.radial_span()
            turn = plotly_figure.full_turn
            ends = (inner, outer) if self._horizontal else (0.0, turn)
            across = (
                ends[0] if self.lower is None else self.lower,
                ends[1] if self.upper is None else self.upper,
            )
            along = (0.0, turn) if self._horizontal else (inner, outer)
            theta, radius = follow_polar_arcs(self._outline(across, along), turn).T
            plotly_figure.add_xy_trace(
                theta,
                radius,
                overlay=True,
                name=label,
                mode="lines",
                line=dict(width=0),
                text=label or "",
                hoveron="fills",
                hoverinfo="text" if label else "skip",
                legendgroup=legend_key,
                showlegend=in_legend,
                **self.fill.plotly_kwargs(self.pen.color, polar=True),
            )
        else:
            plotly_figure.add_span(
                "y" if self._horizontal else "x",
                self.lower,
                self.upper,
                # Plotly's layout shapes have no fill patterns.
                fillcolor=self.fill.flat_color(self.pen.color),
                line_width=0,
                layer="below",
                name=label,
                legendgroup=legend_key,
                showlegend=in_legend,
            )

        if legend_key:
            plotly_figure.legend_groups.add(legend_key)
        for line in self._edge_lines():
            line.add_to_plotly(plotly_figure)
        return plotly_figure
