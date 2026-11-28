"""回归盘点收尾、超时和重复记录的边界。"""

import unittest

from inventory_sim import inventory


class InventoryTest(unittest.TestCase):
    def test_found_all_before_full_audit_timeout(self):
        cards = ["A", "B", "C", "D"]
        audit = inventory(cards, {"A", "B"}, 3, require_full_audit=True)
        self.assertEqual((audit.termination, audit.missing), ("到达步数上限", ()))
        result = inventory(cards, {"A", "B"}, 3)
        self.assertEqual((result.termination, result.step), ("清单完成", 2))
        self.assertEqual([event["event"] for event in result.events],
                         ["开始盘点", "确认卡片", "确认卡片", "清单已找齐", "盘点结束"])

    def test_confirmation_on_last_budget_step_takes_precedence(self):
        result = inventory(["A", "B", "C"], {"A", "B"}, 2)
        self.assertEqual((result.termination, result.step), ("清单完成", 2))

    def test_duplicate_or_unlisted_card_cannot_complete_manifest(self):
        result = inventory(["A", "A", "X", "B"], {"A", "B"}, 3)
        self.assertEqual(result.termination, "到达步数上限")
        self.assertEqual((result.confirmed, result.missing), (("A",), ("B",)))
        self.assertEqual(result.events[-1]["missing"], ["B"])

    def test_exhausting_drawers_reports_still_missing(self):
        result = inventory(["A", "X"], {"A", "B"}, 2)
        self.assertEqual((result.termination, result.missing), ("检查完毕", ("B",)))

    def test_empty_drawers_end_at_zero(self):
        result = inventory([], {"A"}, 4)
        self.assertEqual((result.termination, result.step), ("检查完毕", 0))


if __name__ == "__main__":
    unittest.main()
