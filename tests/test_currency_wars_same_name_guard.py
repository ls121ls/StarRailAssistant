"""货币战争：同名角色不能用备战席副本替换已在场的同名角色。

背景：同名角色共享 ``Character`` 单例，备战席不读取星级；此前会出现备战席的
1 星花火替换掉场上 2 星花火的情况。约定：只按名字拦截，不读取备战席星级——
同名角色已经在场时，备战席里的同名副本一律不参与放置/替换。
"""

from __future__ import annotations

from types import SimpleNamespace

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Character, Positioning


def _character(name: str, *, cost: int = 2, positioning: Positioning = Positioning.OnField,
               priority: int | None = None, is_placed: bool = False) -> Character:
    return Character(name, cost, positioning, priority=priority, is_placed=is_placed)


def _task() -> CurrencyWars:
    task = CurrencyWars.__new__(CurrencyWars)
    task.operator = SimpleNamespace(sleep=lambda *args, **kwargs: None)
    task.strategy_characters = {}
    task.strategy_flexible_names = set()
    task.on_field_character = [None, None, None, None]
    task.off_field_character = [None] * 6
    task.in_hand_character = [None] * 9
    task.max_team_size = 3
    return task


def _fake_swap(task: CurrencyWars):
    areas = {
        "on_field": task.on_field_character,
        "off_field": task.off_field_character,
        "in_hand": task.in_hand_character,
    }

    def swap(source_area_type, source_index, target_area_type, target_index):
        source = areas[source_area_type]
        target = areas[target_area_type]
        moving = source[source_index]
        displaced = target[target_index]
        target[target_index] = moving
        source[source_index] = displaced
        if moving is not None:
            moving.is_placed = target_area_type != "in_hand"
        if displaced is not None:
            displaced.is_placed = source_area_type != "in_hand"
        return True

    return swap


def _setup(monkeypatch, task: CurrencyWars) -> None:
    monkeypatch.setattr(task, "swap_character_between_areas", _fake_swap(task))
    monkeypatch.setattr(task, "handle_special_event", lambda: None)


def test_bench_copy_does_not_replace_fielded_same_name(monkeypatch):
    """场上有同名角色时，即使备战席副本 is_placed=False 且 priority 更高也不替换。"""
    task = _task()
    task.strategy_characters = {"花火": 2, "攻略甲": 2}
    task.on_field_character = [
        _character("花火", priority=96, is_placed=True),
        _character("低优先", cost=1, priority=1),
        _character("攻略甲", priority=99),
        None,
    ]
    bench_copy = _character("花火", priority=96, is_placed=False)
    task.in_hand_character[0] = bench_copy
    _setup(monkeypatch, task)

    assert task.place_character() is True

    assert task.in_hand_character[0] is bench_copy
    assert bench_copy.is_placed is False
    assert [c.name if c else None for c in task.on_field_character] == ["花火", "低优先", "攻略甲", None]


def test_flexible_bench_copy_does_not_replace_fielded_same_name(monkeypatch):
    """通用角色同名已在场时，备战席副本也不能替换场上的同名角色。"""
    task = _task()
    task.strategy_flexible_names = {"绯英"}
    task.strategy_characters = {"绯英": 2, "攻略甲": 2}
    task.on_field_character = [
        _character("攻略甲", priority=99),
        _character("低优先", cost=1, priority=1),
        None,
        None,
    ]
    task.off_field_character[0] = _character(
        "绯英", positioning=Positioning.OnOffField, priority=88, is_placed=True)
    bench_copy = _character(
        "绯英", positioning=Positioning.OnOffField, priority=88, is_placed=False)
    task.in_hand_character[0] = bench_copy
    _setup(monkeypatch, task)

    assert task.place_flexible_field_character(0) is False

    assert task.off_field_character[0].is_placed is True
    assert task.in_hand_character[0] is bench_copy
    assert bench_copy.is_placed is False


def test_place_to_target_skips_same_name_replacement_candidate(monkeypatch):
    """满员替换时，同名在场角色不能作为被替换目标。"""
    task = _task()
    task.on_field_character = [
        _character("花火", priority=96, is_placed=True),
        _character("低优先", cost=1, priority=1),
        _character("攻略甲", priority=99),
        None,
    ]
    bench_copy = _character("花火", priority=96, is_placed=False)
    task.in_hand_character[0] = bench_copy
    _setup(monkeypatch, task)

    # 绕过 place_character 的同名前置拦截，直接验证 _place_to_target 的候选过滤
    assert task._place_to_target(0, task.on_field_character, "前台") is False

    assert task.in_hand_character[0] is bench_copy
    assert [c.name if c else None for c in task.on_field_character] == ["花火", "低优先", "攻略甲", None]
