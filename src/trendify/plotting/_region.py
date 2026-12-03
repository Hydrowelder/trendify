"""
Filled regions that can run off the plot. A coordinate given as `+inf` or `-inf` stands for
the matching edge of the axes, shared by `AxSpan` and the shading of a `Trace2D`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from weakref import WeakKeyDictionary

import numpy as np
from matplotlib.axes import Axes
from matplotlib.colors import to_rgba
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path

_ARC_STEP = 2 / 360
"""Largest part of a full turn one straight edge may sweep on a polar plot."""

_UNDERLAYS: WeakKeyDictionary[Patch, Patch] = WeakKeyDictionary()
"""The color layer drawn beneath each hatch layer made by `add_painted`."""


def add_painted(
    add: Callable[..., Patch], paint: dict[str, Any], **properties: Any
) -> None:
    """
    Adds a filled patch in the given paint.

    A translucent color under a hatch goes on a patch of its own beneath the hatched one.
    Matplotlib's SVG output writes a hatch's background without the color's transparency and
    then fades background and pattern together, so a single patch would come out as a flat
    tint with no visible pattern.

    Args:
        add (Callable[..., Patch]): creates one patch from properties and adds it to the axes
        paint (dict[str, Any]): fill properties, from `FillStyle.patch_kwargs`
        **properties (Any): other patch properties, including `zorder`

    """
    face = to_rgba(paint["facecolor"])
    if "hatch" not in paint or face[3] in (0.0, 1.0):
        add(**properties, **paint)
        return
    color = add(
        facecolor=face,
        edgecolor="none",
        linewidth=0,
        zorder=properties["zorder"],
        label="_nolegend_",
    )
    _UNDERLAYS[add(**properties, **{**paint, "facecolor": "none"})] = color


def legend_handle(artist: Any) -> Any:
    """What a legend should draw for `artist`: both layers of a patch from `add_painted`."""
    if isinstance(artist, Patch) and artist in _UNDERLAYS:
        return (_UNDERLAYS[artist], artist)
    return artist


def pin(
    outline: np.ndarray,
    x_edges: tuple[float, float],
    y_edges: tuple[float, float],
) -> np.ndarray:
    """
    Replaces the infinite coordinates of an `(N, 2)` outline with the `(low, high)` values
    given for their axis.
    """
    low = np.array([x_edges[0], y_edges[0]])
    high = np.array([x_edges[1], y_edges[1]])
    return np.where(
        np.isposinf(outline), high, np.where(np.isneginf(outline), low, outline)
    )


def follow_polar_arcs(outline: np.ndarray, full_turn: float = 2 * np.pi) -> np.ndarray:
    """
    Adds vertices along each edge of a `(theta, r)` outline, so an edge that sweeps an angle
    draws as an arc rather than a chord. `full_turn` gives the unit of the angles.
    """
    sweeps = np.abs(np.diff(outline[:, 0]))
    counts = np.maximum(1, np.ceil(sweeps / (full_turn * _ARC_STEP))).astype(int)
    edges = [
        start + np.linspace(0, 1, count, endpoint=False)[:, None] * (end - start)
        for start, end, count in zip(outline[:-1], outline[1:], counts)
    ]
    return np.vstack([*edges, outline[-1:]])


class _RegionPatch(PathPatch):
    """
    A patch that resolves its infinite coordinates from the view limits whenever it's
    drawn, so it reaches the edge however and whenever those limits get set.
    """

    def __init__(self, outlines: list[np.ndarray], **kwargs: Any) -> None:
        self._outlines = outlines
        super().__init__(Path(np.zeros((1, 2))), **kwargs)

    def get_path(self) -> Path:
        if self.axes is None:
            return super().get_path()
        x0, x1 = sorted(self.axes.get_xlim())
        y0, y1 = sorted(self.axes.get_ylim())
        outlines = [pin(outline, (x0, x1), (y0, y1)) for outline in self._outlines]
        if self.axes.name == "polar":
            outlines = [follow_polar_arcs(outline) for outline in outlines]
        return Path.make_compound_path(*(Path(o, closed=True) for o in outlines))


def add_region(ax: Axes, outlines: list[np.ndarray], **kwargs: Any) -> Patch:
    """
    Draws closed `(N, 2)` outlines as one filled patch. Only finite coordinates count toward
    autoscaling.

    Args:
        ax (Axes): axes to draw onto
        outlines (list[np.ndarray]): closed outlines, in data coordinates or `±inf`
        **kwargs (Any): patch properties

    Returns:
        (Patch): the patch added

    """
    # `add_patch` would count the pinned edges as data, which would then move the edges.
    patch = _RegionPatch(outlines, **kwargs)
    ax.add_artist(patch)
    points = np.concatenate(outlines)
    for column in (0, 1):
        values = points[np.isfinite(points[:, column]), column]
        if values.size:
            ax.update_datalim(
                np.column_stack([values, values]),
                updatex=column == 0,
                updatey=column == 1,
            )
    return patch
