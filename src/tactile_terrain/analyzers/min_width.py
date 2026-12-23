"""Minimum width and height of every line style in use."""

from __future__ import annotations

from tactile_terrain.analyzers.base import (
    EPS,
    NOZZLE_WIDTH_FACTOR,
    ROUND_DIGITS,
    AnalysisContext,
    AnalyzerResult,
    Suggestion,
)
from tactile_terrain.registry import analyzers
from tactile_terrain.styles import draws_dashed, wants_dashed


class MinWidth:
    """Line styles in use against the minimum printable width and height."""

    name = "min_width"

    def analyze(self, ctx: AnalysisContext) -> AnalyzerResult:
        floor_w = round(
            max(ctx.profile.min_line_width_mm, NOZZLE_WIDTH_FACTOR * ctx.printer.nozzle_mm),
            ROUND_DIGITS,
        )
        floor_h = ctx.profile.min_line_height_mm

        def is_dashed(f) -> bool:
            return draws_dashed(f.line_render, ctx.spec.style.line_render, ctx.profile)

        used = sorted({f.style for f in ctx.spec.features if not is_dashed(f)})
        # Dashed lines print the profile's blocks, so those sizes are checked instead.
        checks = [(name, ctx.profile.lines[name], "lines", name) for name in used]
        if ctx.profile.dashes is not None and any(is_dashed(f) for f in ctx.spec.features):
            checks.append(("dash blocks", ctx.profile.dashes, "dashes", None))
        out = AnalyzerResult()
        render = ctx.spec.style.line_render
        if ctx.profile.dashes is None and any(
            wants_dashed(f.line_render, render) for f in ctx.spec.features
        ):
            out.suggestions.append(
                Suggestion(
                    "warn",
                    f"Tactile profile '{ctx.profile.name}' has no [dashes] table, so lines meant "
                    "to be dashed were drawn solid. Add a [dashes] table to the profile, or set "
                    "line_render to solid to keep them solid on purpose.",
                    {"style": {"line_render": "solid"}},
                )
            )
        narrowest = None
        for label, entry, table, key in checks:
            narrowest = entry.width_mm if narrowest is None else min(narrowest, entry.width_mm)
            changes: dict[str, float] = {}
            problems = []
            if entry.width_mm < floor_w - EPS:
                changes["width_mm"] = floor_w
                problems.append(f"{entry.width_mm:g} mm wide, below the {floor_w:g} mm minimum")
            if entry.height_mm < floor_h - EPS:
                changes["height_mm"] = floor_h
                problems.append(f"{entry.height_mm:g} mm tall, below the {floor_h:g} mm minimum")
            if not problems:
                continue
            new_w = changes.get("width_mm", entry.width_mm)
            new_h = changes.get("height_mm", entry.height_mm)
            if getattr(entry, "profile", None) == "pointed" and new_h < new_w / 2:
                changes["height_mm"] = new_w / 2  # keep flanks at 45 degrees or steeper
            patch = {table: {key: changes}} if key else {table: changes}
            what = f"Line style {label}" if key else "Dashed lines' blocks"
            out.suggestions.append(
                Suggestion(
                    "warn",
                    f"{what} {'is' if key else 'are'} {' and '.join(problems)}.",
                    {"style": {"overrides": patch}},
                )
            )
        out.metrics = {"narrowest_line_mm": narrowest, "min_width_floor_mm": floor_w}
        return out


analyzers.register("min_width", MinWidth())
