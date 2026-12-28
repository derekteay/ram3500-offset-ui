import unittest
from unittest.mock import patch

import numpy as np

from opendbc.car.structs import car
from openpilot.selfdrive.locationd.models.car_kf import States
from openpilot.selfdrive.locationd.paramsd import VehicleParamsLearner, check_valid_with_hysteresis
from openpilot.sunnypilot.selfdrive.locationd import ram_offset


class TestRamOffsetLimits(unittest.TestCase):
  def test_boundaries(self):
    for limit, recovery in ram_offset.PROFILES:
      for sign in (-1, 1):
        for valid, threshold in ((True, limit), (False, recovery)):
          self.assertTrue(check_valid_with_hysteresis(valid, sign * (threshold - 0.001), limit, recovery))
          self.assertFalse(check_valid_with_hysteresis(valid, sign * threshold, limit, recovery))

  def test_learner_snapshot_and_both_offset_checks(self):
    cp = car.CarParams(brand="chrysler", carFingerprint="RAM_HD_5TH_GEN", steerRatio=19.,
                       carFw=[{"address": address, "fwVersion": fw} for address, fw in
                              [(0x742, b"68620919AC"), (0x7e0, b"69421492AA")]])
    for pair in ram_offset.PROFILES:
      limit, recovery = pair
      with patch.object(ram_offset, "read_profile", return_value=pair) as read:
        # Supply estimates directly to the real message validation path.
        with patch("openpilot.selfdrive.locationd.paramsd.CarKalman") as model:
          model.initial_x = np.zeros(9)
          model.return_value.x = np.zeros(9)
          model.return_value.x[States.STEER_RATIO] = 19.
          model.return_value.x[States.STIFFNESS] = 1.
          model.return_value.P = np.zeros((9, 9))
          standalone = VehicleParamsLearner(cp, 19., 1., 0.)
          self.assertEqual(standalone.offset_limits, (10, 8))
          learner = VehicleParamsLearner(cp, 19., 1., 0., use_saved_limits=True)
        read.return_value = (10, 8)
        for average in (True, False):
          for value, expected in ((limit - 0.5, True), (limit + 0.5, False),
                                  (recovery + 0.5, False), (recovery - 0.5, True)):
            # Isolate average offset from the total, then total from average.
            slow = value if average else 0.
            fast = -value if average else value
            learner.kf.x[States.ANGLE_OFFSET] = np.radians(slow)
            learner.kf.x[States.ANGLE_OFFSET_FAST] = np.radians(fast)
            learner.angle_offset, learner.avg_angle_offset = slow + fast, slow
            msg = learner.get_msg(True).vehicleParameters
            self.assertEqual(msg.angleOffsetAverageValid, expected if average else True)
            self.assertEqual(msg.angleOffsetValid, True if average else expected)
            self.assertEqual(msg.valid, expected)
        read.assert_called_once()
