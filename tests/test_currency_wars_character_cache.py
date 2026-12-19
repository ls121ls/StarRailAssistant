"""货币战争：出场角色缓存语义的回归测试。

背景（20261214 日志复盘）：主循环每 2 轮用 ``refresh_character(force=True)`` 全量重扫，
本意是刷新星级/装备，但 ``_get_character_in_area`` 把「读不到」直接写成 ``None``。
19:41 特殊事件弹窗遮挡界面，连续 15 次 OCR 返回空，前台/后台被连续覆盖成空阵容，
``place_character()`` 于是把备战席角色拖向「空位」，实际把站在前台的银狼对换下了场。

约定：

- 出场角色（前台/后台）的成员集合只由 ``swap_character_between_areas()`` 改变，
  缓存是权威的；扫描只负责刷新属性，读不到时保留旧值；
- 只有在界面确定干净的时机（进局首次、每个位面第一关）才 ``rebuild=True`` 重建成员；
- 通用角色（攻略 ``on_off_field``）被换下后优先后台空位，其次与后台非攻略角色对换。
"""

from __future__ import annotations

import importlib
import sys
import types
from types import SimpleNamespace

if "rapidocr" not in sys.modules:
    try:
        import rapidocr  # noqa: F401
    except ImportError:
        def _stub(name: str, **attrs) -> None:
            module = types.ModuleType(name)
            module.__path__ = []
            for key, value in attrs.items():
                setattr(module, key, value)
            sys.modules[name] = module

        _stub("rapidocr", RapidOCR=object)
        _stub("rapidocr.utils")
        _stub("rapidocr.utils.output", RapidOCROutput=object)

import pytest  # noqa: E402

from tasks.currency_wars.CurrencyWars import CurrencyWars  # noqa: E402
from tasks.currency_wars.characters import Character, Characters, Positioning  # noqa: E402


class _FakeOperator:
    """只实现扫描/拖拽用到的最小接口，不启动游戏、不读界面。"""

    type = "Local"
    window_context = SimpleNamespace(width=1920, height=1080)

    def __init__(self, ocr_rows=None):
        self.ocr_rows = ocr_rows or []
        self.drags: list[tuple] = []

    def mouse_down(self, *args, **kwargs):
        pass

    def mouse_up(self, *args, **kwargs):
        pass

    def sleep(self, *args, **kwargs):
        pass

    def click_point(self, *args, **kwargs):
        pass

    def click_box(self, *args, **kwargs):
        pass

    def locate(self, *args, **kwargs):
        return None

    def locate_all(self, *args, **kwargs):
        return []

    def ocr(self, **kwargs):
        return self.ocr_rows

    def drag_to(self, *args, **kwargs):
        self.drags.append(args)


@pytest.fixture
def cache_character():
    """注册一个临时角色，用完从全局表移除，避免污染其他测试。"""
    char = Characters.new_character("测试缓存角色")
    try:
        yield char
    finally:
        Characters.characters.pop(char.name, None)


def _bare_task(operator=None) -> CurrencyWars:
    task = CurrencyWars.__new__(CurrencyWars)
    task.operator = operator or _FakeOperator()
    task.strategy_characters = {}
    task.strategy_flexible_names = set()
    task.on_field_character = [None, None, None, None]
    task.off_field_character = [None, None]
    task.in_hand_character = [None] * 9
    task.on_field_area = [(0.3, 0.3)] * 4
    task.off_field_area = [(0.4, 0.4)] * 2
    task.in_hand_area = [(0.5, 0.5)] * 9
    task.max_team_size = 4
    task.skip_equip = True
    task._last_rebuild_plane = None
    return task


# --------------------------------------------------------------------------
# 扫描：读不到不能当成空位
# --------------------------------------------------------------------------

def test_unreadable_slot_keeps_cached_character(cache_character):
    """遮挡导致 OCR 返回空时，出场角色缓存必须保留（属性刷新不得清空成员）。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))
    task.on_field_character[0] = cache_character
    cache_character.is_placed = True

    task._get_character_in_area(
        areas=task.on_field_area[:1],
        target_character_list=task.on_field_character,
        force=True, equip=False, count_stars=False,
    )

    assert task.on_field_character[0] is cache_character
    assert cache_character.is_placed is True


def test_rebuild_writes_empty_slot(cache_character):
    """界面确定干净时（rebuild=True）才允许把未识别到的槽位写成空位。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))
    task.on_field_character[0] = cache_character

    task._get_character_in_area(
        areas=task.on_field_area[:1],
        target_character_list=task.on_field_character,
        force=True, equip=False, count_stars=False, rebuild=True,
    )

    assert task.on_field_character[0] is None


def test_whole_area_unreadable_restores_snapshot(cache_character):
    """整区一个都没读到时按扫描失败处理，恢复上一次结果而不是清空。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))
    task.on_field_character[0] = cache_character

    task.get_on_field_area(force=True, equip=False, rebuild=True)

    assert task.on_field_character[0] is cache_character


def test_rebuild_keeps_genuinely_empty_area_without_snapshot():
    """新局缓存本来就是空的，重建时不会误把空列表当成扫描失败。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))

    task.get_on_field_area(force=True, equip=False, rebuild=True)

    assert task.on_field_character == [None, None, None, None]


# --------------------------------------------------------------------------
# 备战席：合成升星后清掉幽灵槽位
# --------------------------------------------------------------------------

def _name_rows(name: str):
    """构造一条可被 OCR 角色名解析识别的结果（坐标用于拼行）。"""
    return [([[0, 0], [10, 0], [10, 10], [0, 10]], name, 0.99)]


class _ScriptedOperator(_FakeOperator):
    """按调用顺序返回不同的 OCR 结果，模拟「部分槽位有角色、其余为空」。"""

    def __init__(self, results):
        super().__init__()
        self._results = list(results)

    def ocr(self, **kwargs):
        return self._results.pop(0) if self._results else []


def test_bench_rebuild_clears_ghost_slots_after_synthesis(cache_character):
    """合成升星/出售腾空的槽位在 rebuild=True 时必须清空，不能留下幽灵缓存。

    20261219 日志：3 张火花、星期日、银狼合成 2 星后，空槽仍保留旧角色，
    备战席人数虚高、每轮重复尝试放置。
    """
    ghost_sunday = Characters.new_character("测试幽灵星期日")
    ghost_silver = Characters.new_character("测试幽灵银狼")
    real = Characters.new_character("测试备战席角色")
    try:
        task = _bare_task(_ScriptedOperator([
            _name_rows(real.name),  # slot0 真实角色
            [], [], [], [],         # slot1~4 空（其中 slot1/2 是幽灵）
            _name_rows(cache_character.name),  # slot5 真实角色
            [], [], [],
        ]))
        task.in_hand_character = [real, ghost_sunday, ghost_silver, None, None,
                                  cache_character, None, None, None]

        task.get_in_hand_area(force=True, rebuild=True)

        assert task.in_hand_character == [real, None, None, None, None,
                                          cache_character, None, None, None]
    finally:
        for c in (ghost_sunday, ghost_silver, real):
            Characters.characters.pop(c.name, None)


def test_bench_rebuild_keeps_snapshot_when_whole_area_unreadable(cache_character):
    """整片备战席都读不到（弹窗遮挡）时保留快照，不能把备战席清空。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))
    task.in_hand_character[0] = cache_character

    task.get_in_hand_area(force=True, rebuild=True)

    assert task.in_hand_character[0] is cache_character


def test_bench_rebuild_clears_when_last_bench_copy_synthesized_into_field(cache_character):
    """备战席最后一张同名副本合成进场上（is_placed=True）后腾空，不能被当成遮挡恢复。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))
    cache_character.is_placed = True
    task.in_hand_character[0] = cache_character
    try:
        task.get_in_hand_area(force=True, rebuild=True)

        assert task.in_hand_character == [None] * 9
    finally:
        cache_character.is_placed = False


def test_bench_scan_without_rebuild_still_keeps_cache(cache_character):
    """默认 rebuild=False 仍保留旧缓存（出售后强制扫描只用来补空槽，不清已有槽位）。"""
    task = _bare_task(_FakeOperator(ocr_rows=[]))
    task.in_hand_character[0] = cache_character

    task.get_in_hand_area(force=True)

    assert task.in_hand_character[0] is cache_character


# --------------------------------------------------------------------------
# 重建时机
# --------------------------------------------------------------------------

def test_rebuild_triggers_on_enter_and_each_plane_first_node():
    task = _bare_task()

    assert task._should_rebuild_character_cache(None) is False
    # 进局首次（无论落在哪个关卡）都要重建
    assert task._should_rebuild_character_cache((2, 3)) is True
    task._last_rebuild_plane = 2
    # 同一轮之后的普通节点不重建
    assert task._should_rebuild_character_cache((2, 3)) is False
    assert task._should_rebuild_character_cache((2, 7)) is False
    # 打完 boss 后的新位面第一关
    assert task._should_rebuild_character_cache((3, 1)) is True
    task._last_rebuild_plane = 3
    assert task._should_rebuild_character_cache((3, 1)) is False


# --------------------------------------------------------------------------
# 通用角色：被换下后继续留在场上
# --------------------------------------------------------------------------

def _flexible(name: str) -> Character:
    char = Characters.new_character(name)
    char.is_placed = False
    char.priority = 95
    return char


def test_flexible_character_falls_back_to_free_off_field_slot():
    """通用角色被换到备战席后，优先安置到后台空位继续上场。"""
    task = _bare_task()
    flexible = _flexible("测试通用甲")
    task.strategy_flexible_names = {flexible.name}
    task.in_hand_character[0] = flexible

    # 前台 1 人、后台 1 人，上限 4，后台还有一个空位
    task.on_field_character[0] = Character("测试前台", 1, Positioning.OnField)
    task.off_field_character[0] = Character("测试后台", 2, Positioning.OffField)

    try:
        assert task._park_flexible_character(flexible, 0) is True
        assert task.off_field_character[1] is flexible
        assert task.in_hand_character[0] is None
    finally:
        Characters.characters.pop(flexible.name, None)


def test_flexible_character_swaps_with_non_strategy_when_team_full():
    """队伍已满且后台没有空位时，与后台优先级最低的非攻略角色对换，人数不变。"""
    task = _bare_task()
    flexible = _flexible("测试通用乙")
    task.strategy_flexible_names = {flexible.name}
    task.in_hand_character[0] = flexible

    low = Character("测试低优先", 1, Positioning.OffField)
    low.priority = 1
    task.on_field_character = [Character(f"测试前台{i}", 1, Positioning.OnField) for i in range(3)] + [None]
    task.off_field_character = [low]

    try:
        before = task.current_team_size
        assert task._park_flexible_character(flexible, 0) is True
        assert task.off_field_character[0] is flexible
        assert task.in_hand_character[0] is low
        assert task.current_team_size == before
    finally:
        Characters.characters.pop(flexible.name, None)


def test_non_flexible_character_is_not_parked():
    """非通用角色仍按原逻辑回备战席，不触发后台安置。"""
    task = _bare_task()
    plain = Character("测试普通角色", 1, Positioning.OnField)
    task.in_hand_character[0] = plain
    task.on_field_character[0] = Character("测试前台", 1, Positioning.OnField)

    assert task._park_flexible_character(plain, 0) is False
    assert task.in_hand_character[0] is plain
