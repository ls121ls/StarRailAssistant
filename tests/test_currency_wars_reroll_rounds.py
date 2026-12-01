"""货币战争刷开局：每局重新刷开局、按配置次数打满的回归测试。

本地行为（与上游不同）：上游刷到理想开局并打完后会停止重开；
本仓库要求刷开局模式同样按 runtimes 打满，且每一局都重新判定开局条件。
"""

from types import SimpleNamespace

from SRACore.util import strutil
from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.RerollStart import RerollStart


def _bare_reroll() -> RerollStart:
    """构造一个只带状态字段的刷开局对象，避免初始化操作器与攻略。"""
    task = RerollStart(operator=SimpleNamespace(settings=SimpleNamespace()), runtimes=3)
    return task


def test_reroll_keeps_playing_after_opening_satisfied():
    """刷到理想开局并打完后必须继续下一局，否则只跑一局就结束。"""
    task = _bare_reroll()
    task.opening_satisfied = True

    assert RerollStart.should_continue_next_round(task) is True


def test_round_start_resets_opening_state():
    """第二局开始前要清掉上一局的开局判定，让本局重新刷。"""
    task = _bare_reroll()
    matcher = strutil.RegexMatcher("策略A")
    task._opening_strategy_snapshot = [matcher]
    # 模拟上一局已达标：_mark_opening_satisfied 会清空策略要求
    task.opening_satisfied = True
    task.invest_strategy_stage = 2
    task.wanted_invest_strategies = None
    task.invest_env_satisfied = True
    task.encounter_partner_satisfied = True

    RerollStart.on_round_start(task, 1)

    assert task.opening_satisfied is False
    assert task.invest_strategy_stage == 0
    assert task.wanted_invest_strategies == [matcher]
    assert task.invest_env_satisfied is False
    assert task.encounter_partner_satisfied is False


def test_first_round_does_not_reset():
    """首局状态本来就干净，index 0 不做多余重置。"""
    task = _bare_reroll()
    task.opening_satisfied = True
    RerollStart.on_round_start(task, 0)
    assert task.opening_satisfied is True


def test_run_snapshots_initial_strategy_requirements(monkeypatch):
    """run() 要在开跑前保存策略要求，供后续每局重置时还原。"""
    task = _bare_reroll()
    matcher = strutil.RegexMatcher("策略A")
    task.wanted_invest_strategies = [matcher]
    monkeypatch.setattr(CurrencyWars, "run", lambda self: True)

    assert RerollStart.run(task) is True
    assert task._opening_strategy_snapshot == [matcher]


def test_run_calls_on_round_start_for_each_round():
    """主循环必须每局都触发 on_round_start，刷开局才能每局重新刷。"""
    task = CurrencyWars.__new__(CurrencyWars)
    task.runtimes = 3
    task.is_running = True
    task.isPointRewardsEnabled = False
    task.stopped_before_final_stage = False
    task._long_game_alerted = False
    task._mark_progress = lambda _message: None
    task.handle_ending = lambda: None
    task.start_game = lambda: True
    task.game_loop = lambda: None

    rounds: list[int] = []
    task.on_round_start = lambda index: rounds.append(index)

    CurrencyWars._run(task)

    assert rounds == [0, 1, 2]


def test_reroll_plays_all_configured_rounds():
    """刷开局要真的跑满 runtimes：每局都从「未达标」重新开始判定。"""
    task = RerollStart.__new__(RerollStart)
    task.runtimes = 3
    task.is_running = True
    task.isPointRewardsEnabled = False
    task.stopped_before_final_stage = False
    task._long_game_alerted = False
    task._mark_progress = lambda _message: None
    task.handle_ending = lambda: None
    task._opening_strategy_snapshot = None
    task.opening_satisfied = False
    task.reroll = False
    task.invest_strategy_stage = 0
    task.invest_strategy_satisfied = False
    task.invest_env_satisfied = False
    task.encounter_partner_satisfied = False
    task._last_strategy_cards = []
    task.wanted_invest_strategies = None

    entering_flags: list[bool] = []

    def fake_start_game() -> bool:
        # 记录进入本局时是否已处于「开局已达标」状态：正常应始终为 False
        entering_flags.append(task.opening_satisfied)
        return True

    def fake_game_loop() -> None:
        # 模拟本局打通并达成理想开局
        task.opening_satisfied = True

    task.start_game = fake_start_game
    task.game_loop = fake_game_loop

    CurrencyWars._run(task)

    assert entering_flags == [False, False, False]

