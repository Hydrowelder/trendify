"""Tests for SingleAxisFigure/PlotlyFigure: apply_format, apply_grid, savefig, add_record."""

from pathlib import Path
from typing import Any, cast

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_rgba
from pydantic import ValidationError

from trendify.base.pen import Pen
from trendify.formats.format2d import AxisScale, Format2D
from trendify.plotting.figure import PlotlyFigure, SingleAxisFigure
from trendify.plotting.trace import Trace2D
from trendify.styling.grid import Grid, GridAxis
from trendify.styling.legend import Legend


def _layout(pf: PlotlyFigure) -> Any:
    # Plotly's `Figure`/`Layout` classes generate their attributes dynamically, which defeats
    # pyright's static analysis (it infers `fig.layout` as `Unknown | Figure` and then
    # complains that plain `Figure` has no `.title`/`.xaxis`/etc). Returning `Any` here is a
    # deliberate, narrow escape hatch at the one boundary that needs it, not a blanket opt-out.
    return pf.fig.layout


class TestSingleAxisFigureApplyFormat:
    def _saf_with_two_labeled_lines(self) -> SingleAxisFigure:
        saf = SingleAxisFigure.new(tag="t")
        saf.ax.plot([0, 1], [0, 1], label="b_line")
        saf.ax.plot([0, 1], [1, 0], label="a_line")
        return saf

    def test_titles_labels_limits_and_scales(self) -> None:
        saf = self._saf_with_two_labeled_lines()
        f2d = Format2D(
            tags=["t"],
            title_ax="axtitle",
            title_fig="figtitle",
            label_x="X",
            label_y="Y",
            lim_x=(0, 5),
            lim_y=(-1, 1),
            scale_x=AxisScale.LOG,
            scale_y=AxisScale.LINEAR,
            figure_width=5,
            figure_height=3,
        )
        saf.apply_format(f2d)

        assert saf.ax.get_title() == "axtitle"
        assert saf.fig.get_suptitle() == "figtitle"
        assert saf.ax.get_xlabel() == "X"
        assert saf.ax.get_ylabel() == "Y"
        assert saf.ax.get_xlim() == (0.0, 5.0)
        assert saf.ax.get_ylim() == (-1.0, 1.0)
        assert saf.ax.get_xscale() == "log"
        assert saf.ax.get_yscale() == "linear"
        assert tuple(saf.fig.get_size_inches()) == (5.0, 3.0)

    def test_legend_dedupes_and_sorts_by_label(self) -> None:
        saf = self._saf_with_two_labeled_lines()
        saf.apply_format(Format2D(tags=["t"], legend=Legend(edgecolor="red")))

        legend = saf.ax.get_legend()
        assert legend is not None
        assert [t.get_text() for t in legend.get_texts()] == ["a_line", "b_line"]
        assert legend.get_frame().get_edgecolor() == (1.0, 0.0, 0.0, 1.0)

    def test_no_legend_object_when_legend_is_none(self) -> None:
        saf = self._saf_with_two_labeled_lines()
        saf.apply_format(Format2D(tags=["t"], legend=None))
        assert saf.ax.get_legend() is None

    def test_no_legend_object_when_axes_has_no_labeled_artists(self) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_format(Format2D(tags=["t"], legend=Legend()))
        assert saf.ax.get_legend() is None


class TestBackgroundColor:
    @pytest.mark.parametrize(
        ("color", "expected"),
        [
            ("#FF000080", (1.0, 0.0, 0.0, 128 / 255)),
            ((0.0, 0.0, 1.0, 0.25), (0.0, 0.0, 1.0, 0.25)),
            ((0.0, 1.0, 0.0), (0.0, 1.0, 0.0, 1.0)),
            ("k", (0.0, 0.0, 0.0, 1.0)),
        ],
    )
    def test_colors_the_figure_once_after_a_json_round_trip(
        self,
        color: str | tuple[float, float, float] | tuple[float, float, float, float],
        expected: tuple[float, float, float, float],
    ) -> None:
        f2d = Format2D(tags=["t"], background_color=color)
        restored = Format2D.model_validate_json(f2d.model_dump_json())
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_format(restored)

        assert saf.fig.patch.get_facecolor() == pytest.approx(expected)
        # Clear axes patch, so a translucent color isn't composited twice.
        assert to_rgba(saf.ax.patch.get_facecolor())[3] == 0.0

    def test_saved_png_has_the_requested_alpha_inside_and_outside_the_axes(
        self, tmp_path: Path
    ) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_format(Format2D(tags=["t"], background_color="#FF000080"))
        path = tmp_path / "out.png"
        saf.savefig(path, dpi=50)
        image = plt.imread(path)
        height, width, _ = image.shape

        for pixel in (image[0, 0], image[height // 2, width // 2]):
            assert pixel == pytest.approx((1.0, 0.0, 0.0, 128 / 255), abs=0.01)

    @pytest.mark.parametrize(
        ("filename", "color", "warns"),
        [
            ("out.jpg", "#FF000080", True),
            ("out.jpg", "#FF0000", False),
            ("out.png", "#FF000080", False),
        ],
    )
    def test_warns_only_when_jpeg_would_drop_transparency(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        filename: str,
        color: str,
        warns: bool,
    ) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_format(Format2D(tags=["t"], background_color=color))
        saf.savefig(tmp_path / filename, dpi=50)
        assert ("no alpha channel" in caplog.text) is warns

    def test_plotly_colors_the_paper_and_clears_the_plot_area(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(Format2D(tags=["t"], background_color=(0.0, 0.0, 1.0, 0.25)))
        layout = _layout(pf)
        assert layout.paper_bgcolor == "rgba(0, 0, 255, 0.25)"
        assert layout.plot_bgcolor == "rgba(0,0,0,0)"

    def test_unset_leaves_both_renderers_at_their_defaults(self) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_format(Format2D(tags=["t"]))
        assert saf.fig.patch.get_facecolor() == (1.0, 1.0, 1.0, 1.0)
        assert saf.ax.patch.get_facecolor() == (1.0, 1.0, 1.0, 1.0)

        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(Format2D(tags=["t"]))
        assert _layout(pf).paper_bgcolor is None
        assert _layout(pf).plot_bgcolor is None

    @pytest.mark.parametrize("color", ["not_a_color", (2.0, 0.0, 0.0)])
    def test_invalid_color_is_rejected(
        self, color: str | tuple[float, float, float]
    ) -> None:
        with pytest.raises(ValidationError):
            Format2D(tags=["t"], background_color=color)


def _colored_format(**kwargs: Any) -> Format2D:
    return Format2D(
        tags=["t"],
        title_fig="fig",
        title_ax="ax",
        label_x="X",
        label_y="Y",
        grid=Grid(major=GridAxis(show=True), enable_minor_ticks=True),
        **kwargs,
    )


def _labeled_saf(format2d: Format2D) -> SingleAxisFigure:
    saf = SingleAxisFigure.new(tag="t")
    saf.ax.plot([0, 1], [0, 1], label="line")
    return saf.apply_format(format2d)


class TestColorOptions:
    def test_matplotlib_plot_area_text_and_axis_colors(self) -> None:
        saf = _labeled_saf(
            _colored_format(
                plot_background_color="#00000080",
                text_color="red",
                axis_color=(0.0, 1.0, 0.0),
            )
        )
        red, green = (1.0, 0.0, 0.0, 1.0), (0.0, 1.0, 0.0, 1.0)
        legend = saf.ax.get_legend()
        assert legend is not None
        saf.fig.canvas.draw()

        assert saf.fig.patch.get_facecolor() == (1.0, 1.0, 1.0, 1.0)
        assert saf.ax.patch.get_facecolor() == pytest.approx((0, 0, 0, 128 / 255))
        for text in (
            *saf.fig.texts,  # the suptitle
            saf.ax.title,
            saf.ax.xaxis.label,
            saf.ax.yaxis.label,
            saf.ax.get_xticklabels()[0],
            saf.ax.get_yticklabels()[0],
            *legend.get_texts(),
        ):
            assert to_rgba(text.get_color()) == red
        for spine in saf.ax.spines.values():
            assert spine.get_edgecolor() == green
        for tick in (
            saf.ax.xaxis.get_major_ticks()[0],
            *saf.ax.xaxis.get_minor_ticks(),
        ):
            assert to_rgba(tick.tick1line.get_markeredgecolor()) == green

    @pytest.mark.parametrize(
        ("legend", "background", "face", "edge"),
        [
            # No custom background: matplotlib's own white box is left alone.
            (Legend(), None, (1, 1, 1, 1), (0, 0, 0, 1)),
            (Legend(framealpha=0.5), None, (1, 1, 1, 0.5), (0, 0, 0, 0.5)),
            (Legend(), "navy", (0, 0, 0, 0), (0, 0, 0, 1)),
            (
                Legend(facecolor="#FF000080", edgecolor="#0000FF40"),
                "navy",
                (1, 0, 0, 128 / 255),
                (0, 0, 1, 64 / 255),
            ),
            (
                Legend(facecolor=(1.0, 0.0, 0.0, 0.5), framealpha=0.5),
                None,
                (1, 0, 0, 0.25),
                (0, 0, 0, 0.5),
            ),
        ],
    )
    def test_matplotlib_legend_box_colors(
        self,
        legend: Legend,
        background: str | None,
        face: tuple[float, float, float, float],
        edge: tuple[float, float, float, float],
    ) -> None:
        saf = _labeled_saf(
            Format2D(tags=["t"], legend=legend, background_color=background)
        )
        box = saf.ax.get_legend()
        assert box is not None
        assert box.get_frame().get_facecolor() == pytest.approx(face)
        assert box.get_frame().get_edgecolor() == pytest.approx(edge)

    def test_plotly_plot_area_text_and_axis_colors(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(
            _colored_format(
                background_color="black",
                plot_background_color="#FFFFFF",
                text_color="r",
                axis_color="tab:blue",
            )
        )
        layout = _layout(pf)

        assert layout.paper_bgcolor == "rgba(0, 0, 0, 1.0)"
        assert layout.plot_bgcolor == "rgba(255, 255, 255, 1.0)"
        assert layout.font.color == "rgba(255, 0, 0, 1.0)"
        for axis in (layout.xaxis, layout.yaxis):
            assert axis.linecolor == axis.tickcolor == "rgba(31, 119, 180, 1.0)"
            assert axis.showline is True
            assert axis.minor.tickcolor == "rgba(31, 119, 180, 1.0)"
            # Added to the grid's minor settings rather than replacing them.
            assert axis.minor.showgrid is False
        assert layout.title.text == "fig"
        assert layout.xaxis.title.text == "X"

    @pytest.mark.parametrize(
        ("legend", "background", "expected"),
        [
            (Legend(), None, None),
            (Legend(), "navy", "rgba(0,0,0,0)"),
            (None, "navy", "rgba(0,0,0,0)"),
            (Legend(facecolor="k", framealpha=0.5), "navy", "rgba(0, 0, 0, 0.5)"),
        ],
    )
    def test_plotly_legend_box_color(
        self, legend: Legend | None, background: str | None, expected: str | None
    ) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(
            Format2D(tags=["t"], legend=legend, plot_background_color=background)
        )
        assert _layout(pf).legend.bgcolor == expected

    def test_plotly_accepts_a_matplotlib_only_legend_edge_color(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(Format2D(tags=["t"], legend=Legend(edgecolor="k")))
        assert _layout(pf).legend.bordercolor == "rgba(0, 0, 0, 1.0)"


class TestSingleAxisFigureApplyGrid:
    def test_major_grid_shown(self) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_grid(Grid(major=GridAxis(show=True), minor=GridAxis(show=False)))
        assert saf.ax.xaxis.get_gridlines()[0].get_visible() is True

    def test_major_grid_hidden(self) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.apply_grid(Grid(major=GridAxis(show=False), minor=GridAxis(show=False)))
        assert saf.ax.xaxis.get_gridlines()[0].get_visible() is False


class TestSingleAxisFigureSavefig:
    def test_saves_a_file_with_explicit_dpi(self, tmp_path: Path) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.ax.plot([0, 1], [0, 1])
        path = tmp_path / "out.jpg"
        result = saf.savefig(path, dpi=100)
        assert result is saf
        assert path.exists()

    def test_saves_a_file_without_dpi(self, tmp_path: Path) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.ax.plot([0, 1], [0, 1])
        path = tmp_path / "out.svg"
        saf.savefig(path)
        assert path.exists()


class TestPlotlyFigureApplyFormat:
    def test_titles_labels_and_log_scale_range(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        f2d = Format2D(
            tags=["t"],
            title_ax="axtitle",
            title_fig="figtitle",
            label_x="X",
            label_y="Y",
            lim_x=(1, 100),
            lim_y=(-1, 1),
            scale_x=AxisScale.LOG,
            scale_y=AxisScale.LINEAR,
        )
        pf.apply_format(f2d)
        layout = _layout(pf)

        assert layout.title.text == "figtitle"
        assert layout.title.subtitle.text == "axtitle"
        assert layout.xaxis.title.text == "X"
        assert layout.yaxis.title.text == "Y"
        # Log-scale range is log10-transformed; linear-scale range is passed through as-is.
        # This is the branch that must check AxisScale.LINEAR explicitly rather than an
        # unconditional `else`, so a third scale value can't silently reuse the log range.
        assert layout.xaxis.range == (0.0, 2.0)
        assert layout.yaxis.range == (-1.0, 1.0)
        assert layout.xaxis.type == "log"
        assert layout.yaxis.type == "linear"

    def test_legend_visibility_title_and_bordercolor(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(
            Format2D(tags=["t"], legend=Legend(title="leg", edgecolor="red"))
        )
        layout = _layout(pf)
        assert layout.showlegend is True
        assert layout.legend.title.text == "leg"
        assert layout.legend.bordercolor == "rgba(255, 0, 0, 1.0)"

    def test_legend_invisible_when_legend_visible_is_false(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(Format2D(tags=["t"], legend=Legend(visible=False)))
        assert _layout(pf).showlegend is False

    def test_no_limits_set_leaves_range_unset(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(Format2D(tags=["t"]))
        layout = _layout(pf)
        assert layout.xaxis.range is None
        assert layout.yaxis.range is None


class TestPlotlyFigureApplyGrid:
    def test_major_grid_shown_without_minor_ticks(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_grid(
            Grid(
                major=GridAxis(show=True),
                minor=GridAxis(show=False),
                enable_minor_ticks=False,
            )
        )
        layout = _layout(pf)
        assert layout.xaxis.showgrid is True
        assert layout.xaxis.minor.showgrid is None

    def test_minor_ticks_enabled_sets_minor_grid(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_grid(
            Grid(
                major=GridAxis(show=True),
                minor=GridAxis(show=True),
                enable_minor_ticks=True,
            )
        )
        layout = _layout(pf)
        assert layout.xaxis.minor.showgrid is True
        assert layout.yaxis.minor.showgrid is True


class TestPlotlyFigureAddRecord:
    def test_delegates_to_the_record_add_to_plotly(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        trace = Trace2D(tags=["t"], x=[0, 1], y=[1, 2], pen=Pen(label="x"))
        result = pf.add_record(trace)
        assert result is pf
        # `Any` via `_layout` isn't the right tool here (this is `.data`, not `.layout`), so
        # just widen the assertion target directly for the same underlying pyright reason.
        assert len(cast(Any, pf.fig.data)) == 1

    def test_record_metadata_is_attached_to_its_trace(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        trace = Trace2D(
            tags=["t"],
            x=[0, 1],
            y=[1, 2],
            pen=Pen(label="x"),
            metadata={"run": "5", "quality": "good"},
        )
        pf.add_record(trace)
        [added] = cast(Any, pf.fig.data)
        assert added.meta == {"run": "5", "quality": "good"}

    def test_no_metadata_leaves_meta_unset(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        trace = Trace2D(tags=["t"], x=[0, 1], y=[1, 2], pen=Pen(label="x"))
        pf.add_record(trace)
        [added] = cast(Any, pf.fig.data)
        assert added.meta is None
