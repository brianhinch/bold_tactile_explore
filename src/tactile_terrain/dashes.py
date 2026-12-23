"""Dashed lines: a row of level-topped blocks along each line's own path.

Blocks are placed from the line geometry the build already has (after clipping, simplifying and
dropping short pieces) and drawn into the heightfield, so the model height, bed fit, analysis and
description all see them. Block sizes come from the tactile profile's [dashes] table
(invariant 1); only placement geometry is set here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from shapely.geometry import LineString

from tactile_terrain.tactile.profile import DashSettings

# Placement geometry, not tactile sizes.
SEPARATION_GAP_FRACTION = 0.5  # a block nearer another line's block than length + this share
# of a gap would fuse with it at a junction, so it is left out
DIRECTION_MIN_MM = 1e-6  # shorter chords give no direction; the line's first segment is used


@dataclass(frozen=True)
class Block:
    x: float  # centre, print mm
    y: float
    ux: float  # unit direction along the line
    uy: float
    length_mm: float  # along the line; shorter than the profile's only on a very short line
    top_mm: float  # level top: the highest ground under the block plus the block height


def _ground(terrain: np.ndarray, grid_mm: float, x: float, y: float) -> float:
    coords = np.array([[y / grid_mm], [x / grid_mm]])
    return float(ndimage.map_coordinates(terrain, coords, order=1, mode="nearest")[0])


def _footprint(
    shape: tuple[int, int],
    grid_mm: float,
    b_x: float,
    b_y: float,
    ux: float,
    uy: float,
    length_mm: float,
    width_mm: float,
) -> tuple[slice, slice, np.ndarray] | None:
    """Grid window around a block and which of its points the block covers."""
    ny, nx = shape
    reach = math.hypot(length_mm, width_mm) / 2
    i0 = max(0, math.ceil((b_x - reach) / grid_mm))
    i1 = min(nx - 1, math.floor((b_x + reach) / grid_mm))
    j0 = max(0, math.ceil((b_y - reach) / grid_mm))
    j1 = min(ny - 1, math.floor((b_y + reach) / grid_mm))
    if i0 > i1 or j0 > j1:
        return None
    xs, ys = np.meshgrid(np.arange(i0, i1 + 1) * grid_mm, np.arange(j0, j1 + 1) * grid_mm)
    dx, dy = xs - b_x, ys - b_y
    along = dx * ux + dy * uy
    across = dy * ux - dx * uy
    inside = (np.abs(along) <= length_mm / 2) & (np.abs(across) <= width_mm / 2)
    return slice(j0, j1 + 1), slice(i0, i1 + 1), inside


def _direction(part: LineString, at: float, half: float) -> tuple[float, float]:
    a = part.interpolate(max(at - half, 0))
    b = part.interpolate(min(at + half, part.length))
    dx, dy = b.x - a.x, b.y - a.y
    norm = math.hypot(dx, dy)
    if norm < DIRECTION_MIN_MM:
        (x0, y0), (x1, y1) = list(part.coords)[:2]
        dx, dy = x1 - x0, y1 - y0
        norm = math.hypot(dx, dy) or 1
    return dx / norm, dy / norm


def centres(total_mm: float, dash: DashSettings) -> list[float]:
    """Distances along a line of the block centres: a steady spacing, centred on the line, and
    at least one block however short the line is."""
    period = dash.length_mm + dash.gap_mm
    count = int((total_mm - dash.length_mm) // period) + 1 if total_mm >= dash.length_mm else 1
    start = (total_mm - (count - 1) * period) / 2
    return [start + k * period for k in range(count)]


def place_blocks(
    terrain: np.ndarray, grid_mm: float, parts: list[LineString], dash: DashSettings
) -> list[list[Block]]:
    """Blocks for each part, in the order given. Longer parts claim junctions first; a block
    that would crowd another part's block is left out unless it is that part's only block."""
    min_sep = dash.length_mm + SEPARATION_GAP_FRACTION * dash.gap_mm
    placed: list[np.ndarray] = []  # centres of blocks already placed, one array per part
    out: list[list[Block]] = [[] for _ in parts]
    for index in sorted(range(len(parts)), key=lambda i: parts[i].length, reverse=True):
        part = parts[index]
        length = min(dash.length_mm, part.length)
        others = np.concatenate(placed) if placed else np.empty((0, 2))
        candidates = []
        for at in centres(part.length, dash):
            p = part.interpolate(at)
            ux, uy = _direction(part, at, length / 2)
            # The top sits height_mm above the highest ground under the block, so on a slope
            # the uphill end keeps the full height instead of sinking into the terrain.
            ground = _ground(terrain, grid_mm, p.x, p.y)
            window = _footprint(terrain.shape, grid_mm, p.x, p.y, ux, uy, length, dash.width_mm)
            if window is not None and window[2].any():
                ground = max(ground, float(terrain[window[0], window[1]][window[2]].max()))
            top = ground + dash.height_mm
            crowded = (
                bool(len(others))
                and float(np.min(np.hypot(others[:, 0] - p.x, others[:, 1] - p.y))) < min_sep
            )
            candidates.append((Block(p.x, p.y, ux, uy, length, top), crowded))
        kept = [b for b, crowded in candidates if not crowded] or [candidates[0][0]]
        out[index] = kept
        placed.append(np.array([[b.x, b.y] for b in kept]))
    return out


def raise_blocks(
    terrain: np.ndarray, grid_mm: float, blocks: list[Block], width_mm: float
) -> np.ndarray:
    """Height above the terrain of every block, as a grid the size of the terrain."""
    raised = np.zeros_like(terrain, dtype=float)
    for b in blocks:
        window = _footprint(terrain.shape, grid_mm, b.x, b.y, b.ux, b.uy, b.length_mm, width_mm)
        if window is None:
            continue
        rows, cols, inside = window
        rise = np.where(inside, b.top_mm - terrain[rows, cols], 0)
        np.maximum(raised[rows, cols], rise, out=raised[rows, cols])
    return raised


__all__ = ["Block", "centres", "place_blocks", "raise_blocks"]
