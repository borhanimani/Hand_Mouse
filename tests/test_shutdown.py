# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
import unittest

from handmouse.shutdown import ShutdownCoordinator


class ShutdownTests(unittest.TestCase):
    def test_steps_run_in_the_order_they_were_added(self):
        order = []
        coordinator = ShutdownCoordinator()
        for name in ("inputs", "camera", "windows"):
            coordinator.add(name, lambda n=name: order.append(n))
        report = coordinator.run()
        self.assertEqual(order, ["inputs", "camera", "windows"])
        self.assertTrue(report.ok)
        self.assertEqual([s.name for s in report.steps], order)

    def test_a_failing_step_does_not_stop_the_next_ones(self):
        order = []

        def broken():
            raise RuntimeError("boom")

        coordinator = ShutdownCoordinator()
        coordinator.add("inputs", broken)
        coordinator.add("camera", lambda: order.append("camera"))
        report = coordinator.run()
        self.assertEqual(order, ["camera"])
        self.assertFalse(report.ok)
        self.assertEqual([s.name for s in report.failed], ["inputs"])
        self.assertEqual(report.step("inputs").detail, "RuntimeError")  # the type only, never data

    def test_a_step_that_returns_false_is_reported_as_not_finished(self):
        coordinator = ShutdownCoordinator()
        coordinator.add("camera", lambda: False)
        report = coordinator.run()
        self.assertFalse(report.ok)
        self.assertEqual(report.step("camera").detail, "did not finish")

    def test_a_slow_step_is_flagged(self):
        ticks = iter([0.0, 5.0])
        coordinator = ShutdownCoordinator(clock=lambda: next(ticks))
        coordinator.add("camera", lambda: True, budget_s=2.0)
        step = coordinator.run().step("camera")
        self.assertTrue(step.ok)
        self.assertIn("slow", step.detail)


if __name__ == "__main__":
    unittest.main()
