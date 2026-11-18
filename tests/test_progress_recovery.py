import unittest
from pointnav.controllers import FORWARD, LEFT
from pointnav.progress_recovery import ProgressRecovery


class ProgressRecoveryTests(unittest.TestCase):
    def actions(self, distances):
        ctrl = ProgressRecovery()
        return [ctrl.act((d,0)) for d in distances]

    def test_three_stationary_forwards_trigger(self):
        self.assertEqual(self.actions([4]*4), [FORWARD]*3+[LEFT])

    def test_directional_slow_slide_continues(self):
        self.assertEqual(self.actions([4-i*.018 for i in range(12)]), [FORWARD]*12)

    def test_small_net_motion_after_six_forwards_triggers(self):
        self.assertEqual(self.actions([4-i*.004 for i in range(7)]), [FORWARD]*6+[LEFT])

    def test_slow_oscillation_has_zero_net_progress(self):
        self.assertEqual(self.actions([4,3.98,4,3.98,4,3.98,4]), [FORWARD]*6+[LEFT])
