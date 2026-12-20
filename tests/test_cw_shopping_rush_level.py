"""货币战争：纯冲级阶段（3 < 等级 < min_level）购物行为的回归测试。

本地差异（见 docs/upstream-delta.md F27）：上游在该阶段升级后直接 continue，
跳过买人和刷新；本地改为升级后仍买人并刷新一次。这里用最小 stub 调用真实
shopping()，锁定「升级 + 买人 + 一次刷新」序列，以及金币不足/备战席满的退出。
"""

from __future__ import annotations

import importlib

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Characters

# 包的 __init__ 把 CurrencyWars 名字绑定成类，显式取模块以拿到模块级函数（若有需要）
main_module = importlib.import_module("tasks.currency_wars.CurrencyWars")

NAME_BOX = [[100, 6], [130, 6], [130, 40], [100, 40]]  # 中心 x≈115 → 槽位 0


class _Operator:
    def __init__(self, ocr_result):
        self.window_context = type("WC", (), {"width": 1920})()
        self.ocr_result = ocr_result
        self.pressed: list[str] = []
        self.clicked: list[tuple] = []

    def ocr(self, *args):
        return self.ocr_result

    def press_key(self, key):
        self.pressed.append(key)

    def sleep(self, *args):
        pass

    def click_point(self, x, y, **kwargs):
        self.clicked.append((x, y))

    def move_to(self, *args):
        pass


class _ShoppingStub:
    shopping = CurrencyWars.shopping
    _strategy_stars_ready_except_first = CurrencyWars._strategy_stars_ready_except_first
    handle_special_event = lambda self: None  # noqa: E731

    def __init__(self, *, ocr_result, coins, levels, is_overclock=True, min_coins=0):
        self.operator = _Operator(ocr_result)
        self.store_area = [(0.25, 0.18), (0.40, 0.18), (0.55, 0.18),
                           (0.68, 0.18), (0.80, 0.18)]
        self.strategy_characters = {"那刻夏": 3}
        self.strategy_first_character = None
        self.on_field_character = []
        self.off_field_character = []
        self.skip_shop_refresh = False
        self.is_overclock = is_overclock
        self.min_coins = min_coins
        self.min_level = 7
        self.mid_level = 10
        self._coins = iter(coins)
        self._levels = iter(levels)

    def get_level(self):
        return next(self._levels)

    def get_coins(self):
        return next(self._coins)


def _fresh_target():
    char = Characters.get_character("那刻夏")
    char.stars = 0
    return char


def test_rush_level_upgrades_buys_and_refreshes_once():
    """低等级阶段不再跳过：升级 1 次、买人、刷新 1 次（剩余金币再刷一次会白花）。"""
    _fresh_target()
    stub = _ShoppingStub(
        ocr_result=[(NAME_BOX, "那刻夏", 0.9)],
        coins=[40, 40],  # 第 2 轮金币与上一轮相同 → 退出循环
        levels=[5, 7],
    )

    stub.shopping()

    assert stub.operator.pressed.count("f") == 1
    assert stub.operator.pressed.count("d") == 1
    assert (0.25, 0.18) in stub.operator.clicked  # 买了槽位 0 的目标角色
    assert stub.operator.clicked[-1] == (0.5, 0.55)  # 关闭商店


def test_rush_level_does_not_refresh_when_coins_below_two():
    """升级后金币不足 2 时不刷新，避免透支。"""
    stub = _ShoppingStub(
        ocr_result=[],
        coins=[5, 5],
        levels=[5, 7],
    )

    stub.shopping()

    assert stub.operator.pressed.count("f") == 1
    assert stub.operator.pressed.count("d") == 0


def test_rush_level_stops_when_bench_is_full():
    """备战席已满（OCR 含「备」）时结束购物，不再刷新。"""
    stub = _ShoppingStub(
        ocr_result=[(NAME_BOX, "备战席已满", 0.9)],
        coins=[40],
        levels=[5],
    )

    stub.shopping()

    assert stub.operator.pressed == ["f"]
    assert stub.operator.clicked[-1] == (0.5, 0.55)


def test_spend_all_ignores_min_coins_reserve():
    """最终关卡前停止任务开启时：金币低于 min_coins 也继续刷新，直到不足 4。"""
    stub = _ShoppingStub(
        ocr_result=[],
        coins=[20, 18, 16, 14, 12, 10, 8, 6, 4, 2],
        levels=[7] * 10,
        is_overclock=False,
        min_coins=30,
    )
    stub.mid_level = 7  # 不触发升级，只验证刷新花光金币

    stub.shopping(spend_all=True)

    assert stub.operator.pressed.count("d") == 9
    assert stub.operator.clicked[-1] == (0.5, 0.55)


def test_default_shopping_keeps_min_coins_reserve():
    """默认购物仍遵守 min_coins 保留线（对比 spend_all）。"""
    stub = _ShoppingStub(
        ocr_result=[],
        coins=[20],
        levels=[7],
        is_overclock=False,
        min_coins=30,
    )

    stub.shopping()

    assert stub.operator.pressed == []
    assert stub.operator.clicked[-1] == (0.5, 0.55)
