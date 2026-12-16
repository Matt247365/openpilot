from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.desire_helper import DesireHelper


def carstate(v_mph, left=False, right=False, left_bsm=False, right_bsm=False):
  return car.CarState.new_message(vEgo=v_mph * CV.MPH_TO_MS, leftBlinker=left, rightBlinker=right,
                                  leftBlindspot=left_bsm, rightBlindspot=right_bsm)


class TestLaneTurnDesire(OpenpilotTestCase):
  def setup_method(self):
    self.params = Params()
    self.params.put_bool("LaneTurnDesire", True, block=True)
    self.params.put("LaneTurnValue", 19.0, block=True)

  def desire(self, cs, lateral_active=True):
    dh = DesireHelper()
    dh.update(cs, lateral_active, 0.0)
    return dh.desire

  def test_turns_below_speed(self):
    assert self.desire(carstate(10, left=True)) == log.Desire.turnLeft
    assert self.desire(carstate(10, right=True)) == log.Desire.turnRight

  def test_no_turn_at_or_above_speed(self):
    assert self.desire(carstate(19.5, left=True)) == log.Desire.none
    assert self.desire(carstate(30, right=True)) == log.Desire.none

  def test_capped_below_lane_change_speed(self):
    self.params.put("LaneTurnValue", 40.0, block=True)
    assert self.desire(carstate(19.9, left=True)) == log.Desire.turnLeft
    assert self.desire(carstate(20.5, left=True)) == log.Desire.none

  def test_blindspot_and_hazards_block(self):
    assert self.desire(carstate(10, left=True, left_bsm=True)) == log.Desire.none
    assert self.desire(carstate(10, left=True, right=True)) == log.Desire.none

  def test_disabled(self):
    self.params.put_bool("LaneTurnDesire", False, block=True)
    assert self.desire(carstate(10, left=True)) == log.Desire.none
