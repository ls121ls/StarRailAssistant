"""货币战争：攻略 on_off_field（前后台通用角色）的回归测试。

这类角色既能补前台也能补后台，满员时优先替换非攻略角色，其次替换优先级更低的
攻略通用角色；不能把 on_field / off_field 专用攻略核心挤下去。
攻略文件里每份都要带这个字段，且角色必须在角色表中，否则商店会买错人。
"""

import json
from pathlib import Path
from unittest.mock import PropertyMock

import pytest

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Character, Characters, Positioning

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
        silver_wolf = Characters.get_character("银狼LV.999")
        pearl = Characters.get_character("真珠")
        assert feiying.position == Positioning.OnOffField
        # 三组共用一条全局递减序列：on_field(99) → off_field(98) → on_off_field(96)
        # 旧实现每组都从 99 编号，组间撞车（流萤 97 被星期日 97 挡住回不了前台）
        assert silver_wolf.priority == 99
        assert pearl.priority == 98
        assert feiying.priority == 96
        # 同时在 off_field 与 on_off_field 出现，按后写入的全局位置计
        assert trailblazer.priority == 95
        assert task.strategy_flexible_names == {"绯英", "开拓者"}
        assert task.strategy_characters["绯英"] == 1
        # 同时在 off_field 和 on_off_field 里时，保留 off_field 写好的星级
        assert task.strategy_characters["开拓者"] == 1
        assert pearl.position == Positioning.OffField
    finally:
        for character, (priority, position) in zip(touched, before):
            character.priority = priority
            character.position = position
        task.unload_strategy()


def test_strategy_priorities_never_collide_across_groups(tmp_path):
    """回归：on_field 末尾角色不能被 on_off_field 的通用角色同优先级卡死。

    20261214 日志：流萤(on_field 第 3 位, 97) 被卡芙卡(98) 换下后无法再换回前台，
    因为通用角色星期日也是 97；改为全局编号后 on_field 一定严格高于通用角色。
    """
    path = tmp_path / "bonds.json"
    path.write_text(json.dumps({
        "on_field": {"银狼LV.999": 1, "卡芙卡": 1, "流萤": 1},
        "off_field": {"真珠": 1, "不死途": 1},
        "on_off_field": {"千冶·刃": 1, "火花": 1, "星期日": 1, "绯英": 1, "开拓者": 1},
    }, ensure_ascii=False), encoding="utf-8")
    task = _bare_task()
    names = ["银狼LV.999", "卡芙卡", "流萤", "真珠", "不死途",
             "千冶·刃", "火花", "星期日", "绯英", "开拓者"]
    touched = [Characters.get_character(n) for n in names]
    before = [(c.priority, c.position) for c in touched]

    try:
        task.load_strategy(str(path))
        on_field = [Characters.get_character(n) for n in ("银狼LV.999", "卡芙卡", "流萤")]
        off_field = [Characters.get_character(n) for n in ("真珠", "不死途")]
        flex = [Characters.get_character(n) for n in ("千冶·刃", "火花", "星期日", "绯英", "开拓者")]

        assert all(a.priority > b.priority for a in on_field for b in off_field + flex)
        assert all(a.priority > b.priority for a in off_field for b in flex)
        assert len({c.priority for c in on_field + off_field + flex}) == 10
        # 流萤一定高于所有通用角色，卡芙卡换下她后还能被换回来
        assert Characters.get_character("流萤").priority > Characters.get_character("星期日").priority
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
    """场上只有攻略专用角色时不替换：通用角色不能挤掉核心。"""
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


def _swapping_swap(task: CurrencyWars):
    """与真实对换一致：被换下的角色回到备战席原槽位，双方 is_placed 同步更新。"""
    def swap(source_area_type, source_index, target_area_type, target_index):
        assert source_area_type == "in_hand"
        incoming = task.in_hand_character[source_index]
        target = (task.on_field_character if target_area_type == "on_field"
                  else task.off_field_character)
        outgoing = target[target_index]
        target[target_index] = incoming
        task.in_hand_character[source_index] = outgoing
        incoming.is_placed = True
        if outgoing is not None:
            outgoing.is_placed = False
        return True
    return swap


def _temp_strategy_characters(*names: str):
    """创建临时角色并返回；用完由调用方从 Characters.characters 移除。"""
    return [Characters.new_character(name) for name in names]


def test_flexible_character_replaces_lower_priority_flexible_strategy(monkeypatch):
    """满员时通用角色可按优先级顶掉另一个通用角色（绯英 91 换下灵砂 88）。"""
    task = _bare_task()
    high, low, core = _temp_strategy_characters("测试通用高", "测试通用低", "测试前台核心")
    high.priority, low.priority, core.priority = 91, 88, 99
    task.strategy_characters = {high.name: 2, low.name: 2, core.name: 2}
    task.strategy_flexible_names = {high.name, low.name}
    task.on_field_character = [core, low, None, None]
    task.off_field_character = [None, None]
    task.in_hand_character = [high] + [None] * 8
    task.max_team_size = 2
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=2))
    monkeypatch.setattr(task, "swap_character_between_areas", _swapping_swap(task))
    try:
        assert task.place_flexible_field_character(0) is True
        assert task.on_field_character == [core, high, None, None]
        assert task.in_hand_character[0] is low
        assert high.is_placed is True
        assert low.is_placed is False
    finally:
        for c in (high, low, core):
            Characters.characters.pop(c.name, None)


def test_flexible_character_does_not_replace_higher_priority_flexible_strategy(monkeypatch):
    """通用角色不能顶掉优先级更高的通用角色（灵砂 88 不会换下绯英 91）。"""
    task = _bare_task()
    high, low, core = _temp_strategy_characters("测试通用高", "测试通用低", "测试前台核心")
    high.priority, low.priority, core.priority = 91, 88, 99
    task.strategy_characters = {high.name: 2, low.name: 2, core.name: 2}
    task.strategy_flexible_names = {high.name, low.name}
    task.on_field_character = [core, high, None, None]
    task.off_field_character = [None, None]
    task.in_hand_character = [low] + [None] * 8
    task.max_team_size = 2
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=2))
    monkeypatch.setattr(task, "swap_character_between_areas", _swapping_swap(task))
    try:
        assert task.place_flexible_field_character(0) is False
        assert task.on_field_character == [core, high, None, None]
        assert task.in_hand_character[0] is low
        assert low.is_placed is False
    finally:
        for c in (high, low, core):
            Characters.characters.pop(c.name, None)


def test_flexible_character_does_not_replace_dedicated_strategy(monkeypatch):
    """即使优先级更低，on_field / off_field 专用攻略角色也不能被通用角色替换。"""
    task = _bare_task()
    flex, dedicated = _temp_strategy_characters("测试通用高", "测试前台核心")
    flex.priority, dedicated.priority = 99, 50
    task.strategy_characters = {flex.name: 2, dedicated.name: 2}
    task.strategy_flexible_names = {flex.name}
    task.on_field_character = [dedicated, None, None, None]
    task.off_field_character = [None, None]
    task.in_hand_character = [flex] + [None] * 8
    task.max_team_size = 1
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=1))
    monkeypatch.setattr(task, "swap_character_between_areas", _swapping_swap(task))
    try:
        assert task.place_flexible_field_character(0) is False
        assert task.on_field_character[0] is dedicated
        assert task.in_hand_character[0] is flex
    finally:
        for c in (flex, dedicated):
            Characters.characters.pop(c.name, None)


def test_flexible_character_prefers_non_strategy_over_lower_flexible(monkeypatch):
    """同时存在非攻略角色和更低优先级通用角色时，优先换掉非攻略角色。"""
    task = _bare_task()
    high, low, core = _temp_strategy_characters("测试通用高", "测试通用低", "测试前台核心")
    high.priority, low.priority, core.priority = 91, 88, 99
    outsider = Character("测试非攻略", 3, Positioning.OnField)
    outsider.priority = 3
    task.strategy_characters = {high.name: 2, low.name: 2, core.name: 2}
    task.strategy_flexible_names = {high.name, low.name}
    task.on_field_character = [core, low, outsider, None]
    task.off_field_character = [None, None]
    task.in_hand_character = [high] + [None] * 8
    task.max_team_size = 3
    monkeypatch.setattr(CurrencyWars, "current_team_size", PropertyMock(return_value=3))
    monkeypatch.setattr(task, "swap_character_between_areas", _swapping_swap(task))
    try:
        assert task.place_flexible_field_character(0) is True
        assert task.on_field_character == [core, low, high, None]
        assert task.in_hand_character[0] is outsider
    finally:
        for c in (high, low, core):
            Characters.characters.pop(c.name, None)


def test_place_character_flexible_pass_runs_high_priority_first(monkeypatch):
    """通用角色按优先级从高到低处理，高优先级先选目标，避免先占位再被换一遍。"""
    task = _bare_task()
    high, low = _temp_strategy_characters("测试通用高", "测试通用低")
    high.priority, low.priority = 91, 88
    task.strategy_characters = {high.name: 2, low.name: 2}
    task.strategy_flexible_names = {high.name, low.name}
    task.on_field_character = [None, None, None, None]
    task.off_field_character = [None] * 6
    task.in_hand_character = [low, high] + [None] * 7
    calls = []
    task.operator = type("_Op", (), {
        "sleep": staticmethod(lambda *_: None),
    })()
    monkeypatch.setattr(task, "handle_special_event", lambda: None)
    monkeypatch.setattr(task, "place_flexible_field_character",
                        lambda index: calls.append(index) or True)
    monkeypatch.setattr(task, "ensure_on_field_not_empty", lambda: True)
    try:
        assert task.place_character() is True
        assert calls == [1, 0]
    finally:
        for c in (high, low):
            Characters.characters.pop(c.name, None)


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
    task.on_field_character = [None, None, None, None]
    task.off_field_character = [None] * 6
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


def test_every_strategy_has_twelve_unique_characters():
    """18 份攻略的候选池统一为 12 名角色，且都能在角色表里找到。"""
    files = sorted(STRATEGIES.glob("*.json"))
    assert len(files) == 18
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        names = []
        for group in ("on_field", "off_field", "on_off_field"):
            names += list((data.get(group) or {}).keys())
        assert len(names) == 12, (path.name, len(names))
        assert len(set(names)) == 12, path.name
        for name in names:
            assert Characters.get_character(name) is not None, (path.name, name)
