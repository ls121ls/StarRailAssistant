# 货币战争 2026-12 修复说明：角色状态、出场缓存、非攻略角色处理、通用角色替换与攻略优先级

> **范围**：`tasks/currency_wars/`（`CurrencyWars.py`、`strategies/*.json`）与对应测试、文档。
> **对应提交**：`a61bded`、`d834a55`、`02300fd`、`ba882c3`、`023abff`（变更说明）、`0ccf9e4`（12-16 追加 F29/F30）、`f55b701`（最终关卡前停止改勾选框）、`790d8b8`（12-17 追加：攻略角色不自动出售、同名不互相替换、3-7 前花光金币）。
> **日志来源**：`SRA20261214.log`、`SRA20261215.log`、`SRA20261216.log`、`SRA20261217.log`、`SRA20261219.log`、`SRA20261220.log`。
> **关联文档**：`docs/upstream-delta.md`（F06 / F12 / F27 / F28 / F29 / F30 / F31 / F32 / F33 / F34 / F35 / 坑 #18 / 坑 #19）、`ChangeLog2.0.md`。

---

## 1. 问题现象与定位

### 1.1 连续多局时上一局状态残留（`a61bded`）

- **现象**：连续跑第二局时，上一局的 `is_placed`、`stars`、`equip_count` 留在 `Characters.characters` 模块级单例上，导致角色被当成"已上场/已二星"，第二局既不买攻略角色也不上场，反而换成了攻略之外的角色。
- **原因**：角色表是进程级单例，跨局从不清空。
- **修复**：新增 `reset_all_character_states()`，在 `_run()` 每局 `on_round_start(i)` 之前按 `id()` 去重遍历角色表，清 `is_placed` / `stars` / `equip_count`（保留 `priority` / `position`）；`reset_character()` 中 `stars` 初值由 `1` 改为 `0`。

### 1.2 弹窗遮挡时把"识别不到"当成"阵容为空"，角色被换下后再也回不来（`d834a55`）

- **现象**（`SRA20261214.log`）：19:40:47 买完银狼触发特殊事件，弹窗遮挡界面，19:41:09–19:41:55 连续 15 次 OCR 全部为空；随后 `place_character()` 把备战席角色拖进"空位"，实际对换掉了前台的银狼；`is_placed` 又是单向置 `True`，银狼此后再也上不了场。
- **原因**：`_get_character_in_area()` 的 `else` 分支把"未识别到"直接写成 `None`，一个 `None` 同时表示"空位 / 扫描失败 / 未初始化"；主循环每 2 轮 `refresh_character()`（内部 `force=True`）无条件用扫描结果覆盖成员缓存。
- **修复**（见 §2.2）。

### 1.3 流萤卡在备战席换不回前台（`ba882c3`）

- **现象**（`SRA20261214.log`）：`on_field` 第 3 位的流萤（priority 97）被卡芙卡（98）换下后再也换不回前台。
- **原因**：`load_strategy()` 对 `on_field` / `off_field` / `on_off_field` 三个分组各自从 99 编号（`99 - i`），组间撞车；通用角色星期日同为 97，而 `_place_to_target()` 用严格 `<` 比较，流萤挤不掉同分的星期日，`_park_flexible_character()` 又不动攻略角色。
- **修复**（见 §2.5）。

### 1.4 纯冲级阶段刷新商店两次白花金币（`02300fd`）

- **现象**（`SRA20261215.log`）：19:49:21 升至 6 级后连续两次刷新都只扫到"未知角色：使敌人陷入【超级脆弱】…"的说明文本，白花 4 金币。
- **原因**：`shopping()` 纯冲级分支保留了 `for _ in range(2)`，而升级后商店大概率已被前一轮扫空。
- **修复**：改为"扫描购买 → 金币 >= 2 时刷新一次 → 扫描购买"（见 §2.4）。

### 1.5 非攻略角色的出售与上场（`0ccf9e4`，F29 / F30）

- **现象**（`SRA20261216.log`）：
  - 场上满员后，备战席里的非攻略角色（黑天鹅、罗刹、长夜月等）永远不会再上场，却一直占着格子（F29）。
  - 20:19:56 场上 6/7、前台 4/4 已满，非攻略角色长夜月先补进 `后台[2]` 空位，20:20:06 攻略通用角色火花再把长夜月换下——多一次无谓对换（F30）。
  - 19:35:32 场上 5/5 满员时，非攻略角色罗刹（priority = 费用 3）替换了前台的非攻略角色桂乃芬（priority 1），非攻略角色之间按费用互相顶替（F30）。
- **修复**：见 §2.7、§2.8。

---

## 2. 改动明细

### 2.1 每局重置角色状态（`a61bded`）

- `CurrencyWars.py`：新增 `reset_all_character_states()`；`_run()` 每局 `on_round_start(i)` 之前调用。
- 测试：`tests/test_currency_wars_character_state_reset.py`（5 条）。

### 2.2 出场角色缓存权威化（`d834a55`）

出场角色的成员集合只由 `swap_character_between_areas()` 改变，扫描只负责刷新属性：

- `_get_character_in_area()` 新增 `rebuild=False` 参数：未识别到时不写 `None`，保留原值并打 `debug` 日志；仅 `rebuild=True` 或原值为 `None` 时才写 `None`。
- 新增 `_should_rebuild_character_cache(current_round)`：进局第一次读到备战关卡、以及每个位面第一关（`x-1`，即打完上个位面 boss 后）返回 `True`。
- `get_on_field_area()` / `get_off_field_area()` / `refresh_character()` 透传 `rebuild`；`rebuild=True` 时若整区读空且原缓存非空，按扫描失败恢复快照。
- `_initialize_game()` 的"继续进度"分支改为 `rebuild=True`（内存为空，按界面重建缓存）。
- `game_loop()`：命中 `_should_rebuild_character_cache()` 时 `refresh_character(rebuild=True)`，其余时候维持 `run_times % 2 == 0` 的属性刷新（`rebuild=False`）。
- 测试：新增 `tests/test_currency_wars_character_cache.py`（8 条：遮挡保留、`rebuild` 允许清空、全空恢复快照、重建时机、通用角色空位/对换）；`test_currency_wars_equipment_and_guard.py` 的刷新桩支持 `rebuild` 并补透传断言。

### 2.3 前后台通用角色（`on_off_field`）安置（`d834a55`）

- 新增 `_park_flexible_character()`：通用角色被策略角色从前台换下后，优先安置到后台空位（受 `max_team_size` 约束），后台无空位时与 `priority` 最低的非攻略角色对换，两者都保持上场。
- 接入 `_place_to_target()` 与 `place_flexible_field_character()` 两处替换路径。
- 数据：18 个攻略文件（17 份正式攻略 + `template.json`）补充 `on_off_field` 字段并调整三类角色分配。
- 测试：新增 `tests/test_currency_wars_flexible_field.py`（6 条）。

### 2.4 纯冲级阶段刷新商店一次（`02300fd`）

- `shopping()` 纯冲级分支（`3 < level < min_level`）去掉 `for _ in range(2)`，顺序执行"扫描购买 → `coins >= 2` 时 `press_key('d')` → 扫描购买"；备战席满、金币不足的停止边界不变。
- 测试：`tests/test_cw_shopping_rush_level.py` `d` 断言 2 次 → 1 次，用例改名 `..._refreshes_once`。

### 2.5 攻略优先级改为全局递减序列（`ba882c3`）

- `load_strategy()` 三个分组共用一条 99 起的全局递减序列（顺序 `on_field` → `off_field` → `on_off_field`），目前落在 88–99 连续区间，组内组间都不再撞号；同区里核心角色一定高于前后台通用角色。
- 测试：`test_currency_wars_flexible_field.py` 新增全局优先级回归（覆盖流萤场景）；原 `priority == 99` 断言改为全局编号断言。

### 2.6 18 个攻略文件候选池统一 12 人（`ba882c3`）

- 三类角色合计 12 名、互不重名，统一目标星级 2 星，落位按角色默认 `positioning`。
- 补位规则：按"与首位角色（`on_field` 第一项）羁绊重合数 → 与策略全体羁绊重合数 → 费用低"排序补同羁绊角色；描述中明确"不带"的角色不补（雪衣、帕姆王、绯英、黄泉、阿格莱雅等）。
- `成就12团队规模.json`：原 13 人删掉末位备选"加拉赫"，同步 `description` 文本。
- 测试：`test_currency_wars_flexible_field.py` 新增"18 个攻略文件各 12 名唯一角色且都在角色表内"校验。

### 2.7 场满时出售备战席非攻略角色（12-16 追加，`0ccf9e4`，F29）

- **背景**（`SRA20261216.log`）：`sell_character()` 只在备战席达到 8 个时才出售；场上满员后备战席里的非攻略角色不会再上场（新来的攻略角色只会替换场上低优先级角色），会一直占着格子直到本局结束（例如黑天鹅 19:23 一直被留到任务停止）。
- 新增 `sell_in_hand_non_strategy_characters()`：`current_team_size >= max_team_size` 时，把备战席中不在 `strategy_characters` 的角色全部拖到出售区；未满员不卖（还能补人口）。
- 调用点：`game_loop()` 中 `place_character()` → `sell_character()` 之后、`battle()` 之前。
- 抽取 `_sell_characters()`：`_handle_sell_character()` 与新方法共用拖拽与状态更新逻辑；12-17 起常规出售规则改为只出售非攻略角色（见 §2.9）。
- 测试：新增 `tests/test_currency_wars_sell_non_strategy.py`（5 条：场满卖非攻略、未满不卖、全攻略不卖、攻略角色不自动出售、备战席全攻略时不 force 全卖）。

### 2.8 非攻略角色不再自动上场（12-16 追加，`0ccf9e4`，F30）

- **背景**（`SRA20261216.log`）：`place_character()` 前三轮不区分攻略/非攻略，非攻略角色按默认站位参与放置，未满员时会抢在攻略通用角色之前占空位（长夜月先补 `后台[2]`、火花再换下），满员时还会替换场上的同定位非攻略角色（罗刹 3 费换桂乃芬 1 费）。
- `place_character()` 前三轮（前台专用 → 后台专用 → 前后台通用）只处理 `strategy_characters` 中的攻略角色。
- 新增 `place_non_strategy_fillers()`：场上已满员（`current_team_size >= max_team_size`）直接跳过，不再自动上场；未满员时等攻略角色处理完，再按「前台位 → 后台位」用非攻略角色补空位（保留开局初始非攻略角色过渡人口的能力）。
- `_place_to_target(..., allow_replace=True)` 新增参数：`allow_replace=False` 时只补空位，目标区无空位直接返回，不进入替换分支。
- 与 F29 配合：满员后非攻略角色不再上场，随后由 `sell_in_hand_non_strategy_characters()` 在出战前卖掉备战席里的非攻略角色。
- 测试：新增 `tests/test_currency_wars_non_strategy_placement.py`（5 条：满员不上场、满员不替换非攻略、未满员仍可补空位、攻略通用角色优先于非攻略补位、满员时攻略角色仍可替换非攻略）；`tests/test_currency_wars_flexible_field.py` 的 `test_place_character_runs_flexible_pass` 补齐最小属性。

### 2.9 攻略角色不自动出售、同名不互相替换、3-7 前花光金币（12-17 追加，`790d8b8`，F29/F31/F06）

- **攻略角色不自动出售（F29 修订）**：`_handle_sell_character()` 不再执行「`stars >= 目标星级 且 is_placed` → 出售满足攻略要求的角色」分支，只出售非攻略角色；`sell_character()` 删除备战席满时的 `force=True` 全卖兜底，备战席满 8 且全是攻略角色时直接跳过。原因：同名角色共享 `Character` 单例，`is_placed`/`stars` 无法区分场上与备战席副本，会把 2 星绯英当成「已达标且已上场」误卖。
- **同名角色不互相替换（F31）**：新增 `_is_name_on_field()`；`place_character()` 四轮与 `place_non_strategy_fillers()` 跳过同名已在场的备战席副本；`_place_to_target()` / `place_flexible_field_character()` / `_park_flexible_character()` 的替换候选排除同名角色。约定不读取备战席星级，只按名字拦截（修复 1 星花火替换场上 2 星花火）。
- **3-7 前花光金币（F06 扩展）**：`game_loop()` 在 `shopping()` 前读取下一关卡；若开启 `stopBeforeFinalStage` 且为 3-7，则 `shopping(spend_all=True)` 跳过 `min_coins` 保留线，金币不足 4 才停，尽量花完后再停止任务。未开启停止时仍按 `min_coins` 保留金币。
- 测试：新增 `tests/test_currency_wars_same_name_guard.py`（3 条：同名不替换/通用角色同名不替换/满员替换候选排除同名）；`tests/test_currency_wars_sell_non_strategy.py` 改为断言攻略角色不被卖、全攻略满席不 force 全卖；`tests/test_cw_shopping_rush_level.py` 新增 `spend_all` 与默认保留线对比 2 条。

### 2.10 备战席幽灵槽位、通用角色按优先级替换、停止信号按正常停止（12-19 追加，F32/F33/F34）

- **备战席幽灵槽位（F32，`SRA20261219.log`）**：3 张火花（19:36:09）、星期日（19:48:14）、银狼LV.999（19:48:15）购买合成 2 星后，对应备战席槽位被游戏腾空，但 `get_in_hand_area(True)` 仍用 `rebuild=False`，OCR 读不到就保留旧缓存（19:37:34 保留幽灵火花；19:48:56/58 保留幽灵星期日与银狼，19:49:13 显示 4 人实际 2 人）。修复：`get_in_hand_area(force=False, rebuild=False)` 新增 `rebuild` 参数并透传；主循环每轮改为 `get_in_hand_area(True, rebuild=True)`，`_free_in_hand_index()` 补扫同样传 `rebuild=True`；整片备战席读不到时恢复快照防遮挡；出场区域仍保持 `rebuild=False`。
- **通用角色按优先级替换（F33）**：`place_flexible_field_character()` 满员候选由「只换非攻略角色」扩展为「非攻略角色优先，其次替换优先级更低的攻略通用角色（`on_off_field`）」，`on_field`/`off_field` 专用核心仍不可被替换；`place_character()` 第三轮按 priority 从高到低处理通用角色，避免低优先级先占位再被换一遍。攻略 `成就S2欢愉6` 的 `on_off_field` 顺序调整为 火花 → 绯英 → 千冶·刃 → 星期日 → 灵砂（灵砂作为第 7 位治疗备选），6 人口满员时绯英（91）可顶掉灵砂（88）。
- **停止信号按正常停止（F34）**：`_run()` 单独捕获 `ThreadStoppedError`，人工停止不再走 `except Exception`（不记 ERROR、不发「货币战争任务异常」邮件），按 `not _is_stop_requested()` 返回「已停止」。
- 测试：`tests/test_currency_wars_character_cache.py` 新增 4 条（部分槽位可识别时清幽灵、整片读不到恢复快照、最后一张同名副本合成进场上允许清空、默认 `rebuild=False` 保留缓存）；`tests/test_currency_wars_flexible_field.py` 新增 5 条（通用角色替换更低优先级通用角色、不替换更高优先级通用角色、不替换专用攻略角色、优先替换非攻略角色、第三轮按优先级排序）；`tests/test_currency_wars_pause.py` 新增 1 条（`ThreadStoppedError` 按正常停止）。

### 2.11 场上除首位攻略角色外星级达标后不再刷新商店（12-20 追加，F35）

- **背景**（`SRA20261220.log`）：2-5 之后场上除首位攻略角色银狼LV.999（目标 3 星）外，其余角色均已 2 星达标；但 2-6 / 2-7 / 3-1 / 3-2 购物仍反复按 `d` 刷新商店（2-6、3-1 各 2 次，2-7、3-2 各 3 次），买不到任何角色，白花刷新金币。
- `load_strategy()` 记录 `strategy_first_character`（`on_field` 第一项）；新增 `_strategy_stars_ready_except_first()`：场上攻略角色中除首位外至少存在 1 个，且全部 `stars >= strategy_characters[name]`。
- `shopping()` 新增 `skip_refresh = (not spend_all) and _strategy_stars_ready_except_first()`：为 True 时跳过纯冲级分支与普通分支的 `press_key('d')`；普通分支仍按 `f` 升级（`level < mid_level` 且本轮未购买），`spend_all=True`（3-7 前花光金币）不受影响。
- 测试：新增 `tests/test_currency_wars_shopping_star_ready.py`（9 条：首位排除、其他角色未达标、后台攻略角色、无其他攻略角色、跳过刷新、未达标仍刷新、跳过刷新仍升级、冲级分支跳过、spend_all 仍刷新）；`tests/test_cw_shopping_rush_level.py` 的 stub 补最小属性。

---

## 3. 兼容性与影响面

- 攻略 JSON 字段不变，仍是 `on_field` / `off_field` / `on_off_field` 等既有结构；用户自定义攻略若不足 12 人不受影响，`priority` 在 `load_strategy()` 时按新全局规则重算。
- CLI / HTTP / `--json` 接口协议与前端契约无变化。
- 缓存改为权威后，手动拖拽换人需经 `swap_character_between_areas()` 同步才会进缓存（符合设计）；状态重置仅在每局开始前发生。

---

## 4. 测试与验证

- 必跑集合：**175 passed**。
- 全量套件：**340 passed, 2 skipped, 1 deselected**（deselect 的是 `test_trailblaze_power_level_names_follow_interface_language` 俄语关卡名数据缺口，上游同样缺失；不 deselect 时为 1 failed）。
- 新增测试文件：`tests/test_currency_wars_character_state_reset.py`、`tests/test_currency_wars_character_cache.py`、`tests/test_currency_wars_flexible_field.py`、`tests/test_currency_wars_sell_non_strategy.py`、`tests/test_currency_wars_non_strategy_placement.py`、`tests/test_currency_wars_same_name_guard.py`。
- 修改测试文件：`tests/test_currency_wars_equipment_and_guard.py`、`tests/test_cw_shopping_rush_level.py`、`tests/test_currency_wars_flexible_field.py`、`tests/test_currency_wars_sell_non_strategy.py`。

---

## 5. 未涵盖的遗留问题（后续处理）

1. **同名角色共享 `Character` 对象**：`get_in_hand_area()` 不读备战席星级；已通过 F31 禁止同名替换、F29 停止自动出售攻略角色做兜底，但仍未按副本区分星级/状态（例如 2 星副本不会主动替换场上 1 星副本，需要靠游戏合成/人工处理）。
2. **第二局后台只识别 5 个槽位**：拖拽"完成"未生效，待查。
3. `tasks/currency_wars/shared_constants.py` 第 13–14 行注释仍暗示主任务按节点穿装备，待与实现对齐。
4. 刷开局模式 `notify` 置 `False`，99 局期间无完成通知。

---

## 6. 文档同步清单

- `docs/upstream-delta.md`：基准更新为 `upstream/main @ 21d02bf`（`v2.28.0`）；F06 补 3-7 前 `shopping(spend_all=True)`、勾选框位置与 `ThreadStoppedError` 处理；F12 补"扫描只刷新属性"与备战席 `rebuild=True`；F27 改为"刷新一次"；F28 更新 `place_character()` 三轮说明与通用角色替换规则；F29 改为攻略角色不自动出售；新增 F30（非攻略角色不自动上场）、F31（同名角色不互相替换）、F32（备战席幽灵槽位清理）、F33（通用角色按优先级替换通用角色）、F34（`ThreadStoppedError` 按正常停止）、F35（星级达标后不再刷新商店）、坑 #19（扫描读不到 ≠ 空位，含备战席例外），更新坑 #18；更新文件索引与测试期望数。
- `ChangeLog2.0.md`：同步全局优先级与 12 人攻略、缓存修复、`on_off_field`、跨局重置、纯冲级刷新一次、场满出售非攻略角色、非攻略角色不自动上场、攻略角色不自动出售、同名不互相替换、3-7 前花光金币、通用角色按优先级替换、备战席幽灵槽位、停止信号按正常停止、星级达标后不再刷新商店等用户可读条目。
