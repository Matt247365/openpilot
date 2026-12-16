#!/usr/bin/env python3
"""Downloads and compiles the driving model picked in settings, while offroad.

The ONNX file is fetched by sha256 from the storage openpilot's own LFS client uses, then compiled
with the same tinygrad compiler and flags as the model built into this branch
(see openpilot/selfdrive/modeld/SConscript). modeld picks up the result on the next drive.
"""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from openpilot.common.basedir import BASEDIR
from openpilot.common.hardware import AGNOS
from openpilot.common.params import Params
from openpilot.common.swaglog import cloudlog
from openpilot.stellapilot.models.catalog import DrivingModel, build_dir, built_pkl, models_root, selected_model, tinygrad_ref

RETRY_AFTER_FAILURE = 10 * 60  # seconds
TINYGRAD_DIR = os.path.join(BASEDIR, "tinygrad_repo")
COMPILER = os.path.join(TINYGRAD_DIR, "examples", "openpilot", "compile_onnx.py")


def _lfs():
  spec = importlib.util.spec_from_file_location("openpilot_lfs", os.path.join(BASEDIR, "lfs.py"))
  assert spec is not None and spec.loader is not None
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def compile_env() -> tuple[dict[str, str], list[str]]:
  env = dict(os.environ)
  env["PYTHONPATH"] = os.pathsep.join([TINYGRAD_DIR, env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
  if AGNOS:
    env.update(DEV="QCOM", IMAGE="1", FLOAT16="1", NOLOCALS="1", JIT_BATCH_SIZE="0", OPENPILOT_HACKS="1")
    return env, ["taskset", "-c", "0-7"]
  env["DEV"] = "CPU:LLVM"
  return env, []


def set_status(params: Params, status: str) -> None:
  if params.get("DrivingModelStatus") != status:
    params.put("DrivingModelStatus", status)


def build(model: DrivingModel, params: Params, tg_ref: str) -> None:
  lfs = _lfs()
  final_dir = build_dir(model, tg_ref)
  final_dir.parent.mkdir(parents=True, exist_ok=True)
  work = Path(tempfile.mkdtemp(prefix="build-", dir=final_dir.parent))
  try:
    onnx_path, pkl_path = work / "driving_supercombo.onnx", work / "driving_tinygrad.pkl"

    set_status(params, "downloading")
    cloudlog.warning(f"driving model picker: downloading {model.name} ({model.oid})")
    lfs.download_http(model.oid, model.size, onnx_path)
    if onnx_path.stat().st_size != model.size or lfs.hash_file(onnx_path) != model.oid:
      raise RuntimeError("downloaded model failed its sha256 check")

    set_status(params, "building")
    cloudlog.warning(f"driving model picker: compiling {model.name}")
    env, prefix = compile_env()
    # compile_onnx.py checks the saved model against the live one before it exits 0
    subprocess.run([*prefix, "nice", "-n", "10", "python3", COMPILER, str(onnx_path), str(pkl_path), "--out-of-band", "--benchmark-runs", "1"],
                   cwd=TINYGRAD_DIR, env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    onnx_path.unlink()
    (work / "ok").write_text(model.oid)

    shutil.rmtree(final_dir, ignore_errors=True)
    work.rename(final_dir)
  finally:
    shutil.rmtree(work, ignore_errors=True)


def prune(tg_ref: str) -> None:
  """Builds for an older tinygrad can never load again."""
  for directory in models_root().glob("tg-*"):
    if directory.name != f"tg-{tg_ref}":
      shutil.rmtree(directory, ignore_errors=True)
  # a build cut off by going onroad leaves its work directory behind
  for directory in models_root().glob(f"tg-{tg_ref}/build-*"):
    shutil.rmtree(directory, ignore_errors=True)


def main() -> None:
  params = Params()
  tg_ref = tinygrad_ref()
  prune(tg_ref)
  failed: dict[str, float] = {}

  while True:
    model = selected_model(params)
    if model.builtin:
      set_status(params, "")
    elif built_pkl(model, tg_ref) is not None:
      set_status(params, "ready")
    elif time.monotonic() - failed.get(model.oid, -RETRY_AFTER_FAILURE) >= RETRY_AFTER_FAILURE:
      try:
        build(model, params, tg_ref)
        set_status(params, "ready")
        cloudlog.warning(f"driving model picker: {model.name} ready")
      except Exception as e:
        failed[model.oid] = time.monotonic()
        detail = e.stderr.decode(errors="replace")[-2000:] if isinstance(e, subprocess.CalledProcessError) and e.stderr else ""
        cloudlog.exception(f"driving model picker: building {model.name} failed {detail}")
        set_status(params, "failed")
    time.sleep(5)


if __name__ == "__main__":
  main()
