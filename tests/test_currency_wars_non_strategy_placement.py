"""货币战争：非攻略角色不自动上场的回归测试。

场景（20261216 日志）：

- 20:19:56 场上 6/7、前台已满，非攻略角色长夜月（默认「前后台」）在第二轮
  「放置后台角色」时先补进后台空位，随后 20:20:06 攻略通用角色火花又把它换下；
- 19:35:32 场上 5/5 满员，非攻略角色罗刹替换了前台的非攻略角色桂乃芬。

约定：

- 前三轮只处理攻略角色（前台 → 后台 → 前后台通用）；
- 非攻略角色只作为未满员时的过渡人口，最后才补空位，且只补空位、不替换；
- 场上已满员时非攻略角色不再自动上场。
"""

from __future__ import annotations

from types import SimpleNamespace

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Character, Positioning


def _character(name: str, *, cost: int = 1, positioning: Positioning = Positioning.OnOffField,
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
    """把对换留在内存里，并同步 is_placed，避免测试触碰真实操作器。"""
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


def test_full_team_does_not_auto_place_non_strategy(monkeypatch):
    """场上已满员时，备战席里的非攻略角色不会被自动放上场。"""
    task = _task()
    task.strategy_characters = {"攻略甲": 2, "攻略乙": 2}
    task.max_team_size = 4
    task.on_field_character = [
        _character("攻略甲", priority=99),
        _character("攻略乙", priority=98),
        _character("攻略丙", priority=97),
        _character("场上一号"),
    ]
    non_strategy = _character("长夜月", positioning=Positioning.OffField)
    task.in_hand_character[0] = non_strategy
    _setup(monkeypatch, task)

    assert task.place_character() is True

    assert task.in_hand_character[0] is non_strategy
    assert non_strategy.is_placed is False
    assert task.off_field_character == [None] * 6
    assert [c.name for c in task.on_field_character] == ["攻略甲", "攻略乙", "攻略丙", "场上一号"]


def test_full_team_non_strategy_does_not_replace_non_strategy(monkeypatch):
    """满员时非攻略角色不会替换场上的非攻略角色（罗刹换桂乃芬的场景）。"""
    task = _task()
    task.strategy_characters = {"攻略甲": 2}
    task.on_field_character = [
        _character("桂乃芬", cost=1),
        _character("忘归人", cost=2),
        _character("长夜月", cost=1),
        None,
    ]
    incoming = _character("罗刹", cost=3, positioning=Positioning.OnField)
    task.in_hand_character[0] = incoming
    _setup(monkeypatch, task)

    assert task.place_character() is True

    assert task.in_hand_character[0] is incoming
    assert incoming.is_placed is False
    assert [c.name if c else None for c in task.on_field_character] == ["桂乃芬", "忘归人", "长夜月", None]


def test_underfilled_team_still_fills_empty_slot_with_non_strategy(monkeypatch):
    """未满员时非攻略角色仍可补空位（开局过渡人口不能被砍掉）。"""
    task = _task()
    task.strategy_characters = {"攻略甲": 2}
    task.max_team_size = 3
    front_filler = _character("桂乃芬")
    back_filler = _character("黑天鹅", positioning=Positioning.OffField)
    task.in_hand_character[0] = front_filler
    task.in_hand_character[1] = back_filler
    _setup(monkeypatch, task)

    assert task.place_character() is True

    assert task.on_field_character[0] is front_filler
    assert front_filler.is_placed is True
    assert task.off_field_character[0] is back_filler
    assert back_filler.is_placed is True
    assert task.in_hand_character_count == 0


def test_non_strategy_does_not_take_slot_before_strategy_flexible(monkeypatch):
    """未满员时先让攻略通用角色补位，非攻略角色不再抢先占位再被换下。"""
    task = _task()
    task.max_team_size = 7
    task.strategy_characters = {
        "银狼LV.999": 3, "星神★阿哈": 2, "花火": 2, "星期日": 2,
        "真珠": 2, "爻光": 2, "火花": 2, "椒丘": 2, "飞霄": 2, "绯英": 2,
    }
    task.strategy_flexible_names = {"星期日", "火花", "绯英"}
    task.on_field_character = [
        _character("银狼LV.999", priority=99),
        _character("星神★阿哈", priority=98),
        _character("花火", priority=97),
        _character("星期日", priority=94, is_placed=True),
    ]
    task.off_field_character = [
        _character("真珠", priority=93),
        _character("爻光", priority=92),
        None, None, None, None,
    ]
    long_night = _character("长夜月")  # 非攻略角色，排在备战席前面
    spark = _character("火花", cost=2, priority=90)  # 攻略通用角色
    task.in_hand_character[0] = long_night
    task.in_hand_character[1] = spark
    _setup(monkeypatch, task)

    assert task.place_character() is True

    assert task.off_field_character[2] is spark
    assert spark.is_placed is True
    assert task.in_hand_character[0] is long_night
    assert long_night.is_placed is False
    assert task.current_team_size == 7


def test_strategy_character_still_replaces_non_strategy_when_full(monkeypatch):
    """过滤只针对非攻略角色：满员时攻略角色仍能替换场上的非攻略角色。"""
    task = _task()
    task.strategy_characters = {"攻略甲": 2, "攻略乙": 2, "攻略丙": 2}
    task.on_field_character = [
        _character("攻略甲", priority=99),
        _character("桂乃芬", cost=1),
        _character("攻略乙", priority=98),
        None,
    ]
    incoming = _character("攻略丙", priority=97, positioning=Positioning.OnField)
    task.in_hand_character[0] = incoming
    _setup(monkeypatch, task)

    assert task.place_character() is True

    assert task.on_field_character[1] is incoming
    assert incoming.is_placed is True
    assert task.in_hand_character[0] is not None
    assert task.in_hand_character[0].name == "桂乃芬"
