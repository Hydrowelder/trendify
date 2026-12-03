"""
`AxLine`: a horizontal or vertical reference line drawn on a plot, styled with a `Pen`.
"""

from __future__ import annotations

import logging
from enum import StrEnum

import numpy as np
from matplotlib.axes import Axes
from pydantic import ConfigDict

from trendify.base.pen import Pen
from trendify.formats.format2d import PlottableData2D
from trendify.plotting._angles import axes_x
from trendify.plotting.figure import PlotlyFigure

__all__ = ["AxLine", "LineOrientation"]

logger = logging.getLogger(__name__)


class LineOrientation(StrEnum):
    """
    Defines orientation for axis lines.
    """

    HORIZONTAL = "horizontal"
    """Horizontal line"""

    VERTICAL = "vertical"
    """Vertical line"""


class AxLine(PlottableData2D):
    """
    Defines a horizontal or vertical line to be drawn on a plot.
    """

    value: float
    """Value at which to draw the line (x-value for vertical, y-value for horizontal)."""

    orientation: LineOrientation
    """Whether line should be horizontal or vertical."""

    pen: Pen = Pen()
    """Style and label information for drawing to matplotlib axes."""

    model_config = ConfigDict(extra="forbid")

    def plot_to_ax(self, ax: Axes) -> None:
        """
        Plots line to matplotlib axes object.

        Args:
            ax (Axes): axes to which line should be plotted

        """
        match self.orientation:
            case LineOrientation.HORIZONTAL:
                ax.axhline(y=self.value, **self.pen.as_scatter_plot_kwargs())
            case LineOrientation.VERTICAL:
                ax.axvline(
                    x=axes_x(ax, self.value), **self.pen.as_scatter_plot_kwargs()
                )
            case _:
                logger.error(f"Unrecognized line orientation {self.orientation}")

    def _add_to_polar_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        """
        Plotly has no full-width lines on polar axes, so a horizontal line (fixed radius) is
        drawn as a circle and a vertical one (fixed angle) as a ray out to the edge.
        """
        if self.orientation == LineOrientation.HORIZONTAL:
            theta = np.linspace(0, plotly_figure.full_turn, 181)
            radius = np.full_like(theta, self.value)
        else:
            theta = np.full(2, self.value)
            radius = np.array(plotly_figure.radial_span())
        plotly_figure.add_xy_trace(
            theta,
            radius,
            overlay=True,
            name=self.pen.label,
            mode="lines",
            line=dict(
                color=self.pen.rgba,
                width=self.pen.size,
                dash=self.pen._convert_linestyle_to_plotly(),
            ),
            hoverinfo="name" if self.pen.label else "skip",
            showlegend=False,
        )
        return plotly_figure

    def add_to_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        """Add axis line to plotly figure without showing it in the legend"""
        if plotly_figure.polar:
            return self._add_to_polar_plotly(plotly_figure)
        match self.orientation:
            case LineOrientation.HORIZONTAL:
                plotly_figure.fig.add_hline(
                    y=self.value,
                    line=dict(
                        color=self.pen.rgba if self.pen else None,
                        width=self.pen.size if self.pen else None,
                        dash=(
                            self.pen._convert_linestyle_to_plotly()
                            if self.pen
                            else None
                        ),
                    ),
                    showlegend=False,  # Do not show in the legend
                    opacity=self.pen.alpha if self.pen else None,
                )
                # Without text Plotly writes "new text", so no label means no annotation.
                if self.pen.label:
                    plotly_figure.add_data_annotation(
                        x=1.0,
                        y=self.value,
                        xref="paper",  # Reference to the entire plotting area
                        text=self.pen.label,
                        showarrow=False,  # Hide the arrow if not needed
                        xanchor="left",
                        yanchor="middle",  # Center the text horizontally with the vline
                    )
            case LineOrientation.VERTICAL:
                plotly_figure.fig.add_vline(
                    x=self.value,
                    line=dict(
                        color=self.pen.rgba if self.pen else None,
                        width=self.pen.size if self.pen else None,
                        dash=(
                            self.pen._convert_linestyle_to_plotly()
                            if self.pen
                            else None
                        ),
                    ),
                    showlegend=False,  # Do not show in the legend
                    opacity=self.pen.alpha if self.pen else None,
                )
                if self.pen.label:
                    plotly_figure.add_data_annotation(
                        x=self.value,
                        y=1.0,  # Position slightly above the plot area
                        yref="paper",  # Reference to the entire plotting area
                        text=self.pen.label,
                        showarrow=False,  # Hide the arrow if not needed
                        xanchor="center",  # Center the text horizontally with the vline
                        yanchor="bottom",
                    )
            case _:
                logger.error(f"Unrecognized line orientation {self.orientation}")
                return plotly_figure

        return plotly_figure
