"""StellaPilot driving model catalog.

Every model here is one of comma's own driving models, taken from a commit in commaai/openpilot.
They share the input, output and output-slice layout of the model openpilot 1.0 ships (Scarab),
so 1.0's modeld runs them unchanged. A picked model is downloaded by its sha256 from the same
storage 1.0's LFS client uses, and compiled on the device by the builder.

The DrivingModel param is an index into MODELS, so only append new entries; never reorder.
"""
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from openpilot.common.basedir import BASEDIR
from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths
from openpilot.common.params import Params


@dataclass(frozen=True)
class DrivingModel:
  name: str          # shown in settings
  short_name: str    # shown where space is tight (comma four)
  description: str
  ref: str           # commaai/openpilot commit the model comes from
  oid: str = ""      # sha256 of driving_supercombo.onnx, empty for the model built into this branch
  size: int = 0

  @property
  def builtin(self) -> bool:
    return not self.oid


MODELS: list[DrivingModel] = [
  DrivingModel("Scarab (default)", "scarab",
               "The model openpilot 1.0 ships. Same weights as Crumbly Cheddar (Nov 25).",
               "64dce15d2592b306701995c1ab32ed09e2802be0"),
  DrivingModel("Sharp Cheddar (Nov 17)", "sharp cheddar",
               "comma's Cheddar model as merged on Nov 17. Sunnypilot lists it as Sharp Cheddar.",
               "b3ab22efe1be5d6c0ad46503f0985b26f8b7a36f",
               "350a47ea36e554fb71634c7361b2c2a2a3da07ecb211a4c6cff3d2c3013d1d82", 69671018),
  DrivingModel("Smoked Cheddar (Nov 24)", "smoked cheddar",
               "comma's Smoked Cheddar model.",
               "e170f08049b4d91f595a0a11378b0cf030f3afb1",
               "1fde7dcba06458495ceefed58cc62757ffa236972eb38446540208704d4c3716", 69700577),
  DrivingModel("Cheddar preview (Nov 5)", "cheddar preview",
               "An earlier, larger Cheddar from comma's model branch. Sunnypilot lists it as Cheddar Model.",
               "875a6b7e1e59a76e1c5d9972371564a4feb1deb9",
               "5520d198bbbe2736b7fbbc432c2d7a97e306db74214aa1677fed70521b9b9eb4", 82558205),
]


def models_root() -> Path:
  # /data survives software updates on the device
  return Path(Paths.comma_home() if PC else "/data") / "stellapilot" / "models"


def selected_index(params: Params | None = None) -> int:
  params = params or Params()
  try:
    index = int(params.get("DrivingModel", return_default=True) or 0)
  except (TypeError, ValueError):
    index = 0
  return index if 0 <= index < len(MODELS) else 0


def selected_model(params: Params | None = None) -> DrivingModel:
  return MODELS[selected_index(params)]


def tinygrad_ref() -> str:
  """A compiled model only runs with the tinygrad that compiled it, so builds are kept per tinygrad commit."""
  try:
    return subprocess.check_output(["git", "-C", os.path.join(BASEDIR, "tinygrad_repo"), "rev-parse", "HEAD"],
                                   stderr=subprocess.DEVNULL, text=True).strip()[:12]
  except (OSError, subprocess.CalledProcessError):
    return "unknown"


def build_dir(model: DrivingModel, tg_ref: str | None = None) -> Path:
  return models_root() / f"tg-{tg_ref or tinygrad_ref()}" / model.oid[:16]


def built_pkl(model: DrivingModel, tg_ref: str | None = None) -> Path | None:
  """The compiled model, or None if it isn't built for this tinygrad yet."""
  if model.builtin:
    return None
  directory = build_dir(model, tg_ref)
  pkl, marker = directory / "driving_tinygrad.pkl", directory / "ok"
  # the builder writes the marker only after compile_onnx.py has checked the saved model
  if pkl.is_file() and marker.is_file() and marker.read_text().strip() == model.oid:
    return pkl
  return None
