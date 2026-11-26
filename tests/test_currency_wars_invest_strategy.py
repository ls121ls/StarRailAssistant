"""货币战争刷开局：投资策略候选表与「攻略推荐带入」的单元测试。"""

from types import SimpleNamespace

from SRACore.util import strutil
from tasks.currency_wars.CurrencyWars import CurrencyWars
from tasks.currency_wars.RerollStart import PriorityMatcher, RerollStart
from tasks.currency_wars import invest_cards
from tasks.img import CWIMG


def test_reroll_start_accepts_point_rewards_flag():
    """刷开局构造函数必须接受积分奖励开关：CosmicStrifeTask 会传该参数。

    历史 bug：基类加了 isPointRewardsEnabled，子类没同步，刷开局一启动就 TypeError。
    """
    operator = SimpleNamespace(settings=SimpleNamespace())
    task = RerollStart(operator=operator, runtimes=1, isPointRewardsEnabled=True)

    assert task.isPointRewardsEnabled is True
    assert task.runtimes == 1


class _RerollStub:
    """只保留解析逻辑所需属性的最小对象，避免构造完整任务与操作器。"""

    _build_strategy_matcher = staticmethod(RerollStart._build_strategy_matcher)
    _configured_strategy_names = staticmethod(RerollStart._configured_strategy_names)
    _configured_env_names = staticmethod(RerollStart._configured_env_names)
    recommend_invest_strategies = ()
    wanted_invest_strategies = None
    recommended_strategy_matcher = None


def _stub(**attributes) -> _RerollStub:
    stub = _RerollStub()
    for key, value in attributes.items():
        setattr(stub, key, value)
    return stub


def test_priority_matcher_returns_leftmost_candidate():
    """`|` 分隔的候选表按书写顺序排优先级，与 OCR 顺序无关。"""
    matcher = PriorityMatcher("佩佩驾到｜这么大的钻石")

    assert matcher.match("佩佩驾到") is True
    assert matcher.priority("这么大的钻石") == 1
    assert matcher.priority("招财狗") is None


def test_priority_matcher_tolerates_missing_exclamation():
    """卡名末尾的叹号被 OCR 漏掉时仍应命中。"""
    matcher = PriorityMatcher("艾丝妲的猛犬！")

    assert matcher.match("艾丝妲的猛犬") is True
    assert matcher.match("艾丝妲的猛犬!") is True


def test_set_invest_strategy_keeps_stage_mode_and_adds_candidates():
    """分号仍是阶段分隔，单阶段内可用 `|` 表示任一命中。"""
    stub = _stub()

    RerollStart.set_invest_strategy(stub, "采购专员·彩;这么大的钻石|佩佩驾到")

    stages = stub.wanted_invest_strategies
    assert len(stages) == 2
    assert not isinstance(stages[0], PriorityMatcher)
    assert stages[0].match("采购专员彩")
    assert isinstance(stages[1], PriorityMatcher)
    # 显式配置的候选表同样用于开局达成后的三选一
    assert stub.recommended_strategy_matcher is stages[1]


def test_apply_strategy_recommendations_when_unconfigured():
    """未填写投资策略时，攻略推荐只作为优先候选，不设为开局必选（不强制重开）。"""
    stub = _stub(recommend_invest_strategies=("这么大的钻石", "佩佩驾到"))

    assert RerollStart.apply_strategy_recommendations(stub) is True
    assert stub.wanted_invest_strategies is None
    assert stub.recommended_strategy_matcher.match("佩佩驾到") is True
    assert stub.recommended_strategy_matcher.match("这么大的钻石") is True


def test_explicit_invest_strategy_wins_over_recommendations():
    """显式配置优先：不会再被攻略推荐覆盖。"""
    stub = _stub(recommend_invest_strategies=("这么大的钻石",))
    RerollStart.set_invest_strategy(stub, "阿哈大悦")

    assert RerollStart.apply_strategy_recommendations(stub) is False
    assert stub.wanted_invest_strategies[0].match("阿哈大悦")


def test_no_recommendations_keeps_previous_behaviour():
    """攻略没有推荐投资策略时保持原样：不做任何限制。"""
    stub = _stub()

    assert RerollStart.apply_strategy_recommendations(stub) is False
    assert stub.wanted_invest_strategies is None
    assert stub.recommended_strategy_matcher is None


class _OcrItem:
    """模拟 OCR 结果：只需要 source 字段。"""

    def __init__(self, source: str):
        self.source = source
        self.points = [(0, 0)]


class _FakeOperator:
    """记录调用行为的假操作器：没有刷新按钮，也没有收藏卡。"""

    def __init__(self, texts: list[str]):
        self.texts = texts
        self.images_clicked: list[str] = []
        self.points_clicked: list[tuple[float, float]] = []
        self.clicked_cards: list[str] = []
        self.refreshed = 0

    def ocr_boxes(self, **_kwargs):
        return [_OcrItem(text) for text in self.texts]

    def locate_all(self, image):
        # 这里模拟「已无刷新次数」：界面上找不到刷新按钮
        return []

    def locate(self, image):
        return None

    def click_img(self, image, **_kwargs):
        self.images_clicked.append(image)
        return False  # 没有收藏卡，基础逻辑会退化为点击中间位置

    def click_point(self, x, y, **_kwargs):
        self.points_clicked.append((x, y))
        return True

    def click_box(self, box, **_kwargs):
        source = getattr(box, "source", "")
        self.clicked_cards.append(source)
        if source == _ScriptedOperator.REFRESH_MARK:
            self.refreshed += 1
        return True


def _bare_task(operator, **attributes):
    """绕过 __init__ 装配一个只带本次逻辑所需属性的任务对象。"""
    task = RerollStart.__new__(RerollStart)
    task.operator = operator
    task.opening_satisfied = False
    task.wanted_invest_strategies = None
    task.invest_strategy_stage = 0
    task.recommended_strategy_matcher = None
    task.strategy_special_events = {}
    task.invest_strategy_misses = 0
    task.selected_invest_environments = []
    task.selected_invest_strategies = []
    task._last_strategy_cards = []
    task._detected_env_names = []
    for key, value in attributes.items():
        setattr(task, key, value)
    return task


def test_missing_strategy_continues_instead_of_rerolling():
    """刷新后仍没有指定投资策略时不再重开，改为随便选一张把对局打下去。"""
    operator = _FakeOperator(["招财狗", "环保大使叽米"])
    task = _bare_task(
        operator,
        wanted_invest_strategies=[PriorityMatcher("这么大的钻石")],
    )

    aborted: list[bool] = []
    original_abort = RerollStart.abort_and_return
    RerollStart.abort_and_return = lambda _self: aborted.append(True)
    try:
        assert RerollStart.handle_invest_strategy(task, None) is False
    finally:
        RerollStart.abort_and_return = original_abort

    # 没有重开，并且已标记理想开局达成，后续按攻略打完这一局
    assert aborted == []
    assert CWIMG.BACK_PREPARE_PAGE not in operator.images_clicked
    assert task.opening_satisfied is True
    # 兜底走了基础逻辑：点不到收藏卡就点中间那张
    assert operator.points_clicked == [(0.5, 0.3)]
    # 兜底选择也记进投资策略清单，方便暂停邮件里说明
    assert task.invest_strategy_misses == 1
    assert task.selected_invest_strategies == ["环保大使叽米"]


class _ScriptedOperator(_FakeOperator):
    """三张卡各带一个刷新按钮（用掉就消失），OCR 按脚本逐轮返回不同结果。"""

    REFRESH_MARK = "__refresh__"

    def __init__(self, script: list[list[str]]):
        super().__init__([])
        self.script = script
        self.ocr_calls = 0

    def ocr_boxes(self, **_kwargs):
        texts = self.script[min(self.ocr_calls, len(self.script) - 1)]
        self.ocr_calls += 1
        return [_OcrItem(text) for text in texts]

    def locate_all(self, image):
        remaining = 3 - self.refreshed
        return [_OcrItem(self.REFRESH_MARK) for _ in range(max(0, remaining))]


def test_last_card_refresh_result_is_checked_before_giving_up():
    """三张卡都刷完后必须再识别一次：右卡刷出来的候选也要能选中。"""
    operator = _ScriptedOperator([
        ["绕口令", "群攻星徽", "如有神助"],    # 初始
        ["借力打力", "群攻星徽", "如有神助"],  # 刷完左卡
        ["借力打力", "装备党", "如有神助"],    # 刷完中卡
        ["借力打力", "装备党", "溜佩佩"],      # 刷完右卡：修复前这轮永远不会发生
    ])
    task = _bare_task(operator, wanted_invest_strategies=[PriorityMatcher("溜佩佩")])

    assert RerollStart.handle_invest_strategy(task, None) is True

    # 3 次刷新 + 4 次识别，最后选中右卡刷出来的「溜佩佩」
    assert operator.refreshed == 3
    assert operator.ocr_calls == 4
    assert operator.clicked_cards[-1] == "溜佩佩"
    assert task.opening_satisfied is True
    # 命中的策略要记进清单，暂停邮件里要用
    assert task.selected_invest_strategies == ["溜佩佩"]


def test_after_opening_satisfied_later_screens_still_refresh():
    """开局达成后，后续每次三选一没命中候选表时也要刷新，而不是直接点收藏/中间卡。"""
    operator = _ScriptedOperator([
        ["专家招募", "狸职手续", "加拉赫顾问"],  # 初始
        ["专家招募", "白银投资", "加拉赫顾问"],
        ["专家招募", "白银投资", "红钻闪耀"],
        ["专家招募", "白银投资", "招财狗"],  # 刷完右卡后出现候选
    ])
    task = _bare_task(
        operator,
        opening_satisfied=True,
        invest_strategy_stage=1,
        recommended_strategy_matcher=PriorityMatcher("招财狗"),
    )

    # 开局达成后不再触发重开，也不进入终止状态
    assert RerollStart.handle_invest_strategy(task, None) is False

    assert operator.refreshed == 3
    assert operator.ocr_calls == 4
    assert operator.clicked_cards[-1] == "招财狗"
    # 走的是「命中候选」而不是基础逻辑的收藏卡/中间卡
    assert operator.points_clicked == []
    assert task.selected_invest_strategies == ["招财狗"]




def test_apply_strategy_recommendations_soft_prefix_is_not_required():
    """推荐投资策略带 ? 前缀时只做优先挑选，不设为开局必选（不强制重开）。"""
    stub = _stub(recommend_invest_strategies=("?这么大的钻石", "?佩佩驾到"))

    assert RerollStart.apply_strategy_recommendations(stub) is True
    assert stub.wanted_invest_strategies is None
    assert stub.recommended_strategy_matcher.match("佩佩驾到") is True
    assert stub.recommended_strategy_matcher.match("这么大的钻石") is True


def test_set_invest_strategy_soft_prefix_only_sets_preference():
    """配置里所有候选都带 ? 时整体软优先：只用于三选一优先挑选。"""
    stub = _stub()

    RerollStart.set_invest_strategy(stub, "?采购专员·彩|?这么大的钻石")

    assert stub.wanted_invest_strategies is None
    assert stub.recommended_strategy_matcher.match("采购专员彩") is True
    assert stub.recommended_strategy_matcher.match("这么大的钻石") is True


def test_auto_filled_recommendation_is_downgraded_to_soft():
    """旧版前端会把推荐自动填进配置；与推荐完全一致时按软优先处理。"""
    stub = _stub(recommend_invest_strategies=("这么大的钻石", "佩佩驾到"))
    RerollStart.set_invest_strategy(stub, "这么大的钻石|佩佩驾到")

    assert stub.wanted_invest_strategies is not None
    assert RerollStart.apply_strategy_recommendations(stub, "这么大的钻石|佩佩驾到") is True
    assert stub.wanted_invest_strategies is None
    assert stub.recommended_strategy_matcher.match("佩佩驾到") is True


def test_manual_strategy_config_is_kept_required():
    """手动配置与推荐不同时仍按必选处理，不被攻略推荐覆盖。"""
    stub = _stub(recommend_invest_strategies=("这么大的钻石", "佩佩驾到"))
    RerollStart.set_invest_strategy(stub, "招财狗")

    assert RerollStart.apply_strategy_recommendations(stub, "招财狗") is False
    assert [m.value for m in stub.wanted_invest_strategies] == ["招财狗"]


def test_set_encounter_partner_splits_required_and_optional():
    """奇遇伙伴：不带前缀必选、带 ? 软优先。"""
    task = _bare_task(_FakeOperator([]))

    RerollStart.set_encounter_partner(task, "泡泡狼 ?周天鸽 ?绷带猫")

    assert len(task.wanted_encounter_partners) == 1
    assert task.wanted_encounter_partners[0].match("泡泡狼") is True
    assert len(task.optional_encounter_partners) == 2
    assert task.optional_encounter_partners[0].match("周天鸽") is True
    assert task.optional_encounter_partners[1].match("绷带猫") is True


def test_detect_encounter_partner_matches_optional():
    """软优先伙伴命中时也应判定为符合，供 handle_game_entered 放行。"""
    class _PartnerOperator:
        def ocr(self, **_kwargs):
            return [((), "本局奇遇", 1.0), ((), "绷带猫", 1.0)]

    task = _bare_task(_PartnerOperator())
    task.wanted_encounter_partners = []
    task.optional_encounter_partners = [strutil.RegexMatcher("绷带猫")]

    assert RerollStart._detect_encounter_partner(task) is True


def test_apply_strategy_partner_recommendations():
    """伙伴推荐：未配置时沿用攻略，已显式配置时不覆盖。"""
    task = _bare_task(_FakeOperator([]))
    task.wanted_encounter_partners = []
    task.optional_encounter_partners = []
    task.recommend_encounter_partners = "?泡泡狼 ?绷带猫"

    assert RerollStart.apply_strategy_partner_recommendations(task) is True
    assert task.wanted_encounter_partners == []
    assert len(task.optional_encounter_partners) == 2

    # 前端已显式配置必选伙伴时，攻略推荐不覆盖
    task.wanted_encounter_partners = [strutil.RegexMatcher("周天鸽")]
    task.optional_encounter_partners = []
    assert RerollStart.apply_strategy_partner_recommendations(task) is False
    assert [m.value for m in task.wanted_encounter_partners] == ["周天鸽"]


# ==================== 攻略推荐：投资环境 ====================

class _EnvOperator:
    """按脚本轮流返回投资环境名称；第一次识别后界面上还有一个刷新按钮。"""

    def __init__(self, script: list[list[str]]):
        self.script = script
        self.calls = 0
        self.points: list[tuple[float, float]] = []
        self.refreshed = 0
        self.window_context = type("_Ctx", (), {"width": 1920, "height": 1080})()

    def ocr(self, **_kwargs):
        names = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        return [((), name, 1.0) for name in names]

    def locate(self, image):
        if image == CWIMG.INVEST_ENV_REFRESH and self.calls == 1:
            return object()
        return None

    def click_box(self, _box, **_kwargs):
        self.refreshed += 1
        return True

    def click_point(self, x, y, **_kwargs):
        self.points.append((x, y))
        return True

    def click_img(self, _image, **_kwargs):
        return True


def _bare_currency_wars(operator, **attributes):
    task = CurrencyWars.__new__(CurrencyWars)
    task.operator = operator
    task.recommend_environments = ()
    task.recommended_strategy_matcher = None
    task.wanted_invest_env = None
    task.optional_invest_env = None
    task.selected_invest_environments = []
    task.selected_invest_strategies = []
    task._detected_env_names = []
    task._selected_invest_card_title = None
    for key, value in attributes.items():
        setattr(task, key, value)
    return task


def test_recommended_environment_is_refreshed_and_clicked():
    """标准模式：推荐环境不在初始三选一时刷新一次，出现后点对应位置。"""
    operator = _EnvOperator([
        ["彩虹时代", "长线利好", "联席决策"],
        ["彩虹时代", "仙舟概念股", "联席决策"],
    ])
    task = _bare_currency_wars(operator, recommend_environments=("?仙舟概念股",))

    assert task._try_select_recommended_environment() is True

    assert operator.refreshed == 1
    assert operator.points == [(0.5, CurrencyWars.INVEST_ENV_CLICK_Y)]
    assert task.selected_invest_environments == ["仙舟概念股"]


def test_environment_falls_back_when_recommendation_never_appears():
    """推荐环境两次都没出现时不阻塞流程，交给收藏/中间环境兜底。"""
    operator = _EnvOperator([["彩虹时代", "长线利好", "联席决策"]])
    task = _bare_currency_wars(operator, recommend_environments=("?仙舟概念股",))

    assert task._try_select_recommended_environment() is False
    assert operator.points == []


def test_apply_strategy_env_recommendations():
    """未配置投资环境时沿用攻略推荐（? 软优先）；已配置时不覆盖。"""
    stub = _RerollStub()
    stub.set_invest_env = RerollStart.set_invest_env.__get__(stub)
    stub.recommend_environments = ("?仙舟概念股", "?联席决策")
    stub.wanted_invest_env = []
    stub.optional_invest_env = []

    assert RerollStart.apply_strategy_env_recommendations(stub) is True
    assert stub.wanted_invest_env == []
    assert [m.value for m in stub.optional_invest_env] == ["仙舟概念股", "联席决策"]

    stub.wanted_invest_env = [strutil.RegexMatcher("彩虹时代")]
    stub.optional_invest_env = []
    stub._raw_invest_env = "彩虹时代"  # 手写配置，与攻略推荐不一致
    assert RerollStart.apply_strategy_env_recommendations(stub) is False
    assert [m.value for m in stub.wanted_invest_env] == ["彩虹时代"]


def test_auto_filled_environment_is_downgraded_to_soft():
    """旧版本按攻略自动带入、却没写 ? 的环境配置，读回来不能当成必选（否则每局都在等同一个环境）。"""
    stub = _RerollStub()
    stub.set_invest_env = RerollStart.set_invest_env.__get__(stub)
    stub._raw_invest_env = ""
    stub.recommend_environments = ("?仙舟概念股", "?联席决策")
    stub.set_invest_env("仙舟概念股 联席决策")  # 旧版本前端带入的格式：没有 ? 前缀
    assert [m.value for m in stub.wanted_invest_env] == ["仙舟概念股", "联席决策"]

    assert RerollStart.apply_strategy_env_recommendations(stub) is True
    assert stub.wanted_invest_env == []
    assert [m.value for m in stub.optional_invest_env] == ["仙舟概念股", "联席决策"]


def test_manual_environment_stays_required():
    """手写的、与攻略推荐不一致的环境配置仍按必选处理。"""
    stub = _RerollStub()
    stub.set_invest_env = RerollStart.set_invest_env.__get__(stub)
    stub._raw_invest_env = ""
    stub.recommend_environments = ("?仙舟概念股", "?联席决策")
    stub.set_invest_env("彩虹时代")

    assert RerollStart.apply_strategy_env_recommendations(stub) is False
    assert [m.value for m in stub.wanted_invest_env] == ["彩虹时代"]


def test_optional_env_miss_does_not_reroll():
    """? 软优先的环境没刷到时不能重开：只有必选环境才拦开局。"""
    task = _bare_task(_FakeOperator([]))
    task.reroll = False
    task.wanted_invest_env = []
    task.optional_invest_env = [strutil.RegexMatcher("仙舟概念股")]
    task.wanted_encounter_partners = []
    task.optional_encounter_partners = []
    task.invest_env_satisfied = False
    task.encounter_partner_satisfied = False

    aborted: list[bool] = []
    original_abort = RerollStart.abort_and_return
    RerollStart.abort_and_return = lambda _self: aborted.append(True)
    try:
        assert RerollStart.handle_game_entered(task) is True
    finally:
        RerollStart.abort_and_return = original_abort

    assert aborted == []
    assert task.opening_satisfied is True


# ==================== 攻略推荐：投资策略三选一 ====================

def test_pick_recommended_column_prefers_leftmost_candidate():
    titles = {0: ["招财狗"], 1: ["固定理财+"], 2: ["群攻星徽"]}
    risk = {0: 0, 1: 0, 2: 0}
    matcher = PriorityMatcher("群攻星徽|固定理财+")

    assert invest_cards.pick_recommended_column(titles, risk, matcher) == (2, "群攻星徽")


def test_pick_recommended_column_skips_field_replacing_card():
    titles = {0: ["大裁员"], 1: ["群攻星徽"]}
    risk = {0: 2, 1: 0}
    matcher = PriorityMatcher("大裁员|群攻星徽")

    assert invest_cards.pick_recommended_column(titles, risk, matcher) == (1, "群攻星徽")


def test_build_priority_matcher_keeps_safe_card_from_mixed_group():
    """同阶段候选里混了清场卡时只剔除那张，不整组丢弃。"""
    matcher = invest_cards.build_priority_matcher(["大裁员|群攻星徽"])

    assert matcher is not None
    assert matcher.names == ["群攻星徽"]


def test_recommended_invest_card_is_selected_first():
    """标准模式：三张卡里有推荐卡时直接选它，不再走「收藏卡/中间卡」。"""
    operator = _FakeOperator([])
    task = _bare_currency_wars(
        operator, recommended_strategy_matcher=PriorityMatcher("群攻星徽|固定理财+"))
    boxes = {0: _OcrItem("招财狗"), 1: _OcrItem("固定理财+"), 2: _OcrItem("环保大使")}
    task._read_invest_cards = lambda: (
        {0: ["招财狗"], 1: ["固定理财+"], 2: ["环保大使"]}, boxes, {0: 0, 1: 0, 2: 0})

    assert task._try_select_recommended_invest_card() is True
    assert operator.clicked_cards == ["固定理财+"]
    assert task.selected_invest_strategies == ["固定理财+"]


class _RefreshBox:
    def __init__(self, x):
        self.center = (x, 300)
        self.source = _ScriptedOperator.REFRESH_MARK


class _RefreshOperator(_FakeOperator):
    """三张卡各带一个刷新按钮，便于验证「没命中就刷新」的循环。"""

    def __init__(self, texts: list[str]):
        super().__init__(texts)
        self.window_context = type("_Ctx", (), {"width": 1920, "height": 1080})()

    def locate_all(self, _image):
        return [_RefreshBox(518), _RefreshBox(960), _RefreshBox(1401)]


def test_recommended_invest_card_refreshes_until_found():
    operator = _RefreshOperator([])
    task = _bare_currency_wars(
        operator, recommended_strategy_matcher=PriorityMatcher("群攻星徽"))
    rounds = [
        ({0: ["招财狗"], 1: ["环保大使"], 2: ["专家招募"]}, {}, {0: 0, 1: 0, 2: 0}),
        ({0: ["招财狗"], 1: ["群攻星徽"], 2: ["专家招募"]},
         {1: _OcrItem("群攻星徽")}, {0: 0, 1: 0, 2: 0}),
    ]
    calls = {"count": 0}

    def read_cards():
        index = min(calls["count"], len(rounds) - 1)
        calls["count"] += 1
        return rounds[index]

    task._read_invest_cards = read_cards

    assert task._try_select_recommended_invest_card() is True
    assert operator.refreshed == 1
    assert operator.clicked_cards[-1] == "群攻星徽"


def test_load_strategy_reads_recommendations():
    """加载真实攻略文件：环境和投资策略推荐都要被读出来备用。"""
    operator = type("_Op", (), {
        "settings": type("_Settings", (), {})(),
        "window_context": type("_Ctx", (), {"width": 1920, "height": 1080})(),
    })()
    task = RerollStart(operator, 1)
    try:
        task.load_strategy("成就S2仙舟舰队6")
        assert task.recommend_environments == ("?仙舟概念股", "?仙舟邀请", "?联席决策")
        assert task.recommended_strategy_matcher is not None
        assert task.recommended_strategy_matcher.match("仙舟舰队星徽套组") is True
    finally:
        task.unload_strategy()
