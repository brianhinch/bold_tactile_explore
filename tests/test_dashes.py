"""Dashed lines: blocks placed from the line geometry and drawn into the heightfield."""

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from conftest import FIXTURE_BBOX, FIXTURE_CACHE
from shapely.geometry import LineString, MultiLineString
from test_analyzers import make_ctx

from tactile_terrain import api, dashes
from tactile_terrain.analyzers.min_width import MinWidth
from tactile_terrain.compose import PlacedLine, compose
from tactile_terrain.pipeline import stages
from tactile_terrain.spec import DEFAULT_LINE_RENDER, Feature, Spec, load_spec, save_spec
from tactile_terrain.styles import dashed, draws_dashed, resolve_style, wants_dashed
from tactile_terrain.tactile.profile import DashSettings, load_profile

RES = 0.2
DASH = DashSettings(height_mm=2.0, width_mm=2.0, length_mm=2.0, gap_mm=2.0)
PROFILE = load_profile("standard").model_copy(update={"dashes": DASH})


def _ground(width_mm=60.0, height_mm=40.0):
    ny, nx = int(height_mm / RES) + 1, int(width_mm / RES) + 1
    yy, xx = np.mgrid[0:ny, 0:nx] * RES
    return 3.0 + 0.05 * xx + 0.02 * yy


def _line(coords, style="flat_top", render="dashed", name="a"):
    s = resolve_style(style, PROFILE)
    if render == "dashed":
        s = dashed(s, PROFILE)
    return PlacedLine(name, "road", s, MultiLineString([LineString(coords)]))


def _at(z, x, y):
    return z[round(y / RES), round(x / RES)]


# --- placement ------------------------------------------------------------------------------


def test_blocks_are_evenly_spaced_and_centred():
    assert dashes.centres(18.0, DASH) == pytest.approx([1.0, 5.0, 9.0, 13.0, 17.0])
    assert dashes.centres(20.0, DASH) == pytest.approx([2.0, 6.0, 10.0, 14.0, 18.0])


def test_a_line_shorter_than_a_block_still_gets_one():
    assert dashes.centres(1.0, DASH) == pytest.approx([0.5])


def test_blocks_are_drawn_with_gaps_between_them():
    terrain = _ground()
    result = compose(terrain, RES, [_line([(10, 20), (28, 20)])], PROFILE)
    z = result.surface
    assert len(result.blocks) == 5
    for b in result.blocks:
        ground = _at(terrain, b.x, b.y)
        assert _at(z, b.x, b.y) == pytest.approx(b.top_mm, abs=1e-6)
        assert b.top_mm >= ground + DASH.height_mm
    # Half way between two blocks is bare ground, and so is just past the block's width.
    assert _at(z, 13.0, 20.0) == pytest.approx(_at(terrain, 13.0, 20.0))
    assert _at(z, 11.0, 21.4) == pytest.approx(_at(terrain, 11.0, 21.4))


def test_block_tops_are_level():
    terrain = _ground()
    result = compose(terrain, RES, [_line([(10, 20), (28, 20)])], PROFILE)
    b = result.blocks[0]
    tops = [_at(result.surface, b.x + dx, b.y) for dx in (-0.8, 0.0, 0.8)]
    assert max(tops) - min(tops) == pytest.approx(0.0, abs=1e-9)


def test_blocks_turn_to_follow_the_line():
    terrain = _ground()
    result = compose(terrain, RES, [_line([(30, 5), (30, 35)])], PROFILE)
    assert all(abs(b.ux) < 1e-9 and abs(b.uy) == pytest.approx(1.0) for b in result.blocks)


def test_a_short_line_beside_a_long_one_keeps_its_block():
    """Codex finding 1: no line is flattened without blocks."""
    terrain = _ground()
    long_line = _line([(5, 10), (55, 10)], name="long")
    short = _line([(20, 30), (23, 30)], name="short")
    result = compose(
        terrain,
        RES,
        [long_line, short],
        PROFILE.model_copy(
            update={
                "dashes": DASH.model_copy(update={"length_mm": 10.0}),
                "min_feature_length_mm": 1.0,
            }
        ),
    )
    assert any(abs(b.y - 30) < 1e-9 for b in result.blocks)
    assert _at(result.surface, 21.5, 30) > _at(terrain, 21.5, 30) + 1.0


def test_crossing_lines_do_not_fuse_and_both_keep_blocks():
    terrain = _ground()
    a = _line([(10, 20), (50, 20)], name="a")
    b = _line([(30, 2), (30, 38)], name="b")
    result = compose(terrain, RES, [a, b], PROFILE)
    centres = np.array([(bl.x, bl.y) for bl in result.blocks])
    on_a = centres[np.abs(centres[:, 1] - 20) < 1e-9]
    on_b = centres[np.abs(centres[:, 0] - 30) < 1e-9]
    assert len(on_a) and len(on_b)
    gaps = np.hypot(on_b[:, None, 0] - on_a[None, :, 0], on_b[:, None, 1] - on_a[None, :, 1])
    assert gaps.min() >= DASH.length_mm + DASH.gap_mm / 2


def test_solid_and_dashed_lines_mix():
    terrain = _ground()
    solid = _line([(5, 10), (55, 10)], style="rounded_major", render="solid", name="river")
    road = _line([(5, 30), (55, 30)], name="road")
    result = compose(terrain, RES, [solid, road], PROFILE)
    assert all(abs(b.y - 30) < 1e-9 for b in result.blocks)
    height = resolve_style("rounded_major", PROFILE).height_mm
    assert _at(result.surface, 31.0, 10) == pytest.approx(_at(terrain, 31.0, 10) + height)


def test_model_height_includes_the_blocks():
    """Codex finding 3: bed fit and height read the surface, which holds the block tops."""
    terrain = _ground()
    tall = PROFILE.model_copy(update={"dashes": DASH.model_copy(update={"height_mm": 20.0})})
    style = dashed(resolve_style("flat_top", tall), tall)
    line = PlacedLine("a", "road", style, MultiLineString([LineString([(10, 20), (28, 20)])]))
    result = compose(terrain, RES, [line], tall)
    (b,) = [b for b in result.blocks if b.x == max(b.x for b in result.blocks)]
    assert result.surface.max() == pytest.approx(b.top_mm)
    assert b.top_mm >= _at(terrain, b.x, b.y) + 20.0
    assert b.top_mm <= _at(terrain, b.x, b.y) + 20.0 + 0.05 * DASH.length_mm


def test_blocks_keep_full_height_uphill_on_a_steep_slope():
    """Review: a level top set from the centre sank the uphill end into a steep slope."""
    ny, nx = int(40 / RES) + 1, int(60 / RES) + 1
    terrain = 3.0 + np.mgrid[0:ny, 0:nx][1] * RES  # rises 1 mm per mm along x
    line = _line([(10, 20), (40, 20)])
    result = compose(terrain, RES, [line], PROFILE)
    rise = dashes.raise_blocks(terrain, RES, result.blocks, DASH.width_mm)
    for b in result.blocks:
        rows, cols, inside = dashes._footprint(
            terrain.shape, RES, b.x, b.y, b.ux, b.uy, b.length_mm, DASH.width_mm
        )
        assert rise[rows, cols][inside].min() >= DASH.height_mm - 1e-9


def test_every_preset_has_dash_sizes():
    for name in ["fine", "standard", "coarse", "extra_coarse"]:
        assert load_profile(name).dashes is not None


# --- spec option, cache key and analysis ---------------------------------------------------


def _spec(style=None, features=()) -> Spec:
    return Spec.model_validate(
        {
            "name": "d",
            "mode": "flat",
            "area": {"bbox": list(FIXTURE_BBOX)},
            "print": {"printer": "generic-220", "scale_m_per_mm": 15},
            "elevation": {"provider": "usgs3dep", "resolution_m": 10},
            "features": list(features),
            "style": style or {},
        }
    )


ROAD = {"type": "road", "provider": "osm", "style": "flat_top", "filter": {}}


def test_dashed_is_the_default_and_defaults_are_not_written(tmp_path):
    assert DEFAULT_LINE_RENDER == "dashed"
    save_spec(_spec(features=[ROAD]), tmp_path / "a.json")
    saved = json.loads((tmp_path / "a.json").read_text())
    assert "line_render" not in saved["style"]
    assert "line_render" not in saved["features"][0]


def test_one_feature_can_be_drawn_solid(tmp_path):
    spec = _spec(features=[{**ROAD, "line_render": "solid"}])
    save_spec(spec, tmp_path / "b.json")
    assert load_spec(tmp_path / "b.json").features[0].line_render == "solid"


def test_rivers_and_creeks_are_solid_unless_the_feature_asks_for_dashes():
    river = {**ROAD, "type": "river", "provider": "nhd"}
    creek = {**river, "type": "creek"}
    road = Feature.model_validate(ROAD)
    assert wants_dashed(road, "dashed")
    assert not wants_dashed(Feature.model_validate(river), "dashed")
    assert not wants_dashed(Feature.model_validate(creek), "dashed")
    assert wants_dashed(Feature.model_validate({**river, "line_render": "dashed"}), "dashed")
    assert wants_dashed(Feature.model_validate({**river, "line_render": "dashed"}), "solid")
    assert not wants_dashed(road, "solid")


def test_lines_cache_key_changes_with_the_option_and_the_sizes():
    stage = next(s for s in stages.STAGES if s.name == "lines")
    specs = [
        _spec(features=[ROAD]),
        _spec({"line_render": "solid"}, [ROAD]),
        _spec(features=[{**ROAD, "line_render": "solid"}]),
        _spec({"overrides": {"dashes": {"gap_mm": 3.0}}}, [ROAD]),
    ]
    keys = {json.dumps(stage.spec_slice(spec, None)) for spec in specs}
    assert len(keys) == len(specs)
    assert "dash" not in [s.name for s in stages.STAGES]


def test_min_width_checks_the_dash_blocks():
    """Codex finding 2: a thin block is reported, and the fix targets the dash sizes."""
    ctx = make_ctx(
        features=["flat_top"], overrides={"dashes": {"width_mm": 0.1}}, line_render="dashed"
    )
    (s,) = MinWidth().analyze(ctx).suggestions
    assert "Dashed lines' blocks" in s.message
    assert set(s.patch["style"]["overrides"]) == {"dashes"}


def test_a_profile_without_dashes_draws_solid_and_warns():
    """Review: a full custom profile with no [dashes] used to fail every build."""
    bare = PROFILE.model_copy(update={"dashes": None})
    road = Feature.model_validate(ROAD)
    assert not draws_dashed(road, DEFAULT_LINE_RENDER, bare)
    assert draws_dashed(road, DEFAULT_LINE_RENDER, PROFILE)
    ctx = make_ctx(features=["flat_top"], line_render="dashed")
    ctx = type(ctx)(**{**ctx.__dict__, "profile": bare})
    messages = [s.message for s in MinWidth().analyze(ctx).suggestions]
    assert any("has no [dashes] table" in m for m in messages)


# --- one offline build: toggle, undo, describe --------------------------------------------


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_toggle_and_undo_on_a_real_build(models_dir, offline_cache):
    shutil.copytree(FIXTURE_CACHE, models_dir / "wp" / "cache", dirs_exist_ok=True)
    api.create_model(
        "wp",
        area=list(FIXTURE_BBOX),
        print={"scale_m_per_mm": 15, "z_exaggeration": 1.5, "base_mm": 3.0},
        features=[
            {
                "type": "road",
                "provider": "osm",
                "style": "flat_top",
                "filter": {"classes": ["primary"], "include_refs": ["US 40"]},
            }
        ],
    )
    stl = models_dir / "wp" / "wp.stl"
    first = _sha(stl)
    described = " ".join(api.describe_model("wp").split())  # undo line wrapping
    assert "Road: dashed, a row of level-topped blocks 2 mm long, 2 mm wide and 2 mm tall" in (
        described
    )

    api.update_model("wp", {"style": {"line_render": "solid"}})
    assert _sha(stl) != first
    assert "Road: dashed" not in " ".join(api.describe_model("wp").split())

    api.update_model("wp", {"revert_to": "last"})
    assert _sha(stl) == first
    api.check_print("wp")
    notes = (models_dir / "wp" / "print-pack" / "PRINT-NOTES.txt").read_text(encoding="utf-8")
    assert "dashed lines of raised blocks" in notes
