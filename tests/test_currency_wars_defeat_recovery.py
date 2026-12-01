"""货币战争：小队生命值归零（挑战失败）后的收尾回归测试。

20261125 复盘：3-1 打输后游戏进入「挑战失败」结算，按钮出现得比普通结算晚，
15 秒状态检测直接超时，整个刷开局任务被判失败。这里锁死两条行为：
1. 状态检测超时后先用 OCR 兜底识别「挑战失败」，不再直接抛异常；
2. 识别到后走 handle_game_over（点「下一步」回主界面），本局正常收尾。
"""
from __future__ import annotations

from tasks.currency_wars.CurrencyWars import CurrencyWars


class _OcrOperator:
    window_context = None

    def __init__(self, text: str | None):
        self.text = text
        self.clicked: list[tuple] = []

    def ocr(self, **kwargs):
        if not self.text:
            return None
        return [([[0, 0], [10, 0], [10, 10], [0, 10]], self.text, 1.0)]

    def click_point(self, *args, **kwargs):
        self.clicked.append(args)
        return True

    def sleep(self, *args, **kwargs):
        return None


class _DefeatStub:
    _handle_defeat_screen = CurrencyWars._handle_defeat_screen
    DEFEAT_OCR_FROM_X = CurrencyWars.DEFEAT_OCR_FROM_X
    DEFEAT_OCR_FROM_Y = CurrencyWars.DEFEAT_OCR_FROM_Y
    DEFEAT_OCR_TO_X = CurrencyWars.DEFEAT_OCR_TO_X
    DEFEAT_OCR_TO_Y = CurrencyWars.DEFEAT_OCR_TO_Y

    def __init__(self, text: str | None):
        self.operator = _OcrOperator(text)
        self.game_over_calls = 0
        self.is_game_over = False

    def handle_game_over(self, _=None):
        self.game_over_calls += 1
        self.is_game_over = True
        return True


def test_defeat_ocr_ignores_normal_screens():
    stub = _DefeatStub("备战阶段")
    assert stub._handle_defeat_screen() is False
    assert stub.game_over_calls == 0
    assert stub.operator.clicked == []


def test_defeat_ocr_ignores_empty_result():
    stub = _DefeatStub(None)
    assert stub._handle_defeat_screen() is False
    assert stub.game_over_calls == 0


def test_defeat_screen_is_handled_through_game_over():
    stub = _DefeatStub("挑战失败 小队生命值0 对局评价")
    assert stub._handle_defeat_screen() is True
    assert stub.game_over_calls == 1
    assert stub.is_game_over is True


def test_defeat_screen_detected_by_evaluation_text():
    """「挑战失败」标题未识别到时，用「对局评价 + 小队生命值」兜底。"""
    stub = _DefeatStub("对局评价 C 小队生命值 0")
    assert stub._handle_defeat_screen() is True
    assert stub.game_over_calls == 1


def test_normal_evaluation_is_not_treated_as_defeat():
    """正常通关也会有「对局评价」，不能误判成挑战失败。"""
    stub = _DefeatStub("对局评价 S")
    assert stub._handle_defeat_screen() is False
    assert stub.game_over_calls == 0


def test_full_health_evaluation_is_not_treated_as_defeat():
    """通关结算同样显示「小队生命值」，只有生命值为 0 才算挑战失败。"""
    stub = _DefeatStub("对局评价 S 小队生命值 100")
    assert stub._handle_defeat_screen() is False
    assert stub.game_over_calls == 0


# --------------------------------------------------------------------------
# 状态机：超时后先尝试「挑战失败」，处理过就继续循环而不是抛异常
# --------------------------------------------------------------------------

class _StageOperator:
    def __init__(self, timeout_result, followup_index):
        self.timeout_result = timeout_result
        self.followup_index = followup_index
        self.calls = 0
        self.click_img_calls: list[str] = []

    def wait_any_img(self, templates, timeout=None, interval=None, trace=True):
        self.calls += 1
        if self.calls == 1:
            return self.timeout_result, None
        return self.followup_index, object()

    def sleep(self, *args, **kwargs):
        return None

    def click_img(self, *args, **kwargs):
        self.click_img_calls.append(str(args[0]) if args else "")
        return False


class _StageStub:
    stage_transition = CurrencyWars.stage_transition
    STAGE_STATE_TIMEOUT = CurrencyWars.STAGE_STATE_TIMEOUT
    FOLD_CONFIRM_TIMES = CurrencyWars.FOLD_CONFIRM_TIMES
    STAGE_DETECT_MAX_RETRIES = CurrencyWars.STAGE_DETECT_MAX_RETRIES

    def __init__(self, defeat: bool, followup_index: int = 5):
        self.operator = _StageOperator(-1, followup_index)
        self.defeat = defeat
        self.defeat_calls = 0
        self.game_over_calls = 0
        self.is_game_over = False

    def _handle_defeat_screen(self):
        self.defeat_calls += 1
        if self.defeat:
            # 真实实现会在识别到失败界面后直接走完结算
            self.handle_game_over()
        return self.defeat

    def handle_game_over(self, _=None):
        self.game_over_calls += 1
        self.is_game_over = True
        return True

    def handle_stage_transitioned(self):
        return True

    # stage_config 里其余状态的处理函数：本用例不需要它们做任何事
    def handle_replenish_stage(self, _=None):
        return False

    def handle_encounter_node(self, _=None):
        return False

    def handle_invest_strategy(self, _=None):
        return False

    def handle_click_blank(self, _=None):
        return False

    def handle_main_menu(self, _=None):
        self.is_game_over = True
        return True

    def handle_special_event(self):
        return False


def test_stage_timeout_tries_defeat_before_raising():
    """超时后识别到挑战失败：走完结算立即结束本局，不再空等第二轮状态检测。"""
    stub = _StageStub(defeat=True)
    assert stub.stage_transition() is True
    assert stub.defeat_calls == 1
    assert stub.game_over_calls == 1
    assert stub.operator.calls == 1  # 只做了一轮状态检测，没有第二次空等
    assert stub.operator.click_img_calls == []  # 也没有去点商店兜底


def test_stage_timeout_still_raises_when_not_defeat():
    stub = _StageStub(defeat=False)
    try:
        stub.stage_transition()
    except RuntimeError as error:
        assert "关卡状态检测超时" in str(error)
    else:  # pragma: no cover - 未抛异常时直接判失败
        raise AssertionError("非挑战失败界面仍应在超时后抛错")
    assert stub.defeat_calls == 1


def test_stage_timeout_is_long_enough_for_defeat_animation():
    """失败结算是慢动画，15 秒会在按钮出现前就误判超时。"""
    assert CurrencyWars.STAGE_STATE_TIMEOUT >= 30


class _AlwaysTimeoutOperator(_StageOperator):
    """每一轮状态检测都超时，且点商店始终成功（模拟停在未知界面反复点商店）。"""

    def __init__(self):
        super().__init__(-1, -1)

    def wait_any_img(self, templates, timeout=None, interval=None, trace=True):
        self.calls += 1
        return -1, None

    def click_img(self, *args, **kwargs):
        self.click_img_calls.append(str(args[0]) if args else "")
        return True


def test_stage_timeout_stops_after_max_retries():
    """未知界面下反复点商店也要有上限，不能无限空转。"""
    stub = _StageStub(defeat=False)
    stub.operator = _AlwaysTimeoutOperator()
    try:
        stub.stage_transition()
    except RuntimeError as error:
        assert "未识别到任何关卡状态" in str(error)
    else:  # pragma: no cover - 未抛异常时直接判失败
        raise AssertionError("连续识别不到关卡时应当抛错终止")
    # 上限为 10 次，超过后才抛错：共 11 轮，每轮都点了商店
    assert stub.operator.calls == CurrencyWars.STAGE_DETECT_MAX_RETRIES + 1
    assert len(stub.operator.click_img_calls) == CurrencyWars.STAGE_DETECT_MAX_RETRIES
