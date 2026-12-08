"""货币战争：角色跨局状态重置的回归测试。

``Characters.characters`` 是模块级单例表，跨局不重建，而 ``reset_character()`` 只在
``game_loop()`` 正常收尾时执行。异常中断（战败重开、任务停止）后残留的 ``stars`` /
``is_placed`` 会污染下一局：

- ``stars`` 残留 >= 攻略目标星级 → 商店把攻略角色全部判为「已达标」而跳过；
- ``is_placed`` 残留 → 攻略角色被当成已上场，不再被放上场。

因此每局开始前统一清零（``reset_all_character_states``），且 ``reset_character()``
的星级归零值必须是 0（表示本局尚未识别）而不是 1（恰好等于常见目标星级）。
"""

import pytest

from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.characters import Character, Characters, Positioning


@pytest.fixture
def stray_character():
    """注册一个临时角色，用完从全局表移除，避免污染其他测试。"""
    char = Characters.new_character("测试残留角色")
    try:
        yield char
    finally:
        Characters.characters.pop(char.name, None)


def _bare_task() -> CurrencyWars:
    return CurrencyWars.__new__(CurrencyWars)


def test_reset_all_character_states_clears_residue(stray_character):
    """每局开始的兜底清零要抹掉上一局残留的星级、放置标记与装备计数。"""
    stray_character.stars = 3
    stray_character.is_placed = True
    stray_character.equip_count = 2

    CurrencyWars.reset_all_character_states(_bare_task())

    assert stray_character.stars == 0
    assert stray_character.is_placed is False
    assert stray_character.equip_count == 0


def test_reset_all_character_states_keeps_strategy_priority(stray_character):
    """priority / position 由攻略设置，跨局必须保留，不能被清零误伤。"""
    stray_character.priority = 99
    stray_character.position = Positioning.OnField

    CurrencyWars.reset_all_character_states(_bare_task())

    assert stray_character.priority == 99
    assert stray_character.position == Positioning.OnField


def test_reset_allows_shop_to_buy_strategy_character_again(stray_character):
    """回归：残留 stars=1 时，1 星目标的攻略角色会被商店永久跳过。"""
    task = _bare_task()
    task.strategy_characters = {stray_character.name: 1}
    stray_character.stars = 1
    # 残留值恰好等于目标星级，商店的 `stars >= 目标` 判定会直接跳过
    assert stray_character.stars >= task.strategy_characters[stray_character.name]

    CurrencyWars.reset_all_character_states(task)

    assert stray_character.stars < task.strategy_characters[stray_character.name]


def test_reset_character_clears_stars_to_zero():
    """reset_character 的星级归零值必须是 0，不能是 1（否则等于已达标）。"""
    task = _bare_task()
    char = Character("测试角色", 1, Positioning.OnField, stars=2, is_placed=True, equip_count=1)
    task.on_field_character = [char]
    task.off_field_character = [None]
    task.in_hand_character = [None]

    task.reset_character()

    assert char.stars == 0
    assert char.is_placed is False
    assert char.equip_count == 0
    assert task.on_field_character == [None]


def test_run_resets_character_state_before_each_round():
    """主循环每局都要先清零角色状态，再走 on_round_start（首局同样要清）。"""
    task = _bare_task()
    task.runtimes = 2
    task.is_running = True
    task.isPointRewardsEnabled = False
    task.stopped_before_final_stage = False
    task._long_game_alerted = False
    task._mark_progress = lambda _message: None
    task.handle_ending = lambda: None
    task.start_game = lambda: True
    task.game_loop = lambda: None

    order: list[str] = []
    task.reset_all_character_states = lambda: order.append("reset")
    task.on_round_start = lambda index: order.append(f"round{index}")

    CurrencyWars._run(task)

    assert order == ["reset", "round0", "reset", "round1"]
