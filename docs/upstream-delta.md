# 本仓库相对上游的功能差异与重建指南

> **用途**：本仓库以 `upstream/main`（Shasnow/StarRailAssistant）为主干，只做补充实现。
> 如果后续合并上游时冲突过多、难以逐块解决，可以**丢弃本地实现、整体对齐上游**，
> 再按本文档逐项重做这些功能。
>
> **基准**
>
> - 上游：`upstream/main @ 21d02bf`（`v2.28.0`，2026-12-10；本地已在 `4ee9f22` 合并）
> - 本地：合并上游 `21d02bf` 之后的 `main`（本文档随合并提交同步更新）
> - 生成方式：`git diff upstream/main` / 方法级 AST 对比
>
> **维护**：每次合并上游后，重新跑一遍第 4 节的差异清单，增删功能项。

---

## 1. 使用说明

### 1.1 什么时候用

- 合并上游时同一文件出现大量冲突（例如上游重写了 `CurrencyWars.py` / `RerollStart.py` 的整个流程）
- 上游重构后本地补丁大面积失效，逐块 merge 的成本高于重做
- 需要判断「某个行为是上游原本就有，还是本仓库改的」

### 1.2 重建原则

| 原则 | 说明 |
|---|---|
| 上游优先 | 同一函数上游有改动时，先整体取上游版本，再把本地逻辑以**覆写方法 / 末尾追加钩子**的方式挂回去，不要反过来用本地整段覆盖上游 |
| 不删除上游能力 | 本地新增的方法可以丢，但上游的方法、常量、模板不能被本地实现挤掉（见 §7 的 `_equipment_others_available`） |
| 数据与代码分离 | 攻略 JSON、策略名单、术语表属于数据，重建时直接拷贝，不需要重新推导 |
| 生成文件不手改 | `SRACore/models/*.py`、`SRACore/localization/resources_*.json`、`terms.zh-cn.json` 由 `npm run modelgen` / `npm run pyl10nc` 生成，改 C# 或 TOML 后重新生成 |
| 每项可独立验证 | 每个功能都对应测试文件或用例，重建一项就跑一项，不要最后一起跑 |

### 1.3 维护约定

**每次新增/修改本地功能，必须同步更新本文档**，否则下次合并时无法判断哪些是本地补充：

1. §2 总览表加一行（编号 `F27`、`F28`… 顺延）
2. §3 加对应小节：目的、涉及文件与符号、关键常量/坐标、实现要点、验收方式
3. §4 文件级索引给相关文件补上功能编号（新增文件加入 §4.1，改上游文件加入 §4.2）
4. §5 重建顺序放到合适的步骤；有依赖关系时在末尾注明
5. 有新增测试就补进 §6，有踩坑就补进 §7

### 1.4 重建流程

```bash
# 1. 以最新上游建立干净分支
git fetch upstream
git checkout -B rebuild upstream/main

# 2. 按 §5 的顺序重做功能（数据类功能可直接 checkout 旧文件）
git checkout <old-commit> -- tasks/currency_wars/strategies/
git checkout <old-commit> -- tasks/currency_wars/invest_cards.py \
    tasks/currency_wars/shared_constants.py \
    SRACore/notification/alerts.py

# 3. 前端：改完 C# 模型必须重新生成 Python 模型
npm run modelgen
npm run pyl10nc

# 4. 验证
.venv/Scripts/python.exe -m pytest tests/ -q
dotnet build SRAFrontend/SRAFrontend.sln -c Debug
```

`<old-commit>` 用重建前的最后一个正常提交（当前为 `c359922`）。

---

## 2. 差异总览

| 编号 | 功能 | 类型 | 主要文件 | 可丢弃性 |
|---|---|---|---|---|
| F01 | 攻略推荐的投资环境/策略/伙伴自动注入 | 后端 | `CurrencyWars.py`、`RerollStart.py`、`CosmicStrifeTask.py` | 核心，必须重做 |
| F02 | `?` 软优先与 `\|` 同阶段候选语法 | 后端 | `invest_cards.py`、`RerollStart.py`、`CurrencyWars.py` | 核心 |
| F03 | 刷到理想开局后打完整局，并按配置次数打满（每局重新刷） | 后端 | `RerollStart.py`、`CurrencyWars.py` | 核心（行为变更） |
| F04 | 投资策略卡危害判断与安全兜底 | 后端 | `shared_constants.py`、`invest_cards.py` | 核心 |
| F05 | 投资环境按攻略推荐挑选 | 后端 | `CurrencyWars.py`、`RerollStart.py` | 核心 |
| F06 | 3-7 最终关前停止并邮件汇报（配置项，默认关闭） | 后端 + 前端 | `CurrencyWars.py`、`TasksConfig.cs`、`CosmicStrife.axaml` | 可配置 |
| F07 | 无人值守看门狗（四类告警） | 后端 | `CurrencyWars.py`、`alerts.py` | 建议保留 |
| F08 | 「挑战失败」界面识别 | 后端 | `CurrencyWars.py` | 建议保留 |
| F09 | 启动时战斗等待 / 继续进度 | 后端 | `CurrencyWars.py` | 建议保留 |
| F10 | 商店按槽位下标购买 | 后端 | `CurrencyWars.py` | 修复类 |
| F11 | 金币/人口识别兜底 | 后端 | `CurrencyWars.py` | 修复类 |
| F12 | 角色扫描与装备计数 | 后端 | `CurrencyWars.py`、`characters.py` | 修复类 |
| F13 | 分发层参数与攻略注入 | 后端 | `CosmicStrifeTask.py` | 核心 |
| F14 | 前端攻略切换联动 + 快照字段 | 前端 | `TaskPageViewModel.cs`、`TasksConfig.cs`、`Strategy.cs` | 核心 |
| F15 | 投资策略输入提示与本地化 | 前端 | `CosmicStrife.axaml`、`Resources.*.resx` | 体验 |
| F16 | 首页/主窗口精简 | 前端 | `HomePage*`、`MainWindow*` | 可丢弃 |
| F17 | 启动健壮性（错误落盘/不提权/路径回退） | 后端 | `main.py`、`SRACore/__main__.py`、`StartGameTask.py`、启动脚本 | 建议保留 |
| F18 | 邮件通知补强 | 后端 | `alerts.py`、`email.py`、`task_process.py` | 建议保留 |
| F19 | cw_plus 投资策略优先 | 扩展 | `cw_plus/CurrencyWars.py`、`policy.py` | 按需 |
| F20 | cw_plus 装备节点与淘金客 | 扩展 | `equipment_policy.py`、`economy.py` | 按需 |
| F21 | cw_plus 多语言与配置文案 | 扩展 | `__init__.py`、`locales/*` | 按需 |
| F22 | BWIKI/米游社数据脚本 | 工具 | `scripts/currency_war_*.py` | 可丢弃 |
| F23 | 攻略 JSON 数据（18 份） | 数据 | `tasks/currency_wars/strategies/` | 直接拷贝 |
| F24 | 本地测试集（6 个） | 测试 | `tests/test_currency_wars_*` 等 | 直接拷贝 |
| F25 | 遗留模板 `equipment_recommend.png` | 资源 | `resources/img/currency_wars/` | 可删 |
| F26 | 攻略目录快捷打开 | 前端 | `TaskPageViewModel.cs`、`CosmicStrife.axaml`、`Resources.*` | 体验 |
| F27 | 纯冲级阶段升级后仍买人 + 刷新一次 | 后端 | `CurrencyWars.py` | 修复类 |
| F28 | 攻略 `on_off_field` 前后台通用角色 | 后端 + 数据 | `CurrencyWars.py`、`strategies/*.json` | 核心（上游无此方法） |
| F29 | 场满时出售备战席非攻略角色 | 后端 | `CurrencyWars.py` | 修复类 |
| F30 | 非攻略角色不自动上场（仅未满员时最后补空位） | 后端 | `CurrencyWars.py` | 修复类 |
| F31 | 同名角色不互相替换（不读备战席星级） | 后端 | `CurrencyWars.py` | 修复类 |
| F32 | 备战席扫描清空合成/出售后的幽灵槽位 | 后端 | `CurrencyWars.py` | 修复类 |
| F33 | 通用角色按优先级替换更低优先级的通用角色 | 后端 + 数据 | `CurrencyWars.py`、`strategies/*.json` | 行为变更 |
| F34 | `ThreadStoppedError` 按正常停止处理 | 后端 | `CurrencyWars.py` | 修复类 |
| F35 | 场上除首位攻略角色外星级达标后不再刷新商店 | 后端 | `CurrencyWars.py` | 优化类 |

---

## 3. 功能清单

### F01 攻略推荐的投资环境 / 策略 / 伙伴自动注入

**目的**：选哪份攻略，就按该攻略 JSON 的 `recommend_environments` / `recommend_invest_strategies` /
`recommend_encounter_partners` 带入配置，且**不强制刷开局**（只影响三选一优先挑选）。

**策略 JSON 字段**

```json
{
  "recommend_environments": ["?联席决策", "?成功经验"],
  "recommend_invest_strategies": "固定理财+;高端人才投资;定期福利",
  "recommend_encounter_partners": "砂金 叽米"
}
```

- `recommend_environments`：数组或字符串；`?` 前缀表示软优先
- `recommend_invest_strategies`：分号分隔，越靠左优先级越高
- `recommend_encounter_partners`：空格分隔，`?` 软优先

**后端实现**

1. `CurrencyWars.load_strategy()`
   - 读取上述三个字段，存到 `self.recommend_environments`、`self.recommend_invest_strategies`、
     `self.recommend_encounter_partners`
   - 用 `_parse_recommendations(value, separator)` 拆分：支持字符串/数组、去空白、去重、保留 `?`
   - 用 `_environment_matchers()` 构造环境匹配器
2. `RerollStart.apply_strategy_env_recommendations()`
   - 前端已显式配置（`wanted_invest_env` / `optional_invest_env` 非空）→ 优先前端
   - 但若配置内容与攻略推荐**完全一致**（`_configured_env_names()` 比较），说明是旧前端自动带入，
     降级为软优先：`set_invest_env("?名1 ?名2 ...")`
   - 完全没配置 → 直接用推荐（软优先）
3. `RerollStart.apply_strategy_recommendations(configured)`
   - 用 `build_priority_matcher()` 合并推荐表（过滤清场卡）
   - 已配置且与推荐一致 → 清空 `wanted_invest_strategies`，只留 `recommended_strategy_matcher`（软优先）
   - 已配置且不同 → 保留显式配置（必选/软优先按配置）
   - 未配置 → 只设 `recommended_strategy_matcher`
4. `RerollStart.apply_strategy_partner_recommendations()`
   - 未配置奇遇伙伴时，`set_encounter_partner(recommended)`
5. `CosmicStrifeTask.run()` 在 `set_invest_env` / `set_invest_strategy` / `set_encounter_partner`
   **之后**依次调用上述三个方法（顺序不能乱：先设显式配置，再让推荐兜底）

**前端实现**：见 F14。

**验收**

- 选一份带 `recommend_*` 的攻略，切换后输入框立即变成该攻略的推荐值
- 手改过输入框后，切换攻略仍会覆盖（`force: true`）
- 重启界面（攻略来自缓存、不触发刷新）时，旧版残留值会被对齐到当前攻略

**对应测试**：`tests/test_currency_wars_invest_strategy.py`

---

### F02 `?` 软优先与 `|` 同阶段候选语法

**目的**：把「必须刷到否则重开」和「优先挑、刷不到就算」区分开；同一阶段支持多个候选。

**语法**

| 写法 | 含义 |
|---|---|
| `策略A` | 阶段必选，刷不到按兜底继续（F03 后不再重开） |
| `?策略A` | 软优先，只影响三选一挑选 |
| `策略A\|策略B` | 同阶段候选，命中任意一张即可，越靠左越优先 |
| `?A\|?B` | 整个阶段软优先（所有候选都带 `?` 时） |
| `A;B` | 分号分阶段：阶段 1 要 A，阶段 2 要 B |
| `;B` | 阶段 1 无要求，阶段 2 要 B |

**实现要点**

1. `RerollStart.set_invest_strategy()`
   - 按 `;` / `；` 切阶段，末尾空阶段 `pop()` 掉
   - 用 `[|｜]` 拆候选，判断 `soft = 所有候选都以 ?/？ 开头`
   - `re.sub(r"(^|[|｜])\s*[?？]", r"\1", stage)` 去掉前缀问号，避免进入卡名匹配
   - 每个候选都过一遍 `investment_risk()`，`== 2`（清空/替换阵容）只告警不删除（显式配置尊重用户）
   - `soft` → 只设 `recommended_strategy_matcher`，不设 `wanted_invest_strategies`
   - 非 soft → 设 `wanted_invest_strategies`，同时把 `PriorityMatcher` 留给开局后的三选一
2. `RerollStart.set_invest_env()` / `CurrencyWars.set_invest_env()`
   - 空格分隔；`?` 前缀进 `optional_invest_env`，无前缀进 `wanted_invest_env`
3. `invest_cards.PriorityMatcher`
   - `SEPARATOR = [|｜]`；`priority(text)` 返回命中的候选下标（越小越优先），未命中 `None`
   - 匹配时去掉卡名末尾的 `!！?？`（OCR 常漏叹号）
4. `invest_cards.build_priority_matcher(names)`
   - 逐张判定 `investment_risk`，`== 2` 的从候选中剔除并告警（推荐表可自动过滤）
   - 全被剔除时返回 `None`

**验收**

- `?A|?B` 不触发重开，只在三选一时优先选 A 再 B
- `A|B` 命中任意一张算满足
- 清场卡即使写进推荐表也不会被选中

**对应测试**：`test_currency_wars_invest_strategy.py`（软优先 / 降级 / 候选优先级）

---

### F03 刷到理想开局后打完整局，并按配置次数打满

**目的**：上游 `RerollStart` 的目标是「刷到就停」。本地改为「刷到后按攻略把这一局打完」，
并且**按配置的 `runtimes` 打满**——每一局进入时都重新判定开局条件，打完一局继续下一局。

> 早期版本只做到「打完一局就结束」，导致 `runtimes = 99` 实际只跑一局。
> 现在的口径：`runtimes` = 进入货币战争的次数；刷开局不达标而重开也计入一次。

**上游行为（需要知道差异点）**

- `handle_game_entered()` 达标后 `is_running = False`
- `handle_invest_strategy()` 里必选策略没刷到 → `default_invest_strategy_handler()` 直接
  `abort_and_return()` 重开
- `handle_ending()` 是空实现（刷开局不结算）
- `should_continue_next_round()` 不存在

**本地行为**

| 位置 | 本地实现 |
|---|---|
| `__init__` | 新增 `self.opening_satisfied = False` |
| `_mark_opening_satisfied()` | 置位并记录日志「转为按攻略继续对局」 |
| `handle_game_entered()` | 达标后不停止，`_mark_opening_satisfied()` 并返回 `True` 继续 |
| `handle_invest_strategy()` | 已达标 → `_pick_recommended_strategy()` 优先；未命中走 `super()` 安全选卡，**不重开** |
| `_select_invest_strategy()` | 上游「识别→刷新→命中选中」逻辑抽成方法，保留 3 次刷新 |
| `_continue_with_default_strategy()` | 未刷到要求时的统一出口：记录原因、按收藏/中间卡继续 |
| `_record_fallback_strategy()` | 兜底选卡后记录实际选中的卡名（邮件摘要用） |
| `handle_ending()` | `opening_satisfied` 为 False 时保持原样（不结算）；True 时 `super().handle_ending()` |
| `should_continue_next_round()` | `return True`（打完一局继续下一局，直到次数用完） |
| `run()` | 开跑前把 `wanted_invest_strategies` 存进 `_opening_strategy_snapshot`，供每局重置还原 |
| `on_round_start()` | 第 2 局起调用 `_reset_opening_state()`：清 `opening_satisfied` / `reroll` / `invest_strategy_stage` / 环境与伙伴达标标志，并还原策略要求 |

**基类配套改动**（`CurrencyWars.py`，仅两处，合并时注意保留）

- 新增空钩子 `on_round_start(index)`，在 `_run()` 每局 `logger.info("第 N 次进入...")` 之后、
  `_game_started_at` 之前调用。
- 钩子必须放在 `start_game()` **之前**：刷开局的 `handle_game_entered()` 会读取本局在进入流程里
  采集的 `invest_env_satisfied` / `encounter_partner_satisfied`，放在那里会把刚采集的状态清掉。

**注意**

- `handle_game_entered()` 重写了上游且**不调用 `super()`**，因此刷开局模式下整局不会粘贴攻略码。
  这是上游原有行为；如果希望开局达成后补一次 `super().handle_game_entered()`，需要单独确认，
  不要默认加（会改变战斗前流程）。

**每局重置的另一个收益**：`invest_strategy_stage` 不再跨局累加。
旧实现刷开局重开后阶段号继续保留，第二局可能直接从阶段 2 开始判定，漏掉阶段 1 的要求。

**对应测试**：`test_currency_wars_invest_strategy.py`、`test_currency_wars_ending_parity.py`、
`test_currency_wars_reroll_rounds.py`（每局重新刷 + 打满次数）

---

### F04 投资策略卡危害判断与安全兜底

**目的**：货币战争的投资策略里有三类卡——安全卡、会清空/替换阵容的卡（risk=2）、会大幅换人的卡（risk=1）。
自动选择必须优先安全卡，收藏卡只在自身安全时沿用。

**`tasks/currency_wars/shared_constants.py`（本地新增，主任务与 cw_plus 共用）**

```python
EQUIPMENT_ROUNDS = frozenset({(1, 4), (1, 9), (2, 4), (2, 7), (3, 4), (3, 7)})
INVEST_CARD_CENTERS = ((0.27, 0.30), (0.50, 0.30), (0.73, 0.30))
INVEST_CARDS_ROI = (0.05, 0.10, 0.95, 0.62)
INVEST_STRATEGY_REFRESH_TIMES = 3
INVEST_COLUMN_ORDER = (1, 0, 2)          # 中、左、右
```

- `FIELD_REPLACING_INVESTMENTS`：清空阵容的卡（risk=2）
- `ROSTER_CHURN_INVESTMENTS`：大幅换人的卡（risk=1）
- `investment_risk(text)`：2 / 1 / 0
- `invest_column_of(center_x, width)`：按 x 坐标判断列
- `least_harmful_invest_column(titles)`：全都不安全时选危害最低的一列

**`tasks/currency_wars/invest_cards.py`（本地新增）**

| 函数 | 作用 |
|---|---|
| `PriorityMatcher` / `build_priority_matcher` | 推荐表匹配（见 F02） |
| `pick_recommended_column` | 按推荐表挑列，跳过 risk>=2 |
| `refresh_unmatched_invest_card` | 刷新未命中的卡，优先刷危害最高的一张 |
| `read_invest_cards` | OCR 三张卡，返回 `(titles, boxes, risk_by_column)` |
| `select_invest_column` | 安全卡优先；收藏卡仅自身安全时沿用；否则中间卡 |
| `refresh_blocked_invest_card` | 三张都危险时刷新危害最高的一张，兜底卡不动 |

**主任务接入**

- `CurrencyWars._read_invest_cards()` → `read_invest_cards(self.operator)`
- `_select_invest_strategy_card()` → `select_invest_column(...)`
- `_refresh_invest_card()` → `refresh_blocked_invest_card(...)`
- `_try_select_recommended_invest_card()`：最多 `INVEST_STRATEGY_REFRESH_TIMES + 1` 轮
  「识别 → 推荐命中就点 → 否则刷新一张」
- `handle_invest_strategy()`：推荐优先，未命中走安全度兜底，**兜底路径也要 `_record_invest_strategy`**

**对应测试**：`test_currency_wars_invest_strategy.py`

---

### F05 投资环境按攻略推荐挑选

**目的**：投资环境（三选一）优先选攻略推荐，其次收藏/中间。

**常量**

```python
INVEST_ENV_OCR_FROM_X = 0.122
INVEST_ENV_OCR_FROM_Y = 0.333
INVEST_ENV_OCR_TO_X   = 0.885
INVEST_ENV_OCR_TO_Y   = 0.380
INVEST_ENV_CLICK_Y    = 0.27    # 环境卡片的点击高度
```

**流程（`CurrencyWars.handle_invest_environment`）**

1. `_try_select_recommended_environment()`
   - OCR 三个环境名 → `_read_invest_environment_names()`
   - 用 `_environment_matchers()`：有显式配置就用显式（必选 + 软优先），没有显式才用攻略推荐
   - 命中 → 点 `(0.25 * (index + 1), INVEST_ENV_CLICK_Y)` → 确认
   - 未命中 → 刷新一次（`CWIMG.INVEST_ENV_REFRESH`），仍未命中返回 False
2. 失败后 `_select_default_invest_environment()`：收藏环境，否则点中间；再确认
3. 选中后 `_record_invest_environment(name)` 记录到本局摘要

**`RerollStart.handle_invest_environment`**

- 无显式要求 → `super()`（走上面的推荐流程）
- 有显式要求 → 循环 2 次识别；命中即选；软优先环境刷不到 → `_select_default_invest_environment()`
- 必选环境刷不到且无刷新 → `self.reroll = True`（保持上游的「重开」语义）

**对应测试**：`test_currency_wars_invest_strategy.py`

---

### F06 3-7 最终关前停止并邮件汇报

**目的**：可选地在第三位面最后一个关卡（3-7 首领）备战阶段停止任务，把游戏留在备战界面，
并邮件汇报本局已选的投资环境与投资策略，便于人工接手。

**开关（本地新增配置项，默认关闭）**

| 层 | 名称 |
|---|---|
| JSON 配置 | `CosmicStrife.currencyWars.stopBeforeFinalStage`（bool，缺省 `false`） |
| C# 模型 | `CosmicStrifeConfig.IsCurrencyWarsStopBeforeFinalStage`（`TasksConfig.cs`） |
| Python 模型 | `config.CosmicStrife.isCurrencyWarsStopBeforeFinalStage`（`npm run modelgen` 生成） |
| 任务属性 | `CurrencyWars.stop_before_final_stage_enabled`（`__init__` 默认 `False`） |
| 前端 | 货币战争主面板（积分奖励下方）的「最终关卡前停止任务」CheckBox（原为「高级设置」Expander 里的 ToggleSwitch） |

> 早期版本是模块级常量 `STOP_BEFORE_FINAL_STAGE = True`（硬编码开启、必须改代码）。
> 现在常量已删除，改由配置控制，默认 `false`：**不开启就会自动打完 3-7**。

**常量**

```python
FINAL_STAGE_ROUND = (3, 7)
```

**实现**

1. `_read_preparation_round()`：OCR 左上角「备战阶段 X-Y」
   - ROI 1：`(0.105, 0.02, 0.18, 0.135)`
   - ROI 2：`(0.205, 0.02, 0.285, 0.105)`
   - `re.search(r"([1-9])-([1-9])")`
2. `_should_stop_before_final_stage(round)`：`stop_before_final_stage_enabled` 且未停止过且 `== FINAL_STAGE_ROUND`
3. `stop_before_final_stage(round)`
   - `stopped_before_final_stage = True`、`is_running = False`
   - `_invest_summary()` 拼投资环境/策略（含「有 N 次没刷到候选策略」备注）
   - `_send_stop_mail(message)`（受邮件开关控制）
   - 置位 `operator.stop_event`，任务队列不再执行后续任务
4. `game_loop` 两处检查：循环开始前（继续存档）与每轮结束后
5. `_run()` 结尾：`stopped_before_final_stage` 时跳过 `handle_ending()`，返回 `not _is_stop_requested()`
6. `CosmicStrifeTask.run()`：常规与刷开局两条分支都把配置赋给
   `cw_task/rs_task.stop_before_final_stage_enabled`
7. `game_loop()` 在 `shopping()` 前读取下一关卡：若开启停止且为 3-7，则调用
   `shopping(spend_all=True)`——跳过 `min_coins` 保留线，金币不足 4 才停，尽量把金币
   花完后再停止任务并汇报；从存档继续直接落在 3-7 时在循环前停止，不经过购物。
   默认（未开启停止）仍按 `min_coins` 保留金币。
8. `_run()` 单独捕获 `ThreadStoppedError`：人工停止/停止事件置位是协作停止信号，不再走
   `except Exception`（不记 ERROR、不发「货币战争任务异常」邮件），返回
   `not _is_stop_requested()` 按「已停止」处理（见 F34）。

**对应测试**：`test_currency_wars_pause.py`（含默认关闭用例）

---

### F07 无人值守看门狗（四类告警）

**目的**：长时间挂机时，异常/卡住/同一关卡反复/单局过久都能收到邮件，而不是静默卡死。

**常量**

```python
WATCHDOG_INTERVAL_SECONDS = 30     # 检查间隔
STALL_ALERT_SECONDS = 900          # 15 分钟无推进
SAME_ROUND_ALERT_SECONDS = 1200    # 同一备战关卡 20 分钟
GAME_LONG_ALERT_SECONDS = 3600     # 单局 60 分钟
```

**实现**

| 符号 | 作用 |
|---|---|
| `run()` | `_start_health_monitor()` → `_run()` → `finally _stop_health_monitor()` |
| `_start_health_monitor` | 启动 daemon 线程，`_watchdog_stop` 事件控制 |
| `_health_monitor_loop` | 每 30 秒 `_check_health()`，自身异常只 debug |
| `_mark_progress(note)` | 刷新 `_last_progress_at` / `_progress_note` |
| `_note_round(round)` | 记录 `_current_round` / `_round_since`，换关重置告警位 |
| `_check_health` | 三类阈值判断，各只告警一次（`_stall_alerted` / `_same_round_alerted` / `_long_game_alerted`） |
| `_notify_exception(e)` | 任务异常时发邮件，带阶段、投资摘要、最近 8 层栈 |
| `_send_health_alert` | 统一出口：日志 + `send_alert_email(async_send=True)`，失败不影响任务 |
| `_is_stop_requested` | 判断 `operator.stop_event` |

**接入点**：`game_loop` 每轮开头 `_mark_progress()`；每轮结束 `_note_round()`；
`_run()` 每局开始重置 `_game_started_at` / `_long_game_alerted`。

**对应测试**：`tests/test_alert_and_watchdog.py`（本地新增）

---

### F08 「挑战失败」界面识别

**目的**：小队生命值归零后，游戏显示「挑战失败」+「下一步」，按钮比普通结算晚；
固定模板容易错过，导致 `stage_transition` 超时抛 `RuntimeError`，整局任务失败。

**实现**

```python
DEFEAT_OCR_FROM_X = 0.28
DEFEAT_OCR_FROM_Y = 0.14
DEFEAT_OCR_TO_X   = 0.72
DEFEAT_OCR_TO_Y   = 0.38
STAGE_STATE_TIMEOUT = 40     # 本地从 15 秒放宽到 40 秒
```

- `_handle_defeat_screen()`：
  - OCR 上述区域
  - 命中条件：`"挑战失败" in text`，或 `("对局评价" in text and 小队生命值为 0)`
  - **必须带生命值 0**，否则正常通关的「对局评价」会被误判
  - 命中 → `handle_game_over(None)` 走完返回主界面流程
- 调用点：
  - `stage_transition()` 状态检测超时后**第一顺位**先尝试，命中就直接结束本局
  - 只有未命中时才继续走上游 beta.5 新增的事件兜底 / 点商店 / 重试上限
  - `wait_any_img` 超时分支同样先尝试

**对应测试**：`test_currency_wars_defeat_recovery.py`（本地新增）

---

### F09 启动时战斗等待 / 继续进度

**目的**：任务启动时游戏可能正停在战斗结算或「继续进度」界面，直接找备战界面会失败。

**实现**

- `BATTLE_WAIT_TIMEOUT = 600`
- `_wait_battle_finish()`：轮询战斗结束/继续按钮，最多 10 分钟
- `_continue_after_battle()`：点继续 → 处理关卡切换 → 商店 → 回到正常循环
- `_initialize_game()`：新对局重置所有角色 `equip_count`；`is_continue` 时先 `refresh_character()`
- `game_loop` 开头先读一次备战关卡（`first_round`），可在继续存档时立刻判断 3-7 停止

**对应测试**：`test_currency_wars_ending_parity.py`、`test_currency_wars_equipment_and_guard.py`

---

### F10 商店按槽位下标购买

**目的**：OCR 结果的下标 ≠ 商店槽位下标（价格框、未知角色、被切分的文本框都会占位），
按下标点击会买到相邻角色。

**实现**

- `_store_slot_index(box, scan_region, store_area, window_width)`
  - 取 OCR 框中心 x
  - 相对裁剪区域换算为窗口比例：`from_x + center / crop_width * (to_x - from_x)`
  - 找 `store_area` 中 x 最近的槽位
- `scan_characters_in_store()` 用槽位下标写回角色列表
- `purchase_target_character()` 用同一映射点击

**对应测试**：`test_cw_shopping_ocr.py`（本地新增）

---

### F11 金币 / 人口识别兜底

**实现**

- `get_coins() -> int | None`：两次 OCR，`re.search(r"\d+")`；失败返回 `None`，
  **不能当 0**（否则购物逻辑会以为没钱）
- `get_population() -> (current, capacity) | None`
  - `POPULATION_AREA = {"from_x": 0.44, "from_y": 0.19, "to_x": 0.57, "to_y": 0.29}`
  - 优先匹配 `(\d{1,2})[/／](\d{1,2})`
  - 斜杠丢失时 `_split_population_digits()` 按位数还原（`717` → 7/7；`107` → 10/7）
  - 合法范围：`1 <= capacity <= 12`、`0 <= current <= 2*capacity`，否则 `None`
- `ensure_population_allows_battle()`：读数不可用时不阻塞；超限时撤人

**对应测试**：`test_currency_wars_equipment_and_guard.py`（人口/装备相关）

---

### F12 角色扫描与装备计数

**实现**

- `models/Character` 新增 `equip_count: int = 0`，`reset()` 归零
- `_looks_like_character_name(name)`：未打开面板时可能读到道具数量「1」，
  过滤掉「无汉字且不是已收录角色」的文本，避免产生幽灵角色
- `ocr_fragments` / `ocr_name`：逐行拼接，过滤数字噪声
- **扫描只刷新属性，不重建成员**（`_get_character_in_area(..., rebuild=False)`）：
  出场角色的成员集合只由 `swap_character_between_areas()`（上下角色）改变，缓存是权威的；
  某个槽位读不到时保留原值，只有 `rebuild=True` 才允许写成空位。
  整区一个都没读到时，即便 `rebuild=True` 也按扫描失败恢复快照（见坑 #19）。
- **备战席扫描传 `rebuild=True`**（`get_in_hand_area(force=True, rebuild=True)`）：
  备战席会在合成升星、出售、对换后合法腾空，不清理会留下幽灵槽位（见 F32）；
  整片备战席读不到时恢复快照，避免弹窗遮挡清空。
- **重建时机**（`_should_rebuild_character_cache()`）：进局首次读到备战关卡、
  以及每个位面的第一关（`x-1`，即刚打完上个位面 boss）。其余时候
  `refresh_character()` 每 2 轮只刷新星级/装备。
- `_sync_off_field_area()`：矩形检测 + 中心距离 < 100 去重（沿用上游 v2.25.2）
- 装备穿戴点：`(0.77, 0.75)`「装备推荐」→ `locate_any([EQUIP, SYNTHESIS])` → 点一次
- 关闭面板：`(0.3, 0.5)`（上游 e4b4eae 后的坐标）
- `characters.py`：`Aeon_Aha = Character('星神★阿哈', 4, ...)`（按商店最常见的 4 费基础卡登记）

**注意**：`resources/img/currency_wars/equipment_recommend.png` 是主任务旧实现的遗留文件，
主任务已改为固定坐标，不再引用；`cw_plus` 用的是扩展自己的 `cw_plus/resources/` 下的同名文件。

**对应测试**：`test_currency_wars_equipment_and_guard.py`、`test_currency_wars_character_cache.py`

---

### F13 分发层参数与攻略注入

**`tasks/CosmicStrifeTask.py`**

```python
rs_task = RerollStart(operator=self.operator, runtimes=runtimes)
# 上游构造签名没有 isPointRewardsEnabled，用属性赋值，避免合并后 TypeError
rs_task.isPointRewardsEnabled = self.config.CosmicStrife.isCurrencyWarsPointRewardsEnabled
...
rs_task.set_invest_env(...)
rs_task.set_invest_strategy(...)
rs_task.apply_strategy_env_recommendations()
rs_task.apply_strategy_recommendations(self.config.CosmicStrife.currencyWarsRerollInvestStrategies)
rs_task.apply_strategy_partner_recommendations()
```

**注意**

- 不要再给 `RerollStart.__init__` 传 `isPointRewardsEnabled=`（上游没有这个参数，
  本地曾因此报 `unexpected keyword argument`）
- `RerollStart.__init__` 保留可选参数只为向后兼容，调用方不要依赖

**对应测试**：`test_currency_wars_ending_parity.py`

---

### F14 前端攻略切换联动 + 快照字段

**目的**：选哪份攻略，两个输入框就用该攻略的推荐值；同时不能覆盖用户手改的内容。

**`SRAFrontend/SRAFrontend/Models/Strategy.cs`**

```csharp
[JsonPropertyName("recommend_environments")]
public List<string> RecommendEnvironments { get; set; } = new();

[JsonPropertyName("recommend_invest_strategies")]
public string RecommendInvestStrategies { get; set; } = "";
```

**`SRAFrontend/SRAFrontend/Models/TasksConfig.cs`（`CosmicStrifeConfig`）**

```csharp
[ObservableProperty]
[property: JsonPropertyName("currencyWars.reroll.investEnvironmentsAuto")]
private string _currencyWarsRerollInvestEnvironmentsAuto = "";

[ObservableProperty]
[property: JsonPropertyName("currencyWars.reroll.investStrategiesAuto")]
private string _currencyWarsRerollInvestStrategiesAuto = "";
```

> 加完必须 `npm run modelgen`，否则 `SRACore/models/tasks_config.py` 缺字段。
> 因为模型 `extra="allow"` 不会报错，但后端写回配置时会丢掉这两个键。

**`TaskPageViewModel.cs`**

| 成员 | 作用 |
|---|---|
| `_suppressStrategySelectionSync` | 列表 Clear/Add 期间屏蔽 ComboBox 把临时选中项（-1/0）写回配置 |
| `CurrencyWarsStrategyIndex` setter | 值非法/未变化直接返回；切换后 `ApplyStrategyRecommendations(force: true)` |
| `ApplyStrategyRecommendations(bool force)` | 读当前攻略；环境用空格拼接，策略用 `BuildInvestStrategyText(..., soft: true)`；`force` 或「当前值 == Auto 快照」时覆盖，并同步 Auto |
| `BuildInvestStrategyText(recommend, soft)` | 分号/换行拆分 → 去 `?` → 去空格 → 去重 → 用 `\|` 连接；`soft` 时每项加 `?` |
| `SelectedStrategyInvestHint` | 有推荐时显示「已带入」提示，否则显示纯语法提示 |
| `RefreshStrategies()` | 记录旧 `FileName`/索引 → 屏蔽写回 → 重建 → 按 `FileName` 恢复（找不到退回索引）→ 恢复后按「换了另一份攻略」决定 force → `OnPropertyChanged(nameof(CurrencyWarsStrategyIndex))` |
| 构造函数 | `Cache.Strategies.Count > 0` 时补一次 `ApplyStrategyRecommendations(force: false)`（攻略来自 cache，不走刷新） |

**判定「手改过」的规则**：`Auto` 为空（旧版本）或 `当前值 == Auto` → 视为未手改。

**对应测试**：`tests/localization/ViewRenderingTests.cs`（编译期），人工验证切换攻略行为

---

### F15 投资策略输入提示与本地化

**`CosmicStrife.axaml`（刷开局「投资策略」行）**

```xml
<TextBlock VerticalAlignment="Center" Foreground="Gray" TextWrapping="Wrap" MaxWidth="300"
           Text="{Binding SelectedStrategyInvestHint}" />
```

**资源键（三个 resx + Designer.cs 各一份）**

- `CurrencyWarsInvestStrategyHintPlain`：`分号分阶段，| 分隔同阶段候选，? 前缀仅优先挑选`
- `CurrencyWarsInvestStrategyHintRecommended`：`已按当前攻略推荐带入；? 前缀表示优先挑选、不强制刷开局`
- `CurrencyWarsStrategyExamplePlaceholder` 文案改为新语法示例（`?A|?B`）

**术语表（`SRACore/localization/terms.*.json`）**

- `currencyWars.reroll.investEnvironmentsAuto`
- `currencyWars.reroll.investStrategiesAuto`

中文由 `npm run modelgen` 生成；英/俄需手工补同键翻译（参考其它 `currencyWars.*` 条目）。

**对应测试**：`scripts/i18n_check.py`（三语条数一致）

---

### F16 首页 / 主窗口精简

**目的**：去掉首页背景图、侧边栏图标与启动时的更新检查（减少启动请求与内存占用）。

| 文件 | 改动 |
|---|---|
| `ViewModels/HomePageViewModel.cs` | 删除 `BackgroundImage` / `IsLoadingImage` / `UpdateBackgroundImageAsync` / `ImageOpacity`，构造函数去掉 `AppService` |
| `Views/HomePageView.axaml(.cs)` | 删除背景图 Image 与相关绑定/事件 |
| `ViewModels/MainWindowViewModel.cs` | 启动流程删除 `CheckForUpdatesAsync()` |
| `Views/MainWindow.axaml` | 删除 `AppIcon` 样式与 80×80 图标，问候语加 `Margin="0,10,0,30"` |

这些是纯 UI/启动行为，重建时可直接丢弃；若要恢复，`git checkout <old-commit> -- <file>`。

---

### F17 启动健壮性

**`main.py`**

- 启动早期（日志系统初始化前）异常兜底：把 `cwd`、`argv`、traceback 追加到
  `log/bootstrap_error.log`，stderr 打印提示，退出码 1
- `except SystemExit: raise` 不吞正常退出

**`SRACore/__main__.py`**

- `--inline`（由前端托管）且非管理员时**不再 `restart_as_admin()`**：
  另起 `wt.exe`/`runas` 会让前端监控的进程立即退出，界面收不到响应
- 改为打印警告（stderr）+ `logger.warning`，以非管理员继续运行
- 非 `--inline` 保持上游的自提权行为

**`tasks/StartGameTask.py`**

- `_resolve_game_path()`：任务内路径为空时回退到全局设置（`General.gamePaths[index]`），
  避免「未设置游戏启动路径」直接把整轮任务打挂；两者都空才报错，并提示去「使用全局设置」
  或手动填写 `StarRail.exe` 路径

**`启动SRA.bat` / `scripts/start_sra.ps1`（本地新增）**

- 批处理请求管理员权限后启动 `start_sra.ps1`；脚本负责找 venv/启动后端（打包场景可删）

---

### F18 邮件通知补强

**`SRACore/notification/alerts.py`（新增）**

```python
def send_alert_email(settings, title, message, *, result="timeout",
                     dedup_key=None, dedup_seconds=600, async_send=False) -> bool
def reset_throttle(key: str | None = None) -> None
```

- `_should_send(key, ttl)`：内存节流，同一 `dedup_key` 在 TTL 内只发一次
- `_is_mail_enabled` / `_is_mail_configured`：开关 + SMTP 配置双重校验
- `async_send=True`：后台 daemon 线程发送，不阻塞任务
- 任务失败（`TaskManager._notify_task_failure`）与看门狗（F07）共用

**`SRACore/notification/channels/email.py`**

- `EmailChannel.send()` 开头再判一次 `isEmailEnabled`（最后一道保险）
- `_open_smtp_connection(server, port)`：465 → `SMTP_SSL`；其它端口 → `SMTP` + `starttls()`，
  不支持 STARTTLS 时退回明文（内网 SMTP）

**`SRACore/thread/task_process.py`**

- 任务返回 False / 抛异常时调用 `_notify_task_failure(task, error)`：
  标题「任务失败/任务异常」，正文带时间与重试说明，节流 key `task-failure|任务名|错误前 60 字`，10 分钟

**对应测试**：`tests/test_alert_and_watchdog.py`

---

### F19 cw_plus 投资策略优先

**目的**：扩展（`extensions/currency_wars_plus`）支持 `investment_priority` 配置，
优先挑选指定投资策略，未配置时用攻略的 `recommend_invest_strategies`。

**实现**

- `__init__.py` 配置模型新增：

```python
investment_priority: str = Field(default="", alias="投资策略优先",
    description="可选；用分号分隔投资策略名称，越靠前越优先。留空时使用攻略里的 recommend_invest_strategies。")
```

- `set_investment_priority(value)` 存到 `self._investment_priorities`（只读 tuple）
- `policy.parse_investment_priority(value)`：字符串按 `[;；\n]` 拆，数组逐项展开，
  去空白、去重；非法类型抛 `ValueError`
- `CurrencyWars` 新增：`_investment_priorities`、`_read_invest_cards`、`_pick_invest_target`、
  `_select_invest_strategy_card`、`_refresh_invest_card`、`_least_harmful_invest_column`、
  `_on_invest_ocr_failure`，`handle_invest_strategy` 改为「推荐优先 → 安全度兜底」
- `load_strategy()` / `unload_strategy()` 同步读取/清空

**对应测试**：无专门单测，靠扩展自身回放脚本（`tests/cw_reliability_replay.py`）

---

### F20 cw_plus 装备节点与淘金客

**实现**

- `equipment_policy.py`
  - `from tasks.currency_wars.shared_constants import EQUIPMENT_ROUNDS`
  - `is_equipment_round(round_label)`：仅当备战关卡号可确认时判定，未知不当作装备节点
- `CurrencyWars._equipment_due()`
  - 能读到备战关卡 → 只在该位面第 4 个 / 最后一个节点处理
  - 读不到 → 按 `equipment_interval_battles` 兜底，避免整局不检查
- `economy.py` 淘金客（`gold_digger`）
  - 刷新商店即可获得经验，优先用刷新代替购买经验
  - 金币下限取 `max(reserve_gold, gold_digger_min_coins)`
  - 非法 `roll_cost` 返回 `recover`，不冒进
- `population_vision.read_population_frame()`：补 `tokens = ()` 初始化，
  避免「补取外围像素」分支引用未定义变量

**注意**：本地 `_equipment_due` 没有引用上游的 `_equipment_others_available()`（本仓库没有该方法）。
重建时如果采用上游 `_equipment_due`，两套逻辑二选一，不要混用。

---

### F21 cw_plus 多语言与配置文案

**`__init__.py`**

- `Field(description=...)` 的引号统一为双引号（JSON Schema 输出稳定）
- `difficulty` 去掉硬编码 `x-enum-labels`：标签由 `SRACore.extension.locales` 按当前语言注入，
  硬编码会挡住多语言
- 攻略说明文案：「新增 JSON 后点击**扫描攻略文件夹**」

**`locales/{zh-CN,en-US,ru-RU}.json`**

- 同步新增/调整字段说明（`investment_priority`、攻略扫描文案）
- 键名规则：schema 字段键名（有 `alias` 用 alias）

---

### F22 BWIKI / 米游社数据脚本

| 脚本 | 作用 |
|---|---|
| `scripts/currency_war_wiki.py` | 抓角色一览，解析标签/站位/羁绊/费用，生成 `data/currency_war_characters.*` |
| `scripts/currency_war_env.py` | 抓投资环境一览（SMW `action=ask`），生成 `data/currency_war_environments.*` |
| `scripts/currency_war_invest.py` | 抓投资策略一览，生成 `data/currency_war_investments.*` |
| `scripts/currency_war_season.py` | 抓赛季页，生成 `data/currency_war_season_s2.*` |
| `scripts/currency_war_lineup.py` | 抓米游社 lineup，生成 `strategies/{title}.json` |

这些是离线资料生成器，运行时不依赖；重建时可直接拷贝脚本与 `data/*`，或重新抓取。

---

### F23 攻略 JSON 数据（18 份）

**`tasks/currency_wars/strategies/`**

- 保留上游 `template.json`
- 删除上游 `template2.json` / `template3.json`（旧格式，本地不再使用）
- 新增 17 份实战攻略：
  - `SRAstrategy_【7奇兽花园4连击】奇美拉出击！`（米游社抓取）
  - `成就12团队规模`、`成就S2仙舟舰队6`、`成就S2击破6`、`成就S2奇兽花园7反击4`、
    `成就S2守护羁绊`、`成就S2小小巨人5守护3`、`成就S2少女乐队4`、`成就S2幻月游戏7星核猎手5`、
    `成就S2开拓银轨6能量4`、`成就S2持继续伤害7`、`成就S2星间旅人6治疗6`、`成就S2欢愉6`、
    `成就S2群攻6千星商会4`、`成就S2连击6云上五骁5`、`成就S2追击7`、`成就S2黄金大饭店4召唤4`

**数据要点**

- `on_field` 的字典顺序 = 前台优先级（`priority = 99 - i`）
- `off_field` 同理
- `recommend_environments` / `recommend_invest_strategies` 见 F01
- 守护羁绊类攻略必须带至少一个输出角色（例如 `飞霄`），不能全是护盾/治疗；
  这是数据层修正，不要写运行时代码校验

**直接拷贝命令**

```bash
git checkout <old-commit> -- tasks/currency_wars/strategies/
rm -f tasks/currency_wars/strategies/template2.json tasks/currency_wars/strategies/template3.json
```

---

### F24 本地测试集

| 文件 | 覆盖 |
|---|---|
| `tests/test_currency_wars_invest_strategy.py` | 软优先、候选表、推荐环境/卡、降级 |
| `tests/test_currency_wars_equipment_and_guard.py` | 装备穿戴、人口兜底、角色扫描 |
| `tests/test_currency_wars_defeat_recovery.py` | 挑战失败识别、超时兜底 |
| `tests/test_currency_wars_ending_parity.py` | 两种模式参数传递、结算一致性 |
| `tests/test_currency_wars_pause.py` | 3-7 停止、暂停/停止事件 |
| `tests/test_cw_shopping_ocr.py` | 商店槽位映射 |
| `tests/test_cw_shopping_rush_level.py` | 纯冲级阶段买人 + 刷新一次、金币/备战席边界 |
| `tests/test_alert_and_watchdog.py` | 邮件节流、看门狗阈值 |
| `tests/cw_reliability_replay.py` | 扩展回放脚本（非 pytest 用例，上游既有，仅作参考） |

上游会定期清理自己的 `test_cw_*.py`，本地这批是新增文件，合并时**不要跟随上游删除**。

---

### F25 遗留模板

- `resources/img/currency_wars/equipment_recommend.png`：主任务旧实现的遗留文件
  （上游 e4b4eae 已把装备推荐改为固定坐标，不再需要模板）
- `cw_plus` 用的是 `extensions/currency_wars_plus/cw_plus/resources/equipment_recommend.png`，
  与主任务这份无关
- 结论：可删；保留也无害

---

### F26 攻略目录快捷打开

**目的**：在「运行次数」右侧提供一个「打开目录」按钮，直接打开后端读取攻略的
`tasks/currency_wars/strategies`，省去手工找路径；编辑/替换 JSON 后点「刷新」即可。

**`TaskPageViewModel.cs`**

```csharp
[RelayCommand]
private void OpenStrategiesFolder()
{
    var path = ResolveStrategiesDirectory();
    if (path is null)
    {
        _commonModel.ShowErrorToast(Resources.OpenFailedError, Resources.StrategiesFolderNotFoundError);
        return;
    }
    _commonModel.OpenFolderInExplorer(path);
}
```

- 构造函数新增 `SettingsService` 依赖（`AddSingleton`，DI 已注册），用于拿自定义后端工作目录
- `ResolveStrategiesDirectory()` 按后端读取攻略的顺序定位，命中第一个存在 `tasks/currency_wars/strategies` 的根：
  1. `Settings.Advanced.CustomBackendWorkingDirectory`（开发者模式自定义后端的工作目录，即后端进程根）
  2. `Environment.CurrentDirectory`
  3. `DataPath.AppRoot`（发布包：`SRA.exe` 同级）
  4. 从 `DataPath.AppRoot` 逐级向上回溯（开发时输出在 `bin/Debug/net10.0`，需回溯到仓库根）
- 打开目录复用 `CommonModel.OpenFolderInExplorer`，Windows/macOS/Linux 分支与错误提示都已有

> 路径不要硬编码仓库绝对路径：发布包和开发布局不同，硬编码在别人机器或发布版上必然失效。

**`CosmicStrife.axaml`（运行次数行）**

```xml
<StackPanel Orientation="Horizontal" Spacing="10">
    <Label><x:Static Member="lang:Resources.RunCountLabelText" /></Label>
    <NumericUpDown ... />
    <Button Command="{Binding OpenStrategiesFolderCommand}"
            Content="{x:Static lang:Resources.OpenStrategiesFolderText}"
            ToolTip.Tip="{x:Static lang:Resources.OpenStrategiesFolderTooltip}" />
</StackPanel>
```

**资源键（三个 resx + `Resources.Designer.cs` 各一份）**

| 键 | zh | en | ru |
|---|---|---|---|
| `OpenStrategiesFolderText` | 打开目录 | Open folder | Открыть папку |
| `OpenStrategiesFolderTooltip` | 打开攻略目录（后端 tasks/currency_wars/strategies） | Open the strategy folder (backend tasks/currency_wars/strategies) | Открыть папку стратегий (tasks/currency_wars/strategies бэкенда) |
| `StrategiesFolderNotFoundError` | 未找到攻略目录，请检查后端路径设置 | Strategy folder not found. Check the backend path settings. | Папка стратегий не найдена. Проверьте настройки пути к бэкенду. |

**验收**：开发者模式自定义后端工作目录指向仓库根时，点击按钮打开
`<仓库根>/tasks/currency_wars/strategies`；把后端切换到内置运行时（发布布局）后，
打开 `<AppRoot>/tasks/currency_wars/strategies`；两者都不存在时提示「未找到攻略目录」。

**对应测试**：`tests/test_russian_localization.py`（三语键集合一致），编译期由 `Resources.Designer.cs` 保证键存在

---

### F27 纯冲级阶段升级后仍买人 + 刷新一次

**目的**：等级处于 `3 < level < min_level`（例如当前策略 `min_level=7` 时的 4~6 级）时，
原实现升级后直接 `continue`，把后面的「扫描商店 + 买人 + 刷新」整段跳过了，
表现是这一阶段**只升级、从不买角色也不刷新商店**，与攻略「1~6 级扫火花/真珠等低费卡」
的运营描述对不上。本地改为该阶段也照常搜刮商店。

**上游行为（差异点）**

```python
if 3 < level < self.min_level:
    press_key('f'); coins -= 4
    continue          # ← 跳过买人和刷新
```

**本地行为**（`CurrencyWars.shopping()`，约 `:2342`）

- 升级后**不再 continue**，而是走一段自包含的购物逻辑：
  1. 扫描商店 → 买目标角色（复用闭包 `scan_characters_in_store` / `purchase_target_character`）
  2. 按 D 刷新一次 → 再扫描买人（即「升级 + 买人 → 刷新 → 买人」）
  - 刷新次数只有一次：20261215 日志 19:49 升级后连刷两次商店都是空的，
    第二次刷新白花 2 金币，故收敛为一次
- 安全边界：
  - 每次刷新前检查 `coins >= 2`，不足则不刷新，避免透支
  - 场上除首位攻略角色外均已达到目标星级时跳过刷新（F35，`skip_refresh`）
  - 备战席满（`scan_characters_in_store()` 返回 `None`）立即结束购物
  - 本轮多次操作后 `coins = None`，下一轮重新 OCR 金币，不靠本地扣减累加误差
- 达到 `min_level` 后回到上游原有的「买人 → 刷新一次 → 必要时追加升级」逻辑，不受影响

**关键常量**：无新增；沿用 `min_level` / `mid_level` / `min_coins`（均来自攻略 JSON）。
刷新固定 2 金币、升级固定 4 金币，沿用现有口径。

**验收**

- 4~6 级：`press_key` 序列为 `f` ×1 + `d` ×1，且商店槽位被点击购买
- 升级后金币 < 2：不刷新
- 备战席满：不刷新，直接关闭商店

**对应测试**：`tests/test_cw_shopping_rush_level.py`（本地新增）

---

### F28 攻略 `on_off_field` 前后台通用角色

**目的**：攻略里的角色分三类——只会去前台（`on_field`）、只会去后台（`off_field`）、
两边都能用（`on_off_field`）。第三类在补位时不挑区域，优先进前台；满员时优先替换
非攻略角色，其次按优先级替换更低的通用角色，避免把攻略点名的核心挤下场。

**数据**：18 份内置攻略在 `on_field` / `off_field` 之外增加 `on_off_field`
（`{"角色名": 目标星级}`），与现有两份同构。每份攻略的候选池统一为 **12 名角色**
（三类合计，互不重名）：不足 12 名的按首位角色（`on_field` 第一项）所属羁绊从
「羁绊重合数 → 策略全体羁绊重合数 → 费用低」补足同羁绊角色，落位按角色默认
`positioning` 分到对应字段，目标星级 2 星；超过 12 名的（`成就12团队规模` 原 13 名）
删掉最偏离首位羁绊的末位备选（加拉赫）。

**后端实现**

| 位置 | 行为 |
|---|---|
| `load_strategy()` | 读 `on_off_field`，登记到 `strategy_flexible_names`；三组共用一条全局递减 priority（`on_field` 99 起 → `off_field` → `on_off_field` 最后），组间不再撞车，同区里 `on_field`/`off_field` 核心一定高于通用角色 |
| `place_character()` | 分三轮处理攻略角色：前台专用角色 → 后台专用角色 → 通用角色（按优先级从高到低处理，高优先级先选目标），通用角色放最后，避免被单一区域锁死；非攻略角色由第四轮 `place_non_strategy_fillers()` 兜底（见 F30） |
| `place_flexible_field_character()` | 未满员时按「前台空位 → 后台空位」补位（优先前台）；满员时在前台/后台找替换目标（后台优先、优先级低者优先）：① 任意非攻略角色；② 优先级**严格低于自己**的攻略通用角色（`on_off_field`，如绯英 91 顶掉灵砂 88）；③ `on_field` / `off_field` 专用攻略角色不可被通用角色替换（见 F33） |
| `_park_flexible_character()` | 通用角色被策略角色从前台换下后，优先安置到后台空位；后台没有空位或名额已满时，与后台最低 priority 的非攻略角色对换，两者都保持上场 |

**注意**

- priority 必须走全局序列：旧实现每组各自 `99 - i`，`on_field` 末尾角色（流萤 97）
  与 `on_off_field` 通用角色（星期日 97）同优先级，`_place_to_target()` 用的是严格
  `<` 比较，流萤被卡芙卡（98）换下后就再也换不回前台。合并上游时不要退回分组编号。
- 该方法是本地新增（上游没有 `place_flexible_field_character`），合并上游时按 §1.2
  的原则以覆写/追加钩子方式挂回，不要用它替换上游的 `place_character()` 主体。
- 前端 `Strategy.cs` 目前不解析 `on_off_field`（只用于展示 `Name` / `Title`，不回写文件），
  因此不补字段不会丢数据；若将来前端要展示该字段，按 §7 第 11 条同时改四个资源文件。
- 通用角色之间的先后顺序即优先级：`成就S2欢愉6` 的 `on_off_field` 已把绯英移到灵砂之前
  （火花 92 → 绯英 91 → 千冶·刃 90 → 星期日 89 → 灵砂 88），6 人口满员时绯英会顶掉灵砂；
  若某份攻略仍希望灵砂优先，把灵砂写在绯英前面即可。

**对应测试**：`tests/test_currency_wars_character_cache.py`、`tests/test_currency_wars_flexible_field.py`、`tests/test_currency_wars_invest_strategy.py`

---

### F29 场满时出售备战席非攻略角色

**问题**（20261216 日志）：`sell_character()` 只在备战席达到 8 个时才出售；场上满员后
备战席里的非攻略角色不会再上场（新来的攻略角色只会替换场上的低优先级角色），
会一直占着备战席格子，直到备战席满 8 个或本局结束。

**实现**

| 位置 | 行为 |
|---|---|
| `sell_in_hand_non_strategy_characters()` | `current_team_size >= max_team_size`（与 `_place_to_target()` 的满员判定一致）时，把 `in_hand_character` 中不在 `strategy_characters` 的角色全部拖到出售区；未满员时不卖（还能补人口） |
| `game_loop()` | 调用顺序：`place_character()` → `sell_character()` → `sell_in_hand_non_strategy_characters()` → `battle()`（即"出战前"） |
| `_sell_characters()` | 从 `_handle_sell_character()` 抽出的拖拽循环，两处共用；只出售非攻略角色 |

**注意**

- 只卖非攻略角色；攻略角色不再自动出售（原「`stars >= 目标 且 is_placed` → 出售满足攻略要求的角色」分支与备战席满时的 `force` 全卖兜底均已删除）。原因：同名角色共享 `Character` 单例，`is_placed` / `stars` 无法区分场上与备战席副本，`stars >= 目标 且 is_placed` 会把 2 星绯英当成「已达标且已上场」误卖；备战席满 8 且全是攻略角色时现在直接跳过出售（`sell_character()` 返回 `False`）。
- 满员判定用 `current_team_size >= max_team_size`（缓存人数与人口上限），不要用
  前后台格子是否占满：前台 4 格 + 后台 6 格，但人口可能还没到上限。
- 与 `_withdraw_character()`（人口超限撤场，备战席满时改为卖场上角色）是两回事。
- 与 F30 配套：满员后非攻略角色不再自动上场（F30），随后在本方法中被卖掉；
  未满员时非攻略角色仍保留在备战席，用于补人口。

**对应测试**：`tests/test_currency_wars_sell_non_strategy.py`

---

### F30 非攻略角色不自动上场（仅未满员时最后补空位）

**问题**（20261216 日志）：

- 20:19:56 场上 6/7、前台 4/4 已满，非攻略角色长夜月（默认「前后台」）在第二轮
  「放置后台角色」时先补进 `后台[2]` 空位，变成 7/7；20:20:06 攻略通用角色火花
  走第三轮满员分支，只能再把它换下——多一次拖拽，若当时没有通用角色可换，
  它还会白占一个人口名额。
- 19:35:32 场上 5/5 满员时，非攻略角色罗刹（`priority = 费用 3`）替换了前台的非攻略
  角色桂乃芬（`priority 1`），非攻略角色之间按费用互相顶替。

**实现**

| 位置 | 行为 |
|---|---|
| `place_character()` | 前三轮（前台专用 → 后台专用 → 前后台通用）只处理 `strategy_characters` 里的攻略角色；非攻略角色挪到第四轮 |
| `place_non_strategy_fillers()` | `current_team_size >= max_team_size` 时直接跳过（满员后不再自动上场）；未满员时等攻略角色全部处理完，再把非攻略角色按「前台位 → 后台位」补进空位，只补空位、不替换 |
| `_place_to_target(..., allow_replace=True)` | 新增参数：`allow_replace=False` 时目标区没有空位就直接返回，不进入替换分支（非攻略兜底专用） |

**注意**

- 不能把非攻略兜底整段删掉：开局只有初始非攻略角色（日志 19:22:55 场上 0/3 时先放
  桂乃芬、忘归人、长夜月），没有它们会空场上阵；但只在未满员时生效。
- 非攻略角色在攻略角色之后处理，所以不会再出现「先占空位、再被通用角色换下」
  （长夜月→火花场景）；满员后由 F29 `sell_in_hand_non_strategy_characters()`
  在出战前把备战席里的非攻略角色卖掉。
- 只过滤非攻略角色：满员时攻略角色仍可正常替换场上的低优先级非攻略角色
  （见 `tests/test_currency_wars_non_strategy_placement.py` 最后一条）。

**对应测试**：`tests/test_currency_wars_non_strategy_placement.py`

---

### F31 同名角色不互相替换（不读备战席星级）

**问题**：同名角色共享 `Character` 单例（`characters.py::get_character`），`get_in_hand_area()`
不读备战席星级（`count_stars=False`），`is_placed` / `stars` 在场上与备战席副本间共享；
`place_character()` 按槽位顺序取第一个未放置副本、`_place_to_target()` 只比较 `priority`，
可能出现备战席 1 星花火替换场上 2 星花火，或同名副本被反复尝试放置。

**实现**（不读取备战席星级，只按名字拦截）

| 位置 | 行为 |
|---|---|
| `_is_name_on_field(name)` | 检查前台 + 后台是否已有同名角色 |
| `place_character()` / `place_non_strategy_fillers()` | 同名角色已在场时跳过备战席副本，不放置也不替换 |
| `_place_to_target()` / `place_flexible_field_character()` / `_park_flexible_character()` | 替换候选排除与待放置角色同名的场上角色 |

**注意**

- 用户约定：不要求读备战席星级，但同名副本绝不能替换场上同名角色；合并上游时保留这层守卫。
- 与坑 #18 的关系：18 讲非攻略角色补位规则，本条讲同名副本互斥。

**对应测试**：`tests/test_currency_wars_same_name_guard.py`

---

### F32 备战席扫描清空合成/出售后的幽灵槽位

**问题**（20261219 日志）：3 张火花（19:36:09）、星期日（19:48:14）、银狼LV.999（19:48:15）
购买后合成升星，对应备战席槽位被游戏腾空；但 `get_in_hand_area(True)` 只传
`force=True`，`_get_character_in_area()` 的 `rebuild` 仍是默认 `False`，空槽 OCR 读不到
时保留旧缓存：

- 19:37:34 `区域[2] 未识别到角色，保留缓存值：火花`，之后 19:40:52 买银狼被游戏放进
  slot2（19:41:43 备战席 `[银狼, 星期日, 银狼, 真珠, None, 绯英]`），证明该槽早已为空；
- 19:48:56 / 19:48:58 保留幽灵星期日、银狼LV.999，19:49:13 备战席显示 4 人
  （实际只有 2 星星期日 + 绯英 2 人），19:49:14 星期日被重复处理两次。

**实现**

| 位置 | 行为 |
|---|---|
| `get_in_hand_area(force=False, rebuild=False)` | 新增 `rebuild` 参数并透传给 `_get_character_in_area()`；`rebuild=True` 时 OCR 读不到的槽位写成空位 |
| `get_in_hand_area()` 整区保护 | `rebuild=True` 且整片备战席读不到时恢复快照，避免弹窗遮挡清空备战席；若快照里的角色全是 `is_placed=True`（最后一张同名副本合成进场上后被消耗），允许清空，不恢复幽灵 |
| `game_loop()` | 每轮开始调用 `get_in_hand_area(True, rebuild=True)`（此时已处理完特殊事件，界面干净） |
| `_free_in_hand_index()` | 缓存无空位时补扫也传 `rebuild=True`，避免幽灵槽位让「备战席已满」误判 |

**注意**

- 出场区域（前台/后台）仍保持 `rebuild=False`（只刷属性），不要把这个改动套过去；
  备战席每轮 `force=True` 全量重扫，即使被遮挡清空也会在下一轮恢复。
- 默认 `rebuild=False` 的 `get_in_hand_area()` 保留原语义（出售后补扫只填空槽），
  避免调用方无意清缓存。

**对应测试**：`tests/test_currency_wars_character_cache.py`

---

### F33 通用角色按优先级替换更低优先级的通用角色

**问题**（20261219 日志）：`成就S2欢愉6` 6 人口满员时场上全是攻略角色
（银狼、花火、灵砂、火花、爻光、真珠），通用角色绯英（priority 88）每轮都记录
`绯英无低priority的非攻略角色可替换`；用户希望绯英顶掉灵砂，把攻略 `on_off_field`
调整为 火花 92 → 绯英 91 → 千冶·刃 90 → 星期日 89 → 灵砂 88，但旧规则
`place_flexible_field_character()` 只替换非攻略角色，攻略通用角色之间永远不会互相替换。

**实现**

| 位置 | 行为 |
|---|---|
| `place_flexible_field_character()` | 满员替换候选：① 任意非攻略角色；② `existing.name in strategy_flexible_names` 且 `existing.priority < character.priority` 的通用角色；③ `on_field` / `off_field` 专用攻略角色跳过（无论优先级）；候选仍按 priority 最低者优先（非攻略 priority 1~5 必然优先于通用角色 88+） |
| `place_character()` 第三轮 | 通用角色按 priority 从高到低处理（`flexible_indices.sort(..., reverse=True)`），高优先级先选目标，避免低优先级先占位又被高优先级换一遍（如星期日 89 先换下灵砂 88、绯英 91 再换下星期日） |
| `strategies/成就S2欢愉6.json` | `on_off_field` 顺序改为 火花、绯英、千冶·刃、星期日、灵砂（灵砂移到末尾，作为第 7 位治疗备选） |

**注意**

- 仍不允许通用角色替换 `on_field` / `off_field` 专用核心（`strategy_characters` 且不在
  `strategy_flexible_names`），与 F28 的设计目标一致。
- 同名守卫（F31）仍先于候选筛选：同名已在场时直接返回。
- 合并上游时不要退回「通用角色只换非攻略」的旧候选条件，否则攻略里通用角色的顺序失效。

**对应测试**：`tests/test_currency_wars_flexible_field.py`

---

### F34 `ThreadStoppedError` 按正常停止处理

**问题**（20261219 日志）：19:51:11 战斗等待中人工停止任务，operator 抛出
`ThreadStoppedError: 图像识别中断: 线程已停止`；`_run()` 的 `except Exception` 把它当成
任务异常：记 ERROR、调用 `_notify_exception()`（邮件开启时会发「货币战争任务异常」邮件），
并返回 `False` 显示任务失败。

**实现**：`_run()` 在 `except Exception` 之前单独 `except ThreadStoppedError`：
记 INFO「收到停止信号，货币战争任务已停止」，不发异常通知，返回
`not self._is_stop_requested()`（与最终关卡前停止的返回约定一致）。

**对应测试**：`tests/test_currency_wars_pause.py`

---

### F35 场上除首位攻略角色外星级达标后不再刷新商店

**问题**（20261220 日志）：2-5 之后场上 6 人里除首位攻略角色银狼LV.999（目标 3 星）外，
花火、绯英、火花、爻光、真珠、星期日都已达到 2 星目标，但 2-6 / 2-7 / 3-1 / 3-2 的购物
循环仍反复按 `d` 刷新商店（每次 2 金币，2-6 与 3-1 各刷 2 次、2-7 与 3-2 各刷 3 次），
每次都买不到任何角色，白花刷新费用并拖慢流程。

**实现**

| 位置 | 行为 |
|---|---|
| `load_strategy()` | 记录 `strategy_first_character` = `on_field` 第一项（银狼LV.999）；`on_field` 为空时回退到 `strategy_characters` 第一项；`unload_strategy()` 清空 |
| `_strategy_stars_ready_except_first()` | 取 `on_field_character + off_field_character` 中属于 `strategy_characters` 且不是首位攻略角色的角色；要求至少存在 1 个（避免开局只有主 C / 只有非攻略角色时误判），且全部 `stars >= strategy_characters[name]` |
| `shopping()` | `skip_refresh = (not spend_all) and _strategy_stars_ready_except_first()`；为 True 时两处 `press_key('d')` 都跳过：① 纯冲级分支升级后不再刷新；② 普通分支只扫描购买、按 `f` 升级，不刷新（`level >= mid_level` 或本轮已购买后直接结束循环）。仍保留当前商店的购买与升级，`spend_all=True`（3-7 前花光金币）不受影响 |

**注意**

- 首位攻略角色（`on_field` 第一项）的目标星级通常很高（如 3 星主 C），不参与判断，
  否则其它角色全部达标后条件永远不成立。
- 星级来自 `refresh_character()` 每 2 轮的扫描缓存，刚买出 2 星的那一轮缓存可能还是旧星级，
  下一次刷新后条件即生效；不额外读取备战席星级。
- 不刷新只跳过 `d`，不跳过 `f`（买经验升级到 `mid_level`）与购买；合并上游时不要顺手把
  升级一起删掉，否则永远到不了 8 级（4 费卡）。

**对应测试**：`tests/test_currency_wars_shopping_star_ready.py`

---

## 4. 文件级索引

### 4.1 本地新增（上游没有）

**核心代码**

```
tasks/currency_wars/invest_cards.py
tasks/currency_wars/shared_constants.py
SRACore/notification/alerts.py
```

**数据 / 资源**

```
tasks/currency_wars/data/currency_war_characters.{json,md}
tasks/currency_wars/data/currency_war_encounter_partners.md
tasks/currency_wars/data/currency_war_environments.{json,md}
tasks/currency_wars/data/currency_war_investments.{json,md}
tasks/currency_wars/data/currency_war_official.md
tasks/currency_wars/data/currency_war_official_config.json
tasks/currency_wars/data/currency_war_season_s2.{json,md}
tasks/currency_wars/strategies/*.json（18 份，见 F23）
resources/img/currency_wars/equipment_recommend.png（遗留，可删）
```

**脚本 / 启动**

```
scripts/currency_war_wiki.py
scripts/currency_war_env.py
scripts/currency_war_invest.py
scripts/currency_war_season.py
scripts/currency_war_lineup.py
scripts/start_sra.ps1
启动SRA.bat
```

**测试**

```
tests/test_alert_and_watchdog.py
tests/test_currency_wars_character_cache.py
tests/test_currency_wars_character_state_reset.py
tests/test_currency_wars_defeat_recovery.py
tests/test_currency_wars_ending_parity.py
tests/test_currency_wars_equipment_and_guard.py
tests/test_currency_wars_flexible_field.py
tests/test_currency_wars_invest_strategy.py
tests/test_currency_wars_non_strategy_placement.py
tests/test_currency_wars_pause.py
tests/test_currency_wars_reroll_rounds.py
tests/test_currency_wars_same_name_guard.py
tests/test_currency_wars_sell_non_strategy.py
tests/test_currency_wars_shopping_star_ready.py
tests/test_cw_shopping_ocr.py
tests/test_cw_shopping_rush_level.py
```

### 4.2 本地修改过（上游也有）

| 文件 | 差异主题 |
|---|---|
| `tasks/currency_wars/CurrencyWars.py` | F01/F03/F04/F05/F06/F07/F08/F09/F10/F11/F12/F27/F28/F29/F30/F31/F32/F33/F34/F35 |
| `tasks/currency_wars/RerollStart.py` | F01/F02/F03/F05 |
| `tasks/CosmicStrifeTask.py` | F01/F13 |
| `tasks/StartGameTask.py` | F17（游戏路径回退） |
| `tasks/currency_wars/characters.py` | F12（`equip_count`、阿哈 4 费） |
| `SRAFrontend/SRAFrontend/Models/Strategy.cs` | F01/F14 |
| `SRAFrontend/SRAFrontend/Models/TasksConfig.cs` | F06/F14（两个 Auto 字段） |
| `SRAFrontend/SRAFrontend.Desktop/ViewModels/TaskPageViewModel.cs` | F14/F26 |
| `SRAFrontend/SRAFrontend.Desktop/Views/TaskViews/CosmicStrife.axaml` | F06/F14/F15/F26 |
| `SRAFrontend/SRAFrontend/Localization/Resources*` | F15/F26 |
| `SRAFrontend/SRAFrontend.Desktop/ViewModels/HomePageViewModel.cs` | F16 |
| `SRAFrontend/SRAFrontend.Desktop/Views/HomePageView.axaml(.cs)` | F16 |
| `SRAFrontend/SRAFrontend.Desktop/ViewModels/MainWindowViewModel.cs` | F16 |
| `SRAFrontend/SRAFrontend.Desktop/Views/MainWindow.axaml` | F16 |
| `main.py` | F17 |
| `SRACore/__main__.py` | F17 |
| `SRACore/notification/channels/email.py` | F18 |
| `SRACore/thread/task_process.py` | F18 |
| `SRACore/models/tasks_config.py` | F14（生成文件） |
| `SRACore/localization/terms.{zh-cn,en-us,ru-ru}.json` | F15 |
| `extensions/currency_wars_plus/__init__.py` | F19/F21 |
| `extensions/currency_wars_plus/cw_plus/CurrencyWars.py` | F19/F20 |
| `extensions/currency_wars_plus/cw_plus/equipment_policy.py` | F20 |
| `extensions/currency_wars_plus/cw_plus/economy.py` | F20 |
| `extensions/currency_wars_plus/cw_plus/policy.py` | F19 |
| `extensions/currency_wars_plus/cw_plus/population_vision.py` | F20 |
| `extensions/currency_wars_plus/locales/*.json` | F21 |
| `extensions/currency_wars_plus/cw_plus/CONFIGURATION.md` / `README.md` | F21（配置说明同步） |
| `extensions/currency_wars_plus/cw_plus/strategies/*.annotated.jsonc` | F19（示例补充 `investment_priority`） |
| `README.md` / `README.en.md` | 功能说明 |

### 4.3 本地删除（上游有）

```
tasks/currency_wars/strategies/template2.json
tasks/currency_wars/strategies/template3.json
```

---

## 5. 重建顺序与依赖

按依赖从底层到上层做，每一步都能单独验证：

1. **共享数据与模块**：F04（`shared_constants.py`、`invest_cards.py`）、F23（攻略 JSON）、F24（测试）
2. **主任务基础修复**：F11（金币/人口）→ F12（角色/装备）→ F10（商店）→ F27（纯冲级阶段买人/刷新）→ F29（场满出售备战席非攻略）→ F30（非攻略角色不自动上场）→ F09（战斗等待）→ F08（挑战失败）
3. **投资链路**：F02（语法）→ F05（环境）→ F01（推荐注入）→ F03（每局刷开局 + 打完整局 + 打满次数）
4. **停止与告警**：F06（3-7 停止，`currencyWars.stopBeforeFinalStage` 默认 false）→ F07（看门狗）→ F18（邮件）
5. **分发层**：F13（参数与注入顺序）
6. **前端**：F14（模型 + ViewModel）→ F15（提示/资源）→ F26（目录按钮）→ `npm run modelgen`
7. **启动与 UI**：F17、F16
8. **扩展**：F19 → F20 → F21
9. **工具与文档**：F22、README

> F01 依赖 F02（软优先语法）与 F14（前端写入格式）；F03 依赖 F01；F06/F07 依赖 F18。

---

## 6. 回归测试

**必跑（快，约 10 秒）**

```bash
.venv/Scripts/python.exe -m pytest \
  tests/test_currency_wars_invest_strategy.py \
  tests/test_currency_wars_equipment_and_guard.py \
  tests/test_currency_wars_defeat_recovery.py \
  tests/test_currency_wars_ending_parity.py \
  tests/test_currency_wars_pause.py \
  tests/test_cw_shopping_ocr.py \
  tests/test_cw_shopping_rush_level.py \
  tests/test_currency_wars_reroll_rounds.py \
  tests/test_currency_wars_character_state_reset.py \
  tests/test_currency_wars_character_cache.py \
  tests/test_currency_wars_flexible_field.py \
  tests/test_currency_wars_sell_non_strategy.py \
  tests/test_currency_wars_shopping_star_ready.py \
  tests/test_currency_wars_non_strategy_placement.py \
  tests/test_currency_wars_same_name_guard.py \
  tests/test_browser_login_session.py -q
# 期望：175 passed
```

**全量（约 50 秒）**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q \
  --deselect tests/test_russian_localization.py::test_trailblaze_power_level_names_follow_interface_language
# 期望：340 passed, 2 skipped, 1 deselected
# （deselect 的是上游俄语关卡名数据缺口 test_trailblaze_power_level_names_follow_interface_language，
#   不 deselect 时表现为 1 failed，与本地功能无关）
```

> 被 deselect 的用例是上游 `trailblaze_power.toml` 新增关卡「戏剧中人」缺三语翻译，
> 上游仓库同样缺，与本仓库改动无关。

**前端**

```bash
npm run modelgen
npm run pyl10nc
dotnet build SRAFrontend/SRAFrontend.sln -c Debug
# 期望：0 警告 0 错误
```

**关键人工验收**

1. 切换攻略 → 投资环境/策略输入框立即变成该攻略推荐值
2. 手改投资策略 → 重启界面 → 不会被自动覆盖；切换另一份攻略 → 被覆盖
3. 刷开局 `?A|?B` → 刷不到不重开，三选一优先 A
4. 开启「最终关卡前停止」后跑到 3-7 备战 → 任务停止、邮件收到投资摘要、游戏留在备战界面；
   关闭时（默认）应自动进入 3-7 打完再结算

---

## 7. 已知坑与注意事项

1. **`RerollStart` 构造签名**
   上游没有 `isPointRewardsEnabled` 参数。调用方必须用属性赋值，否则合并后立刻
   `TypeError: __init__() got an unexpected keyword argument`。

2. **`cw_plus` 缺上游 `_equipment_others_available`**
   本地 `_equipment_due()` 是「按备战关卡节点」的独立实现，没有引用该方法。
   若重建时改用上游 `_equipment_due`，要连同 `_equipment_others_available` 一起使用，不要混搭。

3. **生成文件不要手改**
   `SRACore/models/tasks_config.py`、`terms.zh-cn.json`、`resources_*.json`
   必须由 `npm run modelgen` / `npm run pyl10nc` 生成。
   只改 C# 不跑生成，会出现「C# 有字段、Python 模型没有」——`extra="allow"` 不报错，
   但后端写回配置时静默丢键。

4. **3-7 前停止是配置项，不是常量**
   `currencyWars.stopBeforeFinalStage`（默认 `false`）→ `CurrencyWars.stop_before_final_stage_enabled`。
   旧的模块常量 `STOP_BEFORE_FINAL_STAGE` 已删除，重建时不要再加回来，也不要写死 `True`。

5. **挑战失败判定必须带「小队生命值为 0」**
   正常通关也会显示「对局评价」，只匹配标题会把通关误判成失败。

6. **装备模板归属**
   主任务已不使用 `EQUIPMENT_RECOMMEND`；`cw_plus` 用扩展自己的
   `cw_plus/resources/equipment_recommend.png`。不要把两处混为一谈。

7. **刷开局模式不粘贴攻略码**
   `RerollStart.handle_game_entered()` 重写上游且不调 `super()`，整局不会应用攻略码。
   这是上游原有行为，重建时保持；若要补，需要单独验证战斗前流程。

8. **本地测试不要跟随上游删除**
   上游会清理自己的 `test_cw_*.py`。本地这批是新增文件，合并时被删掉就按 F24 拷回。

9. **攻略 `on_field` 的顺序就是优先级**
   调整阵容时不要重排字典顺序，否则会改变 `priority = 99 - i`。

10. **`template2.json` / `template3.json` 是上游旧格式**
    本地已删除。上游若继续更新这两个文件，重建时仍不要恢复（新语法见 F02）。

11. **前端新增资源键要改四个文件**
    `Resources.resx`、`Resources.zh.resx`、`Resources.ru-RU.resx` 各加一条，
    再在 `Resources.Designer.cs` 补同名属性。AXAML 里用
    `{x:Static lang:Resources.XXX}` 是编译期解析，漏了 Designer 属性会直接编译失败。
    三语键集合必须一致（`tests/test_russian_localization.py` 会校验）。

12. **攻略目录不要硬编码绝对路径**
    发布包根目录与开发输出目录（`bin/Debug/net10.0`）不同。F26 按
    「自定义后端工作目录 → 当前目录 → 程序根目录 → 逐级回溯」定位，重建时保持这个顺序。

13. **「挑战失败」判定必须排在特殊事件兜底之前**
    beta.5 起上游在 `stage_transition()` 超时分支新增了「未知特殊事件」通用处理
    （`_is_unknown_special_event` / `handle_unknown_special_event`）：只要标题区 OCR
    得到 2-8 个汉字、不在事件表里、且界面有通用确认按钮，就当成事件弹窗点默认选项。
    失败结算界面的「挑战失败」完全符合这三个条件，会被误判成事件弹窗而点空。
    因此 `_handle_defeat_screen()` 必须先执行并直接 `return`，然后才轮到上游的事件兜底
    （见 F08 与 `tests/test_currency_wars_defeat_recovery.py`）。

14. **上游 beta.6 删除了 `FOLD_CONFIRM_TIMES`**
    备战界面检测重构去掉了「连续 5 次 FOLD 才确认」的逻辑。本地
    `tests/test_currency_wars_defeat_recovery.py::_StageStub` 曾引用该常量，
    合并后要同步删掉，否则测试直接 `AttributeError`。

15. **上游 beta.7 自带的两个测试缺陷（本地已就地修正，重建时照抄）**
    - `tests/test_divergent_universe_event.py::test_scan_gives_up_after_max_rounds`
      断言每轮按一次 `capslock`，但 `_scan_for_event_by_name()` 每轮按两次
      （轮首重置一次，前进前再重置一次），实际是 `rounds * 2`。
    - `tests/test_extension_packages.py::test_dotted_directory_package` 造的临时扩展
    `LoaderTestPub.LoaderTestExt` 只带 `zh-CN` locales，且只清了 `sys.modules`、
    没清 `extension_registry`，会残留到后续用例，让
    `test_russian_localization.py` 按俄语检查扩展文案时命中中文回退。
    `finally` 里要同时 `extension_registry._storage.pop(...)`。

16. **角色跨局状态（`is_placed` / `stars`）由 `reset_all_character_states()` 每局兜底清零**
    上游的 `reset_character()` 位于 `game_loop()` 的 `while` 之后，本局因
    `ThreadStoppedError`／异常中断时不会执行；而 `Characters.characters` 是模块级
    单例表、跨局不重建，于是残留状态会污染下一局：
    - `is_placed` 残留：`get_on_field_area()` 只把**读到的**角色置 `True`，不会把
      「读不到但内存里还是 True」的角色清回 `False`；真正做这一步的是
      `refresh_character()`，而它只在 `run_times % 2 == 0` 才跑。于是
      `place_character()` 会把上一局在场的**攻略角色**当成「已放置」永久跳过，
      前台空格被非攻略角色占掉。
    - `stars` 残留：商店 `purchase_target_character()` 用
      `stars >= strategy_characters[name]` 判定「已达目标星级」。上游把
      `reset_character()` 的归零值写成 `1`，恰好等于常见目标星级，第二局起所有
      1 星目标的攻略角色都会被判为已达标而跳过、不再购买（日志表现为整局不买
      攻略角色，最后用非攻略角色凑数）。
    本地修复：`_run()` 每局在 `on_round_start()` 之前调用
    `reset_all_character_states()`，遍历全局表把 `is_placed` / `stars` /
    `equip_count` 清零（**不动** `priority` / `position`，那两个由攻略设置）；
    `reset_character()` 的 `c.stars = 1` 同步改为 `0`。
    **合并上游时不要退回 `stars = 1`，也不要删掉每局兜底调用。**
    对应测试：`tests/test_currency_wars_character_state_reset.py`。

17. **角色名片段过滤是本地抽出的统一入口 `ocr_fragments()`**
    上游在 `_get_character_in_area()` 里内联维护这段过滤（近期又加了「单字符
    非汉字片段丢弃」，例如空位背景被识别成「A」时不能与上一行拼成「反击A」）。
    本地把它抽成函数，主 OCR 与备用 OCR 共用同一套规则，避免两条路径判定不一致。
    合并上游时**把上游的新规则搬进 `ocr_fragments()`，不要改回内联写法**，
    否则备用区域那条路会漏掉新规则。对应测试：
    `test_currency_wars_equipment_and_guard.py::test_single_letter_noise_is_not_glued_to_character_name`。

18. **前台被非攻略角色占据通常不是 bug，但非攻略角色只补空位、不主动换人（F30）**
    上游 `place_character()` 不看攻略名单，非攻略角色按默认站位
    （`OnField` / `OnOffField` → 前台，`OffField` → 后台）参与前两轮，满员时还会按
    `priority`（非攻略 = 费用）互相顶替（日志里的「流萤替换灵砂」属于上游规则）。
    本地 F30 起：前三轮只处理攻略角色，非攻略角色由 `place_non_strategy_fillers()`
    在未满员时最后补空位（不替换）；满员后不再自动上场（出战前由 F29 卖掉备战席里的
    非攻略角色）。同名角色已在场时由 `_is_name_on_field()` 直接跳过（F31，不读备战席
    星级），攻略角色也不再自动出售（F29）。合并上游时不要把非攻略角色放回前三轮，
    也不要删掉未满员时的兜底补位（开局只有初始非攻略角色，否则会空场）。
    其余规则不变：
    - `load_strategy()` 会把攻略 `off_field` 角色的 `position` 强制设为 `OffField`，
      它们**永远不会去前台**——即使 priority 高达 93~99，也替换不了前台的非攻略角色；
    - 攻略 `on_field` 只有 4 个名额，若核心角色（如阿格莱雅、风堇）整局没刷出，
      前台仍可能长期保留开局/事件给的非攻略角色；
    - 满员时通用角色（`on_off_field`）除替换非攻略角色外，还可按优先级替换**优先级更低**
      的通用角色（F33，如绯英 91 顶掉灵砂 88），但 `on_field`/`off_field` 专用角色仍不可被替换。
    排查时先确认攻略 `on_field` 角色是否真的到手，再看 `is_placed` 残留（第 16 条）。

19. **出场角色缓存是权威的，扫描「读不到」不等于「空位」**
    20261214 一局日志：19:40:47 买完银狼触发特殊事件，弹窗遮挡界面，
    19:41:09–19:41:55 连续 15 次 OCR 全部为空。此时主循环每 2 轮调用
    `refresh_character()`（内部 `force=True`）全量重扫，而
    `_get_character_in_area()` 的 `else` 分支把「未识别到」直接写成 `None`，
    前台 4 格、后台 6 格被连续覆盖成空阵容。随后 `place_character()` 把这些空位
    当成真空位，把备战席角色拖过去，实际把站在前台的银狼对换下了场；`is_placed`
    又是单向置 `True`，银狼再也回不到前台。

    上游同位置（`upstream/main:tasks/currency_wars/CurrencyWars.py` 约 `:783`）
    也是无条件写 `None`，所以**不是合并丢失，而是上游原有设计缺口**：
    一个 `None` 同时表示「空位」「扫描失败」「未初始化」。

    本地修复：

    - `_get_character_in_area(..., rebuild=False)`：`force` 重扫时某槽位读不到就
      保留原值（打 `debug` 日志），只更新读到的星级/装备；
    - `get_on_field_area()` / `get_off_field_area()`：`rebuild=True` 且整区一个都没
      读到时（原缓存非空），按扫描失败恢复快照；
    - `_should_rebuild_character_cache()`：只在**进局首次**和**每个位面第一关**
      （`x-1`，即刚打完上个位面 boss）传 `rebuild=True`；其余时候每 2 轮的
      `refresh_character()` 只刷属性。上下角色由 `swap_character_between_areas()`
      第 2831 行同步缓存，不需要额外重扫。
    - **备战席例外（F32）**：备战席会在合成升星/出售/对换后合法腾空，主循环每轮
      `get_in_hand_area(True, rebuild=True)` 把读不到的槽位清空（整片读不到时恢复快照）。
      不要把「读不到就保留」套回备战席，否则会留下幽灵槽位（20261219 日志：3 张
      火花/星期日/银狼合成 2 星后，空槽缓存一直保留，备战席人数虚高）。

    理由：出场角色的成员集合只由程序自己的拖拽改变，缓存本来就是权威的；
    「成员靠扫描维护」这个假设一开始就不成立，扫描只该负责星级、装备这类属性。

    合并上游时**不要退回无条件 `target_character_list[index] = None`**，
    否则遮挡场景会再次把出场阵容清空。对应测试：
    `tests/test_currency_wars_character_cache.py`。
    与第 16 条的关系：16 是「该清的不清」（`is_placed` 残留），本条是
    「不该清的清了」（扫描误清），两条都要保留。
