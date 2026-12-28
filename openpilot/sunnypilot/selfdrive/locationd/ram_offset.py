"""Learned steering offset limits for the 2024 RAM HD firmware in this branch."""
import os
from pathlib import Path

from openpilot.common.utils import atomic_write

# (invalidate at, recover below), in steering-wheel degrees.
PROFILES = ((10, 8), (12, 10), (14, 12))
DEFAULT = PROFILES[0]
_FIRMWARE = {(0x742, b"68620919AC"), (0x7e0, b"69421492AA")}

# This release ships a compiled Params registry. Use an independent, atomic
# preference so a Python-only update works without rebuilding libparams_c.
_ROOT = Path("/data/community") if Path("/AGNOS").is_file() else Path.home() / (".comma" + os.getenv("OPENPILOT_PREFIX", ""))
PROFILE_PATH = _ROOT / "ram3500-offset-ui" / "offset-limit-deg"


def supported(cp) -> bool:
  return (cp is not None and cp.brand == "chrysler" and cp.carFingerprint == "RAM_HD_5TH_GEN"
          and _FIRMWARE.issubset((fw.address, fw.fwVersion) for fw in cp.carFw))


def read_profile() -> tuple[int, int]:
  try:
    with PROFILE_PATH.open("rb") as f:
      raw = f.read(4)
  except OSError:
    return DEFAULT
  return next((pair for pair in PROFILES if raw == f"{pair[0]}\n".encode()), DEFAULT)


def save_profile(pair: tuple[int, int]) -> None:
  if pair not in PROFILES:
    raise ValueError("Unknown RAM steering offset limits")
  if pair == DEFAULT:
    PROFILE_PATH.unlink(missing_ok=True)
    return
  PROFILE_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
  with atomic_write(str(PROFILE_PATH), overwrite=True) as f:
    f.write(f"{pair[0]}\n")
    f.flush()
    os.fsync(f.fileno())


def drive_profile(cp) -> tuple[int, int]:
  return read_profile() if supported(cp) else DEFAULT
