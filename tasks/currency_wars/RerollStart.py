# noinspection package-requirements
import re

from typing_extensions import deprecated

from SRACore.util import strutil
from SRACore.util.logger import logger
from tasks.img import CWIMG, IMG
from .CurrencyWars import CurrencyWars, StageName
from .invest_cards import PriorityMatcher, build_priority_matcher  # noqa: F401 - PriorityMatcher 保留在原位置导出
from .shared_constants import investment_risk


class RerollStart(CurrencyWars):
    # Boss词条OCR区域（基于1920x1080截图坐标: 30,930-1200,1030）
    BOSS_AFFIX_FROM_X = 0.016
    BOSS_AFFIX_FROM_Y = 0.861
    BOSS_AFFIX_TO_X = 0.625
    BOSS_AFFIX_TO_Y = 0.954

    # Boss名称OCR区域（基于1920x1080截图坐标: 125,700-990,740）
    BOSS_NAME_FROM_X = 0.065
    BOSS_NAME_FROM_Y = 0.648
    BOSS_NAME_TO_X = 0.516
    BOSS_NAME_TO_Y = 0.685

    # 投资策略OCR区域（基于1920x1080截图坐标: 270,455-1650,510）
    INVEST_STRATEGY_OCR_FROM_X = 0.141
    INVEST_STRATEGY_OCR_FROM_Y = 0.421
    INVEST_STRATEGY_OCR_TO_X = 0.859
    INVEST_STRATEGY_OCR_TO_Y = 0.472

    # 奇遇伙伴名称OCR区域（基于1920x1080截图坐标: 1152,648-1344,713）
    ENCOUNTER_PARTNER_OCR_FROM_X = 0.6
    ENCOUNTER_PARTNER_OCR_FROM_Y = 0.6
    ENCOUNTER_PARTNER_OCR_TO_X = 0.7
    ENCOUNTER_PARTNER_OCR_TO_Y = 0.66

    def __init__(self, operator, runtimes, isPointRewardsEnabled: bool = False):
        # 保留可选参数兼容旧调用方；CosmicStrifeTask 现在改用属性赋值传入该开关，
        # 使构造签名与上游保持一致，后续合并上游不会再出现 TypeError。
        super().__init__(operator, runtimes, isPointRewardsEnabled)
        self.reroll = False  # 重开标志
        self.wanted_invest_env: list[strutil.StrMatcher] | None = None  # 需要的投资环境
        self.optional_invest_env: list[strutil.StrMatcher] | None = None  # 可选的投资环境
        self._raw_invest_env: str = ""  # 前端填写的原始投资环境文本（用于识别自动带入的推荐值）
        self.wanted_invest_strategies: list[strutil.StrMatcher] | None = None  # 各阶段需要的投资策略（列表，按阶段顺序）
        self.wanted_boss_names: list[strutil.StrMatcher] | None = None  # 需要的Boss名称
        self.wanted_encounter_partners: list[strutil.StrMatcher] | None = None  # 必选的奇遇伙伴名称
        self.optional_encounter_partners: list[strutil.StrMatcher] | None = None  # 软优先的奇遇伙伴名称
        self.wanted_boss_affixes: list[strutil.StrMatcher] | None = None  # 必须出现的boss词缀
        self.hate_boss_affixes: list[strutil.StrMatcher] | None = None  # 讨厌的boss词缀，出现就重开
        self.invest_strategy_stage = 0  # 投资策略阶段
        self.invest_strategy_satisfied = False  # 满意标志
        self.opening_satisfied = False  # 是否已刷到理想开局（此后转为按攻略打完整局）
        # 每局重新刷开局时用于还原投资策略要求（_mark_opening_satisfied 会把它置 None）
        self._opening_strategy_snapshot: list[strutil.StrMatcher] | None = None
        self._last_strategy_cards: list[str] = []  # 最近一次识别到的三张投资策略卡名
        self.invest_env_satisfied = False  # 本轮进入对局时是否已刷到符合要求的投资环境
        self.encounter_partner_satisfied = False  # 本轮进入对局时是否已刷到符合要求的奇遇伙伴

    def run(self):
        # 配置都在 run() 之前完成，这里捕获的即是「每局重新刷开局」要用的初始策略要求
        self._opening_strategy_snapshot = (
            list(self.wanted_invest_strategies) if self.wanted_invest_strategies else None)
        return super().run()

    def handle_ending(self):
        # 未刷到理想开局时保持现状：不结算也不退出，把局面留给人工接手
        if not self.opening_satisfied:
            return
        # 已按攻略打完整局，回到开始页面后正常收尾
        super().handle_ending()

    def should_continue_next_round(self) -> bool:
        # 本地行为（上游会在这里 break）：刷开局同样按配置次数打满，
        # 打完一局继续进入下一局；下一局开始前由 on_round_start 重置开局判定并重新刷。
        return True

    def on_round_start(self, index: int) -> None:
        """每局进入前重置开局判定，使刷开局在每一局都重新生效"""
        if index == 0:
            return  # 首局状态本来就是干净的
        self._reset_opening_state()

    def _reset_opening_state(self) -> None:
        """清掉上一局的开局判定结果，本局重新按配置刷开局"""
        self.opening_satisfied = False
        self.reroll = False
        self.invest_strategy_stage = 0
        self.invest_strategy_satisfied = False
        self.invest_env_satisfied = False
        self.encounter_partner_satisfied = False
        self._last_strategy_cards = []
        self.wanted_invest_strategies = (
            list(self._opening_strategy_snapshot) if self._opening_strategy_snapshot else None)
        logger.info("开始新一局，重新判定开局条件（刷到满意开局再打完本局）")

    @staticmethod
    @deprecated("此方法已过时，请使用 strutil.normalize_ocr_text 方法")
    def _normalize_ocr_text(text: str) -> str:
        return text.strip().replace("·", "").replace("•", "").replace("?", "").replace(" ", "")

    @staticmethod
    @deprecated("此方法已过时，请使用 strutil.is_substring 方法")
    def _is_substring(a: str, b: str) -> bool:
        """Return True if `a` is a substring of `b` or `b` is a substring of `a`."""
        if not a or not b:
            return False
        return a in b or b in a

    def set_invest_env(self, invest_env: str):
        """设置投资环境"""
        self._raw_invest_env = invest_env
        invest_env_tokens = invest_env.split()
        self.wanted_invest_env = list()
        self.optional_invest_env = list()
        for item in invest_env_tokens:
            if item.startswith(("?", "？")):
                self.optional_invest_env.append(strutil.RegexMatcher(item[1:]))
            else:
                self.wanted_invest_env.append(strutil.RegexMatcher(item))

    def set_invest_strategy(self, invest_strategy: str):
        """设置投资策略

        投资策略使用分号分隔，按照顺序分别对应阶段1、阶段2...
        同一阶段内可用 `|` 分隔多个候选：三选一里出现任意一张即可，越靠左越优先。
        留空表示该阶段无要求；所有候选都带 `?` 前缀时整体按软优先处理（只作为优先挑选，
        不因刷不到而重开）。例如：
        - "策略1;策略2"：阶段1需要策略1，阶段2需要策略2
        - "策略1|策略2"：阶段1的候选为策略1、策略2，命中任意一张即算满足
        - ";策略2"：阶段1无要求，阶段2需要策略2
        - "策略1;"：阶段1需要策略1，满足后即达成理想开局，按攻略打完整局
        - "?策略1|?策略2"：只优先挑选，不强制刷开局
        """
        if not invest_strategy:
            return
        # 使用分号分隔各阶段的投资策略要求
        stages = strutil.normalize_unicode(invest_strategy).split(";")
        # 去除末尾空字符串（如"策略1;"会分割为["策略1", ""]）
        if stages[-1] == "":
            stages.pop()
        raw_candidates = [candidate.strip() for stage in stages
                          for candidate in re.split(r"[|｜]", stage) if candidate.strip()]
        soft = bool(raw_candidates) and all(name.startswith(("?", "？")) for name in raw_candidates)
        # 去掉每个候选前的 ?，避免问号留在卡名匹配里
        stages = [re.sub(r"(^|[|｜])\s*[?？]", r"\1", stage).strip() for stage in stages]
        for stage in stages:
            for candidate in re.split(r"[|｜]", stage):
                if investment_risk(candidate) == 2:
                    logger.warning(f"投资策略候选「{candidate.strip()}」会清空/替换阵容，"
                                   f"仍按显式配置参与匹配，请确认是否要移除")
        matchers = [self._build_strategy_matcher(stage) for stage in stages]
        priority_matcher = next((m for m in matchers if isinstance(m, PriorityMatcher)), None)
        if soft:
            # 整体软优先：只用于后续三选一的优先挑选，不作为开局必须命中的条件
            if priority_matcher is not None:
                self.recommended_strategy_matcher = priority_matcher
            logger.info(f"投资策略配置为软优先（不强制刷开局）：{invest_strategy}")
            return
        self.wanted_invest_strategies = matchers
        # 显式配置了候选表时，开局达成后的三选一也按它优先挑选
        if priority_matcher is not None:
            self.recommended_strategy_matcher = priority_matcher

    @staticmethod
    def _build_strategy_matcher(stage: str) -> strutil.StrMatcher:
        """构造单个阶段的匹配器：含 `|` 候选时按优先级匹配，否则沿用原来的正则匹配。"""
        if re.search(r"[|｜]", stage):
            matcher = PriorityMatcher(stage)
            if matcher:
                return matcher
        return strutil.RegexMatcher(strutil.clean_text(stage))

    @staticmethod
    def _configured_strategy_names(configured: str) -> set[str]:
        """把配置字符串拆成卡名集合，用于判断它是否只是攻略推荐的自动带入。"""
        names: set[str] = set()
        for stage in strutil.normalize_unicode(configured or "").split(";"):
            for candidate in re.split(r"[|｜]", stage):
                name = candidate.strip().lstrip("?？")
                if name:
                    names.add(strutil.clean_text(name))
        return names

    @staticmethod
    def _configured_env_names(configured: str) -> set[str]:
        """把投资环境配置拆成名称集合，用于判断它是否只是攻略推荐的自动带入。"""
        names: set[str] = set()
        for candidate in strutil.normalize_unicode(configured or "").split():
            name = candidate.strip().lstrip("?？")
            if name:
                names.add(strutil.clean_text(name))
        return names

    def apply_strategy_recommendations(self, configured: str = "") -> bool:
        """未显式配置投资策略时，把攻略推荐作为三选一时的优先候选（不强制刷开局）。

        攻略里的推荐表是按优先级排列的候选（分号分隔），合并成一张候选表：
        后续每次三选一都优先挑这张表里的卡，没命中就刷新；但不会因为刷不到推荐而重开。
        显式配置了投资策略时以显式配置为准；若配置内容与攻略推荐完全一致（前端旧版本
        会自动带入），则视为软优先，避免把自动带入的推荐误当成必选条件。

        :param configured: 前端填写的原始配置，用于识别「与推荐完全一致」的情况
        :return: True-已应用攻略推荐；False-攻略无推荐或已显式配置投资策略
        """
        if not self.recommend_invest_strategies:
            return False
        matcher = build_priority_matcher(self.recommend_invest_strategies)
        if matcher is None:
            return False
        self.recommended_strategy_matcher = matcher
        if self.wanted_invest_strategies:
            if configured and self._configured_strategy_names(configured) == set(matcher.names):
                self.wanted_invest_strategies = None
                logger.info("投资策略配置与攻略推荐一致，按软优先处理（不强制刷开局）")
                return True
            return False  # 前端显式配置优先，且按显式配置的必选/软优先处理
        logger.info(f"未配置投资策略，按攻略推荐优先挑选（不强制刷开局）："
                    f"{matcher.value.replace('|', '、')}")
        return True

    def apply_strategy_env_recommendations(self) -> bool:
        """未显式配置投资环境时，沿用所选攻略推荐（? 前缀软优先，不强制重开）。

        :return: True-已应用攻略推荐；False-攻略无推荐或已显式配置投资环境
        """
        if self.wanted_invest_env or self.optional_invest_env:
            # 旧版本前端会把攻略推荐自动带进输入框并保存下来，读回来就成了「必选」，
            # 于是不管换哪份攻略都在等同一个环境（表现为环境固定、反复重开）。
            # 与当前攻略推荐完全一致时按软优先处理，避免把自动带入的推荐误当成必选条件。
            recommended_names = {strutil.clean_text(name.lstrip("?？"))
                                 for name in self.recommend_environments}
            recommended_names.discard("")
            raw_env = getattr(self, "_raw_invest_env", "")
            if (recommended_names and raw_env
                    and self._configured_env_names(raw_env) == recommended_names):
                self.set_invest_env(" ".join(f"?{name.lstrip('?？')}"
                                             for name in self.recommend_environments))
                logger.info("投资环境配置与攻略推荐一致，按软优先处理（不强制刷开局）")
                return True
            return False  # 前端已显式配置，优先用前端的
        if not self.recommend_environments:
            return False
        recommended = " ".join(self.recommend_environments)
        self.set_invest_env(recommended)
        logger.info(f"未配置投资环境，沿用攻略推荐：{recommended}")
        return True

    def apply_strategy_partner_recommendations(self) -> bool:
        """未显式配置奇遇伙伴时，沿用所选攻略推荐的奇遇伙伴（空格分隔，? 软优先）。"""
        if self.wanted_encounter_partners or self.optional_encounter_partners:
            return False  # 前端已显式配置，优先用前端的
        recommended = getattr(self, "recommend_encounter_partners", "") or ""
        if not recommended.strip():
            return False
        self.set_encounter_partner(recommended)
        logger.info(f"未配置奇遇伙伴，沿用攻略推荐：{recommended}")
        return True

    def set_boss_name(self, boss_names: str):
        """
        设置boss名称
        格式：第一位面;第二位面;第三位面
        """
        if not boss_names:
            return
        boss_name_tokens = strutil.normalize_unicode(boss_names).split(";") if boss_names else []
        normalized_boss_names: list[strutil.StrMatcher] = [strutil.RegexMatcher(strutil.clean_text(item)) for item in boss_name_tokens[:3]]
        while len(normalized_boss_names) < 3:
            normalized_boss_names.append(strutil.ContainsMatcher(""))
        self.wanted_boss_names = normalized_boss_names if any(normalized_boss_names) else None

    def set_encounter_partner(self, encounter_partners: str):
        """设置奇遇伙伴要求

        多个伙伴名以空格分隔，识别到其中任意一个即视为符合要求；留空表示不限制。
        带 ``?`` 前缀的伙伴为软优先：命中更好，但刷不到不会重开；不带前缀的是必选。
        """
        self.wanted_encounter_partners = list()
        self.optional_encounter_partners = list()
        if not encounter_partners:
            return
        for item in encounter_partners.split():
            optional = item.startswith(("?", "？"))
            name = strutil.clean_text(item[1:] if optional else item)
            if not name:
                continue
            matcher = strutil.RegexMatcher(name)
            if optional:
                self.optional_encounter_partners.append(matcher)
            else:
                self.wanted_encounter_partners.append(matcher)

    def set_boss_affix(self, boss_affix: str):
        """设置boss词缀"""
        if not boss_affix:
            return
        boss_affix_tokens = boss_affix.split() if boss_affix else []
        self.wanted_boss_affixes = list()
        self.hate_boss_affixes = list()
        for item in boss_affix_tokens:
            if item.startswith(("!", "！")):
                self.hate_boss_affixes.append(strutil.RegexMatcher(strutil.clean_text(item[1:])))
            else:
                self.wanted_boss_affixes.append(strutil.RegexMatcher(strutil.clean_text(item)))

    def handle_boss_info(self) -> None:
        # 每次判定前重置，避免上一次的结果影响本轮
        self.encounter_partner_satisfied = False

        if self.wanted_boss_names:
            logger.info("检测到开局，正在识别Boss名称...")
            if not self._detect_boss_name():
                logger.info("Boss名称不符合要求，准备重开...")
                self.reroll = True

        if not self.reroll and (self.wanted_encounter_partners or self.optional_encounter_partners):
            logger.info("检测到开局，正在识别奇遇伙伴...")
            if not self._detect_encounter_partner():
                # 只有「必选」伙伴未命中才重开；软优先伙伴刷不到就继续游戏
                if self.wanted_encounter_partners:
                    logger.info("必选奇遇伙伴不符合要求，准备重开...")
                    self.reroll = True
                else:
                    logger.info("软优先奇遇伙伴未命中，继续游戏...")
            else:
                self.encounter_partner_satisfied = True
                logger.info("奇遇伙伴符合要求，继续游戏...")

        if not self.reroll and (self.wanted_boss_affixes or self.hate_boss_affixes):
            logger.info("检测到开局，正在识别Boss词缀...")
            if not self._detect_boss_affix():
                logger.info("Boss词缀不符合要求，准备重开...")
                self.reroll = True
            else:
                logger.info("Boss词缀符合要求，继续游戏...")

    def handle_invest_environment(self) -> None:
        # 每次判定前重置，避免上一次的匹配结果影响本轮
        self.invest_env_satisfied = False
        if not (self.wanted_invest_env or self.optional_invest_env):
            # 没有显式要求：按「攻略推荐 > 收藏/中间环境」处理
            super().handle_invest_environment()
            return

        for _ in range(2):
            logger.info("正在识别投资环境...")
            result = self._detect_invest_env()
            if result != -1:
                self.operator.click_point(0.25 * (result + 1), self.INVEST_ENV_CLICK_Y,
                                          tag="投资环境", trace=True)  # 每个环境占屏幕宽度的25%
                self.operator.click_img(IMG.ENSURE2, after_sleep=1, retry=3)
                self.invest_env_satisfied = True
                logger.info("投资环境符合要求，继续游戏...")
                if 0 <= result < len(self._detected_env_names):
                    self._record_invest_environment(self._detected_env_names[result])
                break

            logger.info("投资环境不符合要求，尝试刷新...")
            refresh_box = self.operator.locate(CWIMG.INVEST_ENV_REFRESH)
            if refresh_box is not None:
                self.operator.click_box(refresh_box, after_sleep=1)
                continue
            if self.wanted_invest_env:
                logger.info("无法刷新，准备重开...")
                self.reroll = True
            else:
                logger.info("软优先的投资环境未刷到，改用默认环境继续游戏...")
                self._select_default_invest_environment()
            break

    def handle_game_entered(self) -> bool:
        # 本轮是否刷到了符合要求的投资环境与奇遇伙伴；每次进入对局只判定一次
        invest_env_satisfied = self.invest_env_satisfied
        self.invest_env_satisfied = False
        encounter_partner_satisfied = self.encounter_partner_satisfied
        self.encounter_partner_satisfied = False

        if self.reroll:
            self.abort_and_return()
            self.reroll = False
            return False
        if self.opening_satisfied:
            return True
        # 没有投资策略要求，或所有阶段要求均已满足：仍需确认投资环境与奇遇伙伴达标。
        # 从「继续进度」/准备阶段直接进入对局不会经过开局判定，此时必须重开。
        if not self.wanted_invest_strategies or self.invest_strategy_stage >= len(self.wanted_invest_strategies):
            unsatisfied = []
            # 只有必选环境没刷到才重开；? 前缀的软优先环境刷不到就继续
            if self.wanted_invest_env and not invest_env_satisfied:
                unsatisfied.append("投资环境")
            if self.wanted_encounter_partners and not encounter_partner_satisfied:
                unsatisfied.append("奇遇伙伴")
            if unsatisfied:
                logger.info(f"尚未刷到符合要求的{'、'.join(unsatisfied)}，准备重开...")
                self.abort_and_return()
                return False
            # 达标后按本地流程继续打完整局，而不是停在这里
            logger.info("已刷到满足要求的开局，转为按攻略继续对局...")
            self._mark_opening_satisfied()
        return True

    def _mark_opening_satisfied(self) -> None:
        """标记理想开局已达成：保留任务运行状态，交给游戏循环按攻略打完整局"""
        self.opening_satisfied = True
        # 后续不再需要识别投资策略阶段
        self.wanted_invest_strategies = None

    def _continue_with_default_strategy(self, prev_stage: StageName | None, reason: str) -> bool:
        """理想开局已达成：当前弹出的投资策略交给基础逻辑选择，然后继续对局

        :return: False-非终止状态，关卡阶段流程会继续等待下一个界面
        """
        logger.info(f"{reason}，转为按攻略继续对局...")
        self._mark_opening_satisfied()
        super().handle_invest_strategy(prev_stage=prev_stage)
        return False

    def _record_fallback_strategy(self) -> None:
        """记录兜底选择：优先记基础逻辑实际选中的卡名，读不到再退回收藏卡/中间卡"""
        self.invest_strategy_misses += 1
        chosen = getattr(self, "_selected_invest_card_title", None)
        if chosen:
            name = chosen
        elif self.operator.locate(CWIMG.COLLECTION):
            name = "收藏卡（未刷到候选）"
        elif len(self._last_strategy_cards) > 1:
            name = self._last_strategy_cards[1]
        else:
            name = "中间卡（未刷到候选）"
        logger.info(f"未命中候选，按兜底选择：{name}")
        self._record_invest_strategy(name)

    # 刷新次数沿用基类（来自 shared_constants.INVEST_STRATEGY_REFRESH_TIMES）：一屏三张卡各带一个刷新按钮

    def _select_invest_strategy(self, matcher: strutil.StrMatcher, desc: str) -> bool:
        """在当前投资策略界面按候选表挑选，没命中就逐个刷新卡牌。

        界面上三张卡各带一个刷新按钮（用掉后图标消失），不是全局刷新：
        每次 locate_all 取最左边剩下的那个，正好轮流刷新左/中/右三张卡。
        因此「3 次刷新」需要「4 次识别」——最后一张卡刷完必须再看一眼，
        否则它刷新后的结果永远不会被识别到。

        :param matcher: 候选表，命中任意一张即选中，越靠左越优先
        :param desc: 日志里用于区分场景的描述（阶段N / 开局已达成）
        :return: True-已选中并确认；False-刷新用尽仍未命中
        """
        for attempt in range(self.INVEST_STRATEGY_REFRESH_TIMES + 1):
            logger.info(f"正在识别投资策略（{desc}）...")
            box = self._detect_invest_strategy(matcher)
            if box is not None:
                logger.info("投资策略符合要求，继续游戏...")
                self.operator.click_box(box)
                self.operator.click_img(IMG.ENSURE2, after_sleep=1, retry=3)
                self._record_invest_strategy(getattr(box, "source", ""))
                self.post_invest_strategy()
                return True

            if attempt == self.INVEST_STRATEGY_REFRESH_TIMES:
                break
            logger.info(f"投资策略不符合要求（候选：{matcher.value}），正在刷新...")
            refresh_boxes = self.operator.locate_all(CWIMG.INVEST_STRATEGY_REFRESH)
            if not refresh_boxes:
                logger.info("已无刷新次数")
                break
            self.operator.click_box(refresh_boxes[0], after_sleep=1)
        return False

    def _pick_recommended_strategy(self) -> bool:
        """理想开局达成后：后续每次三选一仍按候选表挑选，未命中同样刷新手上的三张卡。

        :return: True-已选择并确认；False-刷新用尽仍未命中，交由基础逻辑处理
        """
        matcher = self.recommended_strategy_matcher
        if matcher is None:
            return False
        return self._select_invest_strategy(matcher, "开局已达成")

    def handle_invest_strategy(self, prev_stage: StageName | None) -> bool:
        # 已刷到理想开局：后续弹出的投资策略优先按候选表挑选，未命中再交给基础逻辑
        if self.opening_satisfied:
            if self._pick_recommended_strategy():
                return False
            # 先让基础逻辑按危害等级选卡，再记录它实际选中的那张，避免邮件里的记录与实际点击不一致。
            super().handle_invest_strategy(prev_stage=prev_stage)
            if self.recommended_strategy_matcher is not None:
                self._record_fallback_strategy()
            return False

        # 检测是否为同一阶段的re-trigger（游戏连续两次弹出投资策略选择界面）
        # prev_stage == StageName.SELECT_INVEST_STRATEGY 表示上一个阶段也是投资策略选择，即re-trigger
        is_retrigger = False
        if prev_stage == StageName.SELECT_INVEST_STRATEGY and self.wanted_invest_strategies:
            retrigger_index = self.invest_strategy_stage - 1
            if 0 <= retrigger_index < len(self.wanted_invest_strategies):
                current_stage_index = retrigger_index
                is_retrigger = True
                logger.info(f"检测到投资策略re-trigger，阶段{current_stage_index + 1}未变更，不推进阶段")
            else:
                # re-trigger 但索引越界，说明已无更多阶段要求
                return self._continue_with_default_strategy(prev_stage, f"阶段{self.invest_strategy_stage}已无更多投资策略要求")
        else:
            current_stage_index = self.invest_strategy_stage
            self.invest_strategy_stage += 1

        # 检查当前阶段是否有投资策略要求
        if not self.wanted_invest_strategies or current_stage_index >= len(self.wanted_invest_strategies):
            # 没有更多要求
            return self._continue_with_default_strategy(prev_stage, f"阶段{self.invest_strategy_stage}无投资策略要求，所有阶段已满足")
        
        wanted_strategy = self.wanted_invest_strategies[current_stage_index]
        if not wanted_strategy:
            # 当前阶段无要求，直接继续下一阶段
            logger.info(f"阶段{self.invest_strategy_stage}无投资策略要求，继续游戏...")
            super().handle_invest_strategy(prev_stage=prev_stage)
            # 已是最后一个阶段：理想开局达成，交给游戏循环继续对局
            if current_stage_index + 1 >= len(self.wanted_invest_strategies):
                logger.info("所有阶段投资策略已满足，转为按攻略继续对局...")
                self._mark_opening_satisfied()
            return False

        # 刷开局阶段：按当前阶段要求识别 + 刷新，命中即选中
        if self._select_invest_strategy(wanted_strategy, f"阶段{self.invest_strategy_stage}"):
            # 已是最后一个阶段：理想开局达成，交给游戏循环继续对局
            if current_stage_index + 1 >= len(self.wanted_invest_strategies):
                logger.info("当前阶段满足且无后续要求，转为按攻略继续对局...")
                self._mark_opening_satisfied()
                return True
            # 选择后可能立刻弹出追加的投资策略三选一（如「黄金投资」的黄金品质选择），
            # 不能在这里结束关卡循环，否则后续流程会把策略界面当成备战界面
            # （吸收上游 13008dc 的修复；选中逻辑仍走本地的多选+刷新实现）
            logger.info("已确认投资策略，继续等待后续关卡状态")
            return False

        # 三张卡都刷过、且最后一次识别仍未命中：不再重开，按基础逻辑（收藏卡/中间卡）选一张继续对局
        self._continue_with_default_strategy(
            prev_stage,
            f"阶段{self.invest_strategy_stage}未刷到要求的投资策略（不重开）",
        )
        self._record_fallback_strategy()
        return False

    def handle_stage_transitioned(self) -> bool:
        if self.reroll:
            if not self.abort_and_return():
                # 退出对局失败，停止任务避免后续流程在错误页面误操作
                logger.error("刷开局重开失败，停止刷开局任务")
                self.is_game_over = True
                self.is_running = False
            self.reroll = False
            return False
        return self.is_running

    def _detect_invest_strategy(self, wanted_strategy: strutil.StrMatcher):
        """
        检测投资策略是否符合要求
        
        :param wanted_strategy: 当前阶段需要的投资策略，如果为空则使用全部期望策略
        :return: Box-匹配到的投资策略框，None-未匹配到任何投资策略
        """
        detected_invest_strategy = list()
        raw_results = self.operator.ocr_boxes(
            from_x=self.INVEST_STRATEGY_OCR_FROM_X,
            from_y=self.INVEST_STRATEGY_OCR_FROM_Y,
            to_x=self.INVEST_STRATEGY_OCR_TO_X,
            to_y=self.INVEST_STRATEGY_OCR_TO_Y,
        )
        # 边界处理：OCR识别失败/无结果
        if not raw_results:  # 覆盖None和空列表两种情况
            logger.warning("投资策略OCR识别失败：无识别结果")
            return None

        # 解析OCR结果：过滤空字符串，仅保留有效词缀
        for item in raw_results:
            # 提取并清洗词缀文本
            item.source = strutil.clean_text(item.source)  # 去除常见的干扰字符
            detected_invest_strategy.append(item.source)

        # 日志输出识别到的词缀，便于调试
        logger.info(f"识别到投资策略：{detected_invest_strategy}")
        self._last_strategy_cards = detected_invest_strategy

        # 使用指定的当前阶段策略进行匹配：同一阶段有多个候选（`|` 分隔）时，靠左的候选优先
        best_box = None
        best_priority = 0
        priority_of = getattr(wanted_strategy, "priority", None)
        for invest_strategy in raw_results:
            if not wanted_strategy.match(invest_strategy.source):
                continue
            priority = priority_of(invest_strategy.source) if priority_of else 0
            if best_box is None or priority < best_priority:
                best_box, best_priority = invest_strategy, priority
        if best_box is not None:
            if investment_risk(best_box.source) == 2:
                logger.warning(f"命中了会清空/替换阵容的投资策略 {best_box.source}，"
                               f"这是显式配置或攻略推荐的结果，请确认对局影响")
            logger.info(f"检测到需要的投资策略 {best_box.source} (匹配: {wanted_strategy.value})")
        return best_box

    def _detect_boss_affix(self) -> bool:
        """
        检测Boss词缀是否符合筛选规则（仇恨词缀/需要词缀/可选词缀）
        筛选规则优先级：仇恨词缀 > 需要词缀 > 可选词缀
        :return: True-词缀符合要求，False-词缀不符合要求
        """
        detected_affixes = []
        # 执行OCR识别Boss词缀
        raw_results = self.operator.ocr(
            from_x=self.BOSS_AFFIX_FROM_X,
            from_y=self.BOSS_AFFIX_FROM_Y,
            to_x=self.BOSS_AFFIX_TO_X,
            to_y=self.BOSS_AFFIX_TO_Y
        )
        # 边界处理：OCR识别失败/无结果
        if not raw_results:  # 覆盖None和空列表两种情况
            logger.warning("Boss词缀OCR识别失败：无识别结果")
            return False

        # 解析OCR结果：过滤空字符串+去重，仅保留有效词缀
        for item in raw_results:
            # 提取并清洗词缀文本
            affix_text = strutil.clean_text(str(item[1]))
            if not affix_text:  # 过滤空字符串
                continue
            detected_affixes.append(affix_text)

        # 日志输出识别到的词缀，便于调试
        logger.info(f"识别到Boss词缀：{detected_affixes}")

        # 筛选规则校验（优先级：仇恨词缀 → 需要词缀 → 可选词缀）
        # 规则1：检测仇恨词缀（只要包含任意一个，直接返回False）
        if self.hate_boss_affixes:
            for hate_affix in self.hate_boss_affixes:
                # 仇恨词缀采用匹配器匹配（RegexMatcher 正则搜索），只要识别到的任一词缀命中仇恨词缀即判定为不符合
                for aff in detected_affixes:
                    if hate_affix.match(aff):
                        logger.warning(f"检测到词缀【{hate_affix.value}】(识别:{aff})，不符合要求")
                        return False

        # 规则2：检测需要词缀（必须包含所有需要词缀，否则返回False）
        if self.wanted_boss_affixes:
            for wanted_affix in self.wanted_boss_affixes:
                found = False
                for aff in detected_affixes:
                    if wanted_affix.match(aff):
                        found = True
                        break
                if not found:
                    logger.warning(f"缺少需要词缀【{wanted_affix.value}】，不符合要求")
                    return False
        return True

    def _detect_boss_name(self) -> bool:
        """检测Boss名称是否符合筛选规则，顺序依次对应第一、二、三位面。"""
        raw_results = self.operator.ocr(
            from_x=self.BOSS_NAME_FROM_X,
            from_y=self.BOSS_NAME_FROM_Y,
            to_x=self.BOSS_NAME_TO_X,
            to_y=self.BOSS_NAME_TO_Y
        )
        if not raw_results:
            logger.warning("Boss名称OCR识别失败：无识别结果")
            return False

        sorted_results = sorted(raw_results, key=lambda _item: _item[0][0][0])
        detected_boss_names = []
        for item in sorted_results:
            boss_name = strutil.clean_text(str(item[1]))
            if not boss_name:
                continue
            detected_boss_names.append(boss_name)

        detected_boss_names = detected_boss_names[:3]
        logger.info(f"识别到Boss名称：{detected_boss_names}")

        if not self.wanted_boss_names:
            return True

        for i, wanted_boss_name in enumerate(self.wanted_boss_names):
            if not wanted_boss_name:
                continue
            if i >= len(detected_boss_names):
                logger.warning(f"第{i + 1}位面Boss名称缺失，期望【{wanted_boss_name}】")
                return False
            # 使用匹配器匹配判断名称是否符合要求
            detected_name = detected_boss_names[i]
            if not wanted_boss_name.match(detected_name):
                logger.warning(
                    f"第{i + 1}位面Boss名称不符合要求，识别到【{detected_name}】，期望包含【{wanted_boss_name.value}】"
                )
                return False

        return True

    def _detect_encounter_partner(self) -> bool:
        """识别本局奇遇伙伴名称，判断是否符合配置要求"""
        raw_results = self.operator.ocr(
            from_x=self.ENCOUNTER_PARTNER_OCR_FROM_X,
            from_y=self.ENCOUNTER_PARTNER_OCR_FROM_Y,
            to_x=self.ENCOUNTER_PARTNER_OCR_TO_X,
            to_y=self.ENCOUNTER_PARTNER_OCR_TO_Y,
        )
        if not raw_results:
            logger.warning("奇遇伙伴OCR识别失败：无识别结果")
            return False

        detected_names = [strutil.clean_text(str(item[1])) for item in raw_results]
        logger.info(f"识别到奇遇伙伴：{detected_names}")

        for name in detected_names:
            for want in self.wanted_encounter_partners or []:
                if want.match(name):
                    logger.info(f"奇遇伙伴符合要求【{name}】(必选匹配: {want.value})")
                    return True
            for opt in self.optional_encounter_partners or []:
                if opt.match(name):
                    logger.info(f"奇遇伙伴符合要求【{name}】(软优先匹配: {opt.value})")
                    return True
        return False

    def _detect_invest_env(self):
        """识别三个投资环境，返回符合要求的那个下标；都不符合返回 -1。"""
        detected_invest_env = self._read_invest_environment_names()
        if not detected_invest_env:
            return -1

        # 优先检测必须的投资环境
        for i, env in enumerate(detected_invest_env):
            for want in self.wanted_invest_env or []:
                if want.match(env):
                    logger.info(f"检测到必须的投资环境【{env}】(匹配: {want.value})")
                    return i

        # 如果没有必须的投资环境，检测可选的投资环境
        for i, env in enumerate(detected_invest_env):
            for opt in self.optional_invest_env or []:
                if opt.match(env):
                    logger.info(f"检测到可选的投资环境【{env}】(匹配: {opt.value})")
                    return i

        # 既没有必须的投资环境，也没有可选的投资环境
        return -1



