"""货币战争：常规与刷开局两条路径的收尾配置一致性。

回归点：刷开局曾经漏传 isPointRewardsEnabled，导致积分奖励已满时也不会跳过。
"""
from types import SimpleNamespace

from SRACore.models.tasks_config import TasksConfig
from tasks import CosmicStrifeTask as task_module
from tasks.CosmicStrifeTask import CosmicStrifeTask


def _config(reroll: bool, point_rewards: bool = True) -> TasksConfig:
    return TasksConfig(
        cosmicStrife={
            "enabled": True,
            "currencyWars.enabled": True,
            "currencyWars.mode": 0,
            "currencyWars.reroll.enabled": reroll,
            "currencyWars.pointRewards": point_rewards,
            "currencyWars.runtimes": 1,
            "currencyWars.username": "开拓者",
            "currencyWars.strategy": "template",
            "divergentUniverse.enabled": False,
        }
    )


def _fake_task_class(captured: dict):
    class FakeTask:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            captured["instance"] = self
            self.isPointRewardsEnabled = False

        def set_difficulty(self, value):
            pass

        def set_boss_name(self, value):
            pass

        def set_encounter_partner(self, value):
            pass

        def set_boss_affix(self, value):
            pass

        def set_invest_env(self, value):
            pass

        def set_invest_strategy(self, value):
            pass

        def apply_strategy_recommendations(self, configured=""):
            pass

        def apply_strategy_env_recommendations(self):
            pass

        def apply_strategy_partner_recommendations(self):
            pass

        def load_strategy(self, value):
            pass

        def set_overclock(self, value):
            pass

        def set_skip_options(self, **kwargs):
            captured["skip_options"] = kwargs

        def run(self):
            return True

    return FakeTask


def test_both_modes_pass_point_rewards_to_currency_wars(monkeypatch):
    """常规/刷开局都必须把积分奖励开关传给对局任务。

    刷开局改用属性赋值而不是构造参数：上游 RerollStart 的构造签名没有这个参数，
    传 kwarg 会在合并上游后直接 TypeError（20261125 报错）。
    """
    for reroll in (False, True):
        captured = {}
        config = _config(reroll, point_rewards=True)
        operator = SimpleNamespace(settings=SimpleNamespace())
        task = CosmicStrifeTask(operator=operator, config=config)

        fake = _fake_task_class(captured)
        # 常规分支直接用模块级符号；刷开局分支是函数内 import，两个模块都 patch
        monkeypatch.setattr(task_module, "CurrencyWars", fake, raising=False)
        monkeypatch.setattr("tasks.currency_wars.CurrencyWars", fake, raising=False)
        monkeypatch.setattr("tasks.currency_wars.RerollStart", fake, raising=False)

        assert task.run() is True
        # 上游 2.28 起刷开局是独立开关，不再占用 mode
        assert captured["skip_options"] == {
            "shop_refresh": False,
            "apply_strategy": False,
            "harvest_crystals": False,
            "equip": False,
        }, f"reroll={reroll} 未把高级跳过设置传给对局任务"
        if reroll:
            assert "isPointRewardsEnabled" not in captured, "刷开局不应再向构造参数传该开关"
            assert captured["instance"].isPointRewardsEnabled is True
        else:
            assert captured.get("isPointRewardsEnabled") is True, f"reroll={reroll} 未传积分奖励开关"
