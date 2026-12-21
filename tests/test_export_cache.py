"""An undo must give back the STL of the version it returns to, not the newer one on disk."""

import hashlib
import shutil

from conftest import FIXTURE_BBOX, FIXTURE_CACHE

from tactile_terrain import api


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_undo_restores_the_earlier_stl(models_dir, offline_cache):
    shutil.copytree(FIXTURE_CACHE, models_dir / "wp" / "cache", dirs_exist_ok=True)
    api.create_model(
        "wp",
        area=list(FIXTURE_BBOX),
        print={"scale_m_per_mm": 15, "z_exaggeration": 1.5, "base_mm": 3.0},
        features=[],
    )
    stl = models_dir / "wp" / "wp.stl"
    first = _sha(stl)
    api.update_model("wp", {"print": {"z_exaggeration": 2.0}})
    assert _sha(stl) != first
    api.update_model("wp", {"revert_to": "last"})
    assert _sha(stl) == first
