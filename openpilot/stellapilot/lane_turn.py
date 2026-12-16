"""Lane turn desire, ported from sunnypilot (MIT, Haibin Wen, sunnypilot and contributors).

Below a set speed, a turn signal asks the driving model to turn instead of change lanes.
"""
from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.params import Params

LANE_CHANGE_SPEED_MIN = 20 * CV.MPH_TO_MS  # lane changes start here, so turns must stay below it
PARAM_READ_PERIOD = 50  # frames, 2.5 s at the model rate


class LaneTurnController:
  def __init__(self):
    self.params = Params()
    self.desire = log.Desire.none
    self.frame = 0
    self.read_params()

  def read_params(self) -> None:
    self.enabled = self.params.get_bool("LaneTurnDesire")
    value = float(self.params.get("LaneTurnValue", return_default=True)) * CV.MPH_TO_MS
    self.max_speed = min(LANE_CHANGE_SPEED_MIN, value)

  def update(self, carstate) -> int:
    if self.frame % PARAM_READ_PERIOD == 0:
      self.read_params()
    self.frame += 1

    left = carstate.leftBlinker and not carstate.rightBlinker
    right = carstate.rightBlinker and not carstate.leftBlinker
    slow = carstate.vEgo < self.max_speed

    if not self.enabled or not slow:
      self.desire = log.Desire.none
    elif left and not carstate.leftBlindspot:
      self.desire = log.Desire.turnLeft
    elif right and not carstate.rightBlindspot:
      self.desire = log.Desire.turnRight
    else:
      self.desire = log.Desire.none
    return self.desire
