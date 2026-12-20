"""货币战争：场上角色（除首位攻略角色外）星级达标后不再刷新商店的回归测试。

背景（20261220 日志）：2-5 之后场上除首位攻略角色（银狼LV.999，目标 3 星）外
其余角色都已达到 2 星目标，但 2-6/2-7/3-1/3-2 的购物循环仍反复按 d 刷新商店
（每次 2 金币）却买不到任何角色。规则：这些角色全部达标后跳过商店刷新，
仍保留当前商店购买与升级（按 f 买经验）；spend_all（3-7 前花光金币）除外。
"""

from __future__ import annotations

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Character, Positioning


class _Operator:
    def __init__(self, ocr_result=None):
        self.window_context = type("WC", (), {"width": 1920})()
        self.ocr_result = ocr_result or []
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


def _character(name: str, *, stars: int, priority: int = 90, cost: int = 1) -> Character:
    char = Character(name, cost, Positioning.OnOffField)
    char.stars = stars
    char.priority = priority
    return char


class _ShoppingStub:
    shopping = CurrencyWars.shopping
    _strategy_stars_ready_except_first = CurrencyWars._strategy_stars_ready_except_first
    handle_special_event = lambda self: None  # noqa: E731

    def __init__(self, *, on_field, off_field=None, first="主C", targets=None,
                 coins=(40,), levels=(7,), min_level=7, mid_level=7,
                 is_overclock=True, min_coins=0):
        self.operator = _Operator()
        self.store_area = [(0.25, 0.18), (0.40, 0.18), (0.55, 0.18),
                           (0.68, 0.18), (0.80, 0.18)]
        self.strategy_characters = targets or {"主C": 3, "副C": 2}
        self.strategy_first_character = first
        self.on_field_character = list(on_field)
        self.off_field_character = list(off_field or [])
        self.skip_shop_refresh = False
        self.is_overclock = is_overclock
        self.min_coins = min_coins
        self.min_level = min_level
        self.mid_level = mid_level
        self._coins = iter(coins)
        self._levels = iter(levels)

    def get_level(self):
        return next(self._levels)

    def get_coins(self):
        return next(self._coins)


def _ready_lineup():
    """主C（首位攻略角色，目标 3 星）只有 1 星，其余场上攻略角色均已 2 星。"""
    return (
        _character("主C", stars=1, priority=99),
        _character("副C", stars=2, priority=96),
    )


def test_stars_ready_ignores_first_strategy_character():
    stub = _ShoppingStub(on_field=_ready_lineup())
    assert stub._strategy_stars_ready_except_first() is True


def test_stars_not_ready_when_other_field_character_below_target():
    stub = _ShoppingStub(on_field=(_character("主C", stars=1, priority=99),
                                   _character("副C", stars=1, priority=96)))
    assert stub._strategy_stars_ready_except_first() is False


def test_stars_ready_checks_off_field_strategy_characters_too():
    stub = _ShoppingStub(on_field=(_character("主C", stars=1, priority=99),),
                         off_field=(_character("副C", stars=2, priority=94),))
    assert stub._strategy_stars_ready_except_first() is True
    stub.off_field_character[0].stars = 1
    assert stub._strategy_stars_ready_except_first() is False


def test_stars_not_ready_when_no_other_strategy_character_on_field():
    """开局只有首位攻略角色（或只有非攻略角色）时不能误判为达标。"""
    stub = _ShoppingStub(on_field=(_character("主C", stars=1, priority=99),
                                   _character("路人", stars=0, priority=1)))
    assert stub._strategy_stars_ready_except_first() is False


def test_shopping_skips_refresh_when_other_characters_ready():
    """除首位攻略角色外都已达标：不按 d 刷新商店。"""
    stub = _ShoppingStub(on_field=_ready_lineup(), coins=[40, 40], levels=[7, 7])

    stub.shopping()

    assert "d" not in stub.operator.pressed
    assert stub.operator.clicked[-1] == (0.5, 0.55)


def test_shopping_refreshes_when_other_characters_not_ready():
    """有场上攻略角色未达标时仍按 d 刷新商店。"""
    stub = _ShoppingStub(on_field=(_character("主C", stars=1, priority=99),
                                   _character("副C", stars=1, priority=96)),
                         coins=[40, 40], levels=[7, 7])

    stub.shopping()

    assert stub.operator.pressed.count("d") == 1


def test_shopping_skip_refresh_still_upgrades_level():
    """不刷新商店时仍按 f 升级（level < mid_level 且本轮未购买）。"""
    stub = _ShoppingStub(on_field=_ready_lineup(), coins=[32, 28, 24], levels=[7, 7, 7],
                         is_overclock=False, min_coins=25, mid_level=8)

    stub.shopping()

    assert stub.operator.pressed == ["f", "f"]  # 32→28→24，金币低于保留线后退出
    assert "d" not in stub.operator.pressed


def test_rush_level_skips_refresh_when_other_characters_ready():
    """纯冲级阶段（3<等级<min_level）升级后同样不按 d 刷新商店。"""
    stub = _ShoppingStub(on_field=_ready_lineup(), coins=[40, 40], levels=[5, 7],
                         min_level=7, mid_level=8)

    stub.shopping()

    assert stub.operator.pressed == ["f"]
    assert "d" not in stub.operator.pressed


def test_spend_all_still_refreshes_when_stars_ready():
    """3-7 前花光金币（spend_all）不受跳过刷新规则限制。"""
    stub = _ShoppingStub(on_field=_ready_lineup(),
                         coins=[20, 18, 16, 14, 12, 10, 8, 6, 4, 2],
                         levels=[7] * 10, is_overclock=False, min_coins=30, mid_level=7)

    stub.shopping(spend_all=True)

    assert stub.operator.pressed.count("d") == 9
