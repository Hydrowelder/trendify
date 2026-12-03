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
from pydantic import ConfigDict

from trendify.base.helpers import Tag
from trendify.color import to_css_rgba
from trendify.formats.format2d import AxisScale, PlottableData2D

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
    def new(cls, tag: Tag) -> Self:
        """
        Creates new figure and axis.  Returns new instance of this class.

        Args:
            tag (Tag): tag (not yet used)

        Returns:
            (Type[Self]): New single axis figure

        """
        fig = plt.figure()
        ax = fig.add_subplot(1, 1, 1)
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
        if format2d.title_ax is not None:
            self.ax.set_title(format2d.title_ax)
        if format2d.title_fig is not None:
            suptitle = self.fig.suptitle(format2d.title_fig)
            if format2d.text_color is not None:
                suptitle.set_color(format2d.text_color)

        leg = None
        if format2d.legend is not None:
            with warnings.catch_warnings(action="ignore", category=UserWarning):
                handles, labels = self.ax.get_legend_handles_labels()
                by_label = dict(zip(labels, handles))
                if by_label:
                    sorted_items = sorted(by_label.items(), key=lambda item: item[0])
                    labels_sorted, handles_sorted = zip(*sorted_items)

                    kwargs = format2d.legend.to_kwargs()

                    leg = self.ax.legend(
                        handles=handles_sorted,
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

        self.ax.set_xlim(left=format2d.lim_x[0], right=format2d.lim_x[1])
        self.ax.set_ylim(bottom=format2d.lim_y[0], top=format2d.lim_y[1])

        self.ax.set_xscale(format2d.scale_x.value)
        self.ax.set_yscale(format2d.scale_y.value)

        if format2d.grid is not None:
            self.apply_grid(format2d.grid)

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

    @classmethod
    def new(cls, tag: Tag) -> Self:
        """
        Creates new figure and axis.  Returns new instance of this class.

        Args:
            tag (Tag): tag (not yet used)

        Returns:
            (Type[Self]): New single axis figure

        """
        fig = go.Figure()
        return cls(tag=tag, fig=fig)

    def apply_format(self, format2d: Format2D) -> Self:
        """
        Applies format to Plotly figure layout including axes labels and limits

        Args:
            format2d (Format2D): format information to apply to the figure

        """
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
        if format2d.plot_background_color is not None:
            layout_updates["plot_bgcolor"] = to_css_rgba(format2d.plot_background_color)
        elif format2d.background_color is not None:
            layout_updates["plot_bgcolor"] = _CLEAR
        if format2d.text_color is not None:
            layout_updates["font"] = {"color": to_css_rgba(format2d.text_color)}

        # Apply grid if specified
        if format2d.grid is not None:
            self.apply_grid(format2d.grid)

        # Update layout
        self.fig.update_layout(**layout_updates)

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
        if record.metadata:
            for trace in cast(Any, self.fig.data)[n_before:]:
                trace.meta = record.metadata
        return self
