"""货币战争：出战前清理备战席非攻略角色的回归测试。

场景（20261216 日志）：场上已满员后，新来的攻略角色只能替换场上的低优先级角色，
备战席里的非攻略角色不会再有机会上场，留着只会占备战席格子、挡住商店购买。
因此在出战前（``place_character`` → ``sell_character`` 之后）增加一步：
场上满员时，把备战席中的非攻略角色全部卖掉；未满员时保留（还能用来补人口）。
"""

from __future__ import annotations

from types import SimpleNamespace

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Character, Positioning

SELL_AREA = (0.05, 0.86)


class _FakeOperator:
    """只实现出售拖拽用到的接口，不启动游戏。"""

    type = "Local"
    window_context = SimpleNamespace(width=1920, height=1080)

    def __init__(self):
        self.drags: list[tuple] = []

    def drag_to(self, *args, **kwargs):
        self.drags.append(args)

    def sleep(self, *args, **kwargs):
        pass


def _character(name: str, *, cost: int = 1, stars: int = 0, is_placed: bool = False) -> Character:
    return Character(name, cost, Positioning.OnOffField, stars=stars, is_placed=is_placed)


def _task(operator: _FakeOperator | None = None) -> CurrencyWars:
    task = CurrencyWars.__new__(CurrencyWars)
    task.operator = operator or _FakeOperator()
    task.strategy_characters = {"攻略角色": 2}
    task.strategy_flexible_names = set()
    task.on_field_character = [None, None, None, None]
    task.off_field_character = [None] * 6
    task.in_hand_character = [None] * 9
    task.in_hand_area = [(0.2 + i * 0.06, 0.844) for i in range(9)]
    task.max_team_size = 3
    return task


def test_field_full_sells_bench_non_strategy_characters():
    """场满时卖掉备战席里的非攻略角色，攻略角色不动。"""
    task = _task()
    task.on_field_character[0] = _character("攻略角色", cost=2)
    task.on_field_character[1] = _character("场上一号")
    task.on_field_character[2] = _character("场上二号")
    non_strategy_a = _character("非攻略甲")
    strategy = _character("攻略角色", cost=2)
    non_strategy_b = _character("非攻略乙")
    task.in_hand_character[1] = non_strategy_a
    task.in_hand_character[2] = strategy
    task.in_hand_character[4] = non_strategy_b

    assert task.sell_in_hand_non_strategy_characters() is True

    assert [call[:2] for call in task.operator.drags] == [
        task.in_hand_area[1],
        task.in_hand_area[4],
    ]
    assert all(call[2:] == SELL_AREA for call in task.operator.drags)
    assert task.in_hand_character[1] is None
    assert task.in_hand_character[2] is strategy
    assert task.in_hand_character[4] is None
    assert task.in_hand_character_count == 1


def test_field_not_full_keeps_bench_non_strategy_characters():
    """场上未满员时不卖：非攻略角色还能用来补人口。"""
    task = _task()
    task.on_field_character[0] = _character("攻略角色", cost=2)
    task.on_field_character[1] = _character("场上一号")
    task.in_hand_character[0] = _character("非攻略甲")

    assert task.sell_in_hand_non_strategy_characters() is False

    assert task.operator.drags == []
    assert task.in_hand_character[0] is not None


def test_field_full_with_only_strategy_characters_does_nothing():
    """场满但备战席全是攻略角色时不卖任何东西。"""
    task = _task()
    for i in range(3):
        task.on_field_character[i] = _character(f"场上一号{i}")
    task.in_hand_character[0] = _character("攻略角色", cost=2)
    task.in_hand_character[1] = _character("攻略角色二号", cost=2)
    task.strategy_characters["攻略角色二号"] = 2

    assert task.sell_in_hand_non_strategy_characters() is False
    assert task.operator.drags == []
    assert task.in_hand_character[0] is not None
    assert task.in_hand_character[1] is not None


def test_handle_sell_character_never_sells_strategy_characters():
    """只自动出售非攻略角色：攻略角色即使达标且同名在场也不会被卖（避免误卖 2 星绯英）。"""
    task = _task()
    task.in_hand_character[0] = _character("非攻略甲")
    maxed_placed = _character("攻略角色", cost=2, stars=2, is_placed=True)
    task.in_hand_character[1] = maxed_placed
    not_ready = _character("攻略角色三号", cost=2, stars=1, is_placed=False)
    task.strategy_characters["攻略角色三号"] = 2
    task.in_hand_character[2] = not_ready

    assert task._handle_sell_character() is True

    assert [call[:2] for call in task.operator.drags] == [task.in_hand_area[0]]
    assert task.in_hand_character[0] is None
    assert task.in_hand_character[1] is maxed_placed
    assert maxed_placed.is_placed is True
    assert task.in_hand_character[2] is not_ready


def test_sell_character_does_not_force_sell_strategy_characters():
    """备战席满 8 且全是攻略角色时跳过出售，不再 force 全卖。"""
    task = _task()
    task.strategy_characters = {"攻略角色": 2}
    for i in range(8):
        task.in_hand_character[i] = _character("攻略角色", cost=2, stars=2, is_placed=True)

    assert task.sell_character() is False

    assert task.operator.drags == []
    assert task.in_hand_character_count == 8
