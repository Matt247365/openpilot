import tempfile
from pathlib import Path
from unittest import mock

from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.stellapilot.models.catalog import MODELS, built_pkl, build_dir, selected_model


class TestCatalog(OpenpilotTestCase):
  def test_catalog_shape(self):
    assert MODELS[0].builtin, "index 0 is the default and must be the built-in model"
    assert all(not m.builtin for m in MODELS[1:])
    assert len({m.oid for m in MODELS}) == len(MODELS)
    for m in MODELS[1:]:
      assert len(m.oid) == 64 and m.size > 0 and len(m.ref) == 40

  def test_selection_falls_back_to_default(self):
    params = Params()
    for bad in (-1, len(MODELS), 999):
      params.put("DrivingModel", bad, block=True)
      assert selected_model(params) is MODELS[0]
    params.put("DrivingModel", 1, block=True)
    assert selected_model(params) is MODELS[1]

  def test_built_pkl_needs_marker(self):
    with tempfile.TemporaryDirectory() as tmp, mock.patch("openpilot.stellapilot.models.catalog.models_root", lambda: Path(tmp)):
      model = MODELS[1]
      assert built_pkl(MODELS[0], "x") is None
      d = build_dir(model, "x")
      d.mkdir(parents=True)
      (d / "driving_tinygrad.pkl").write_bytes(b"x")
      assert built_pkl(model, "x") is None
      (d / "ok").write_text("wrong")
      assert built_pkl(model, "x") is None
      (d / "ok").write_text(model.oid)
      assert built_pkl(model, "x") == d / "driving_tinygrad.pkl"
