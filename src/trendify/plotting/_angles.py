"""
Angle units on polar plots. Matplotlib's polar axes only take radians, so on a figure made
for a `Format2D.angle_unit` of degrees, x values are converted on their way onto the axes.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any
from weakref import WeakSet

import numpy as np
from matplotlib.axes import Axes

_DEGREE_AXES: WeakSet[Axes] = WeakSet()
"""Axes whose records give angles in degrees."""


def expect_degrees(ax: Axes) -> None:
    """Marks `ax` as taking angles in degrees from records."""
    _DEGREE_AXES.add(ax)


def takes_degrees(ax: Axes) -> bool:
    """Whether `ax` takes angles in degrees from records."""
    return ax in _DEGREE_AXES


def axes_x(ax: Axes, x: Any) -> Any:
    """`x` as `ax` wants it: unchanged, unless it's an angle in degrees."""
    if x is None or ax not in _DEGREE_AXES:
        return x
    return np.deg2rad(np.asarray(x, dtype=float))


def axes_vertices(ax: Axes, vertices: np.ndarray) -> np.ndarray:
    """An `(N, 2)` array of `(x, y)` vertices, with x as `ax` wants it."""
    if ax not in _DEGREE_AXES:
        return vertices
    return np.column_stack(
        [axes_x(ax, vertices[:, 0]), np.asarray(vertices[:, 1], dtype=float)]
    )


def pi_label(theta: float, position: int | None = None) -> str:
    """A tick label for the angle `theta` in radians, written as a multiple of π."""
    turns = Fraction(theta / np.pi).limit_denominator(180)
    if turns == 0:
        return "0"
    sign = "-" if turns < 0 else ""
    count = abs(turns.numerator)
    text = f"{sign}{'' if count == 1 else count}π"
    return text if turns.denominator == 1 else f"{text}/{turns.denominator}"
