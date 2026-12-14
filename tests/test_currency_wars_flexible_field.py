"""货币战争：攻略 on_off_field（前后台通用角色）的回归测试。

这类角色既能补前台也能补后台，满员时只替换非攻略角色，不能把攻略指定的核心挤下去。
攻略文件里每份都要带这个字段，且角色必须在角色表中，否则商店会买错人。
"""

import json
from pathlib import Path
from unittest.mock import PropertyMock

import pytest

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Characters, Positioning

ROOT = Path(__file__).resolve().parents[1]
STRATEGIES = ROOT / "tasks" / "currency_wars" / "strategies"
TEST_CHARACTERS = ("绯英", "开拓者", "真珠", "银狼LV.999", "云璃", "黑天鹅")


@pytest.fixture(autouse=True)
def reset_character_placement():
    """角色是模块级单例，跨测试要清掉 is_placed 残留。"""
    def clear():
        for name in TEST_CHARACTERS:
            character = Characters.get_character(name)
            if character is not None:
                character.is_placed = False
    clear()
    yield
    clear()


def _bare_task() -> CurrencyWars:
    """只保留攻略加载/布阵所需属性的最小对象。"""
    task = CurrencyWars.__new__(CurrencyWars)
    task.strategy_characters = {}
    task.strategy_flexible_names = set()
    task.strategy_special_events = {}
    task.strategy_code = ""
    task.recommend_invest_strategies = ()
    task.recommend_environments = ()
    task.recommended_strategy_matcher = None
    task.recommend_encounter_partners = ""
    task.max_team_size = 4
    return task


def _fake_swap(task: CurrencyWars):
    """把备战席到场上的对换留在内存里，避免测试触碰真实操作器。"""
    def swap(source_area_type, source_index, target_area_type, target_index):
        assert source_area_type == "in_hand"
        character = task.in_hand_character[source_index]
        target = (task.on_field_character if target_area_type == "on_field"
                  else task.off_field_character)
        target[target_index] = character
        task.in_hand_character[source_index] = None
        character.is_placed = True
        return True
    return swap


def test_load_strategy_registers_flexible_characters(tmp_path):
    """on_off_field 要与 on_field/off_field 同级生效，并与攻略角色同级优先级。"""
    path = tmp_path / "flex.json"
    path.write_text(json.dumps({
        "title": "测试",
        "on_field": {"银狼LV.999": 1},
        "off_field": {"真珠": 1, "开拓者": 1},
        "on_off_field": {"绯英": 1, "开拓者": 2},
    }, ensure_ascii=False), encoding="utf-8")
    task = _bare_task()
    touched = [Characters.get_character(n) for n in ("绯英", "开拓者", "真珠", "银狼LV.999")]
    before = [(c.priority, c.position) for c in touched]

    try:
        task.load_strategy(str(path))

        feiying = Characters.get_character("绯英")
        trailblazer = Characters.get_character("开拓者")
        assert feiying.position == Positioning.OnOffField
        assert feiying.priority == 99
        assert task.strategy_flexible_names == {"绯英", "开拓者"}
        assert task.strategy_characters["绯英"] == 1
        # 同时在 off_field 和 on_off_field 里时，保留 off_field 写好的星级
        assert task.strategy_characters["开拓者"] == 1
        assert Characters.get_character("真珠").position == Positioning.OffField
    finally:
        for character, (priority, position) in zip(touched, before):
            character.priority = priority
            character.position = position
        task.unload_strategy()


def test_flexible_character_replaces_non_strategy_in_back_field(monkeypatch):
    """满员时优先换掉后台的非攻略角色，前台的攻略核心不能被动。"""
    task = _bare_task()
    silver_wolf = Characters.get_character("银狼LV.999")
    pearl = Characters.get_character("真珠")
    feiying = Characters.get_character("绯英")
    yunli = Characters.get_character("云璃")       # 前台非攻略
    black_swan = Characters.get_character("黑天鹅")  # 后台非攻略
    task.strategy_characters = {silver_wolf.name: 1, pearl.name: 1, feiying.name: 1}
    task.strategy_flexible_names = {feiying.name}
    task.on_field_character = [silver_wolf, yunli, None, None]
    task.off_field_character = [pearl, black_swan, None, None]
    task.in_hand_character = [feiying, None] * 5
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=4))
    monkeypatch.setattr(task, "swap_character_between_areas", _fake_swap(task))

    assert task.place_flexible_field_character(0) is True

    assert task.off_field_character == [pearl, feiying, None, None]
    assert task.on_field_character == [silver_wolf, yunli, None, None]
    assert feiying.is_placed is True
    assert black_swan.is_placed is False


def test_flexible_character_keeps_strategy_lineup(monkeypatch):
    """场上只有攻略角色时不替换：通用角色不能挤掉核心。"""
    task = _bare_task()
    silver_wolf = Characters.get_character("银狼LV.999")
    pearl = Characters.get_character("真珠")
    feiying = Characters.get_character("绯英")
    task.strategy_characters = {silver_wolf.name: 1, pearl.name: 1, feiying.name: 1}
    task.strategy_flexible_names = {feiying.name}
    task.on_field_character = [silver_wolf, None, None, None]
    task.off_field_character = [pearl, None, None, None]
    task.in_hand_character = [feiying, None] * 5
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=4))
    monkeypatch.setattr(task, "swap_character_between_areas", _fake_swap(task))

    assert task.place_flexible_field_character(0) is False

    assert task.on_field_character[0] is silver_wolf
    assert task.off_field_character[0] is pearl
    assert feiying.is_placed is False


def test_flexible_character_fills_front_slot_first(monkeypatch):
    """未满员时先补前台空位，再考虑后台。"""
    task = _bare_task()
    feiying = Characters.get_character("绯英")
    task.strategy_flexible_names = {feiying.name}
    task.on_field_character = [None, None, None, None]
    task.off_field_character = [None] * 6
    task.in_hand_character = [feiying, None] * 5
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=2))
    monkeypatch.setattr(task, "swap_character_between_areas", _fake_swap(task))

    assert task.place_flexible_field_character(0) is True

    assert task.on_field_character[0] is feiying
    assert all(c is None for c in task.off_field_character)


def test_place_character_runs_flexible_pass(monkeypatch):
    """三轮布阵中，通用角色只在第三轮被处理，不被前台/后台两轮锁死。"""
    task = _bare_task()
    feiying = Characters.get_character("绯英")
    task.strategy_flexible_names = {feiying.name}
    task.in_hand_character = [feiying] + [None] * 9
    calls = []
    task.operator = type("_Op", (), {
        "sleep": staticmethod(lambda *_: None),
    })()
    monkeypatch.setattr(task, "handle_special_event", lambda: None)
    monkeypatch.setattr(task, "place_flexible_field_character",
                        lambda index: calls.append(index) or True)
    monkeypatch.setattr(task, "ensure_on_field_not_empty", lambda: True)

    assert task.place_character() is True

    assert calls == [0]


def test_every_strategy_declares_valid_flexible_characters():
    """18 份攻略都要带 on_off_field，角色存在且不超过 10 个。"""
    files = sorted(STRATEGIES.glob("*.json"))
    assert len(files) == 18
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        flex = data.get("on_off_field")
        assert isinstance(flex, dict), path.name
        assert 0 < len(flex) <= 10, path.name
        for name in flex:
            assert Characters.get_character(name) is not None, (path.name, name)
        names = (set(data.get("on_field", {})) | set(data.get("off_field", {}))) & set(flex)
        assert not names, (path.name, names)
