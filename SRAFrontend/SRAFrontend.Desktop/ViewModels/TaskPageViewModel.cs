using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Avalonia.Platform.Storage;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using SRAFrontend.Data;
using SRAFrontend.Desktop.Controls;
using SRAFrontend.Desktop.Models;
using SRAFrontend.Desktop.Services;
using SRAFrontend.Models;
using SRAFrontend.Services;
using SukiUI.Controls;
using SukiUI.MessageBox;
using SRAFrontend.Localization;

namespace SRAFrontend.Desktop.ViewModels;

public partial class TaskPageViewModel : PageViewModel
{
    private readonly IBackendService _backendService;
    private readonly CacheService _cacheService;
    private readonly CommonModel _commonModel;
    private readonly ConfigService _configService;
    private readonly SettingsService _settingsService;

    private bool _isAccountTextBoxFocused;
    private TpTask[] _tpTasks = [];

    public TaskPageViewModel(
        CommonModel commonModel,
        ControlPanelViewModel controlPanelViewModel,
        ConfigService configService,
        CacheService cacheService,
        IBackendService backendService,
        SettingsService settingsService,
        CommandPaletteService commandPaletteService) : base(
        PageName.Task, "\uE1BC")
    {
        ControlPanelViewModel = controlPanelViewModel;
        _commonModel = commonModel;
        _configService = configService;
        _settingsService = settingsService;
        _cacheService = cacheService;
        _backendService = backendService;
        CurrentConfig = _configService.TasksConfig!;

        _cacheService.Cache.PropertyChanged += OnCachePropertyChanged;

        commandPaletteService.Register(
            new PaletteCommand("cw.importStrategy", "货币战争：导入攻略", PaletteCategory.Tools),
            () => InstallStrategyCommand.Execute(null));
        
        if (Cache.Strategies.Count == 0) _ = RefreshStrategies();
        // 攻略列表通常来自缓存、不会触发刷新，这里启动时先同步一次：
        // 旧版本可能把上一份攻略的推荐值存进了配置，界面必须与当前攻略文件保持一致。
        ApplyStrategyRecommendations(force: false);
        return;

        void OnCachePropertyChanged(object? _, PropertyChangedEventArgs args)
        {
            if (args.PropertyName != nameof(Cache.CurrentConfigIndex)) return;
            _configService.SwitchConfig(_cacheService.Cache.ConfigNames[_cacheService.Cache.CurrentConfigIndex]);
            CurrentConfig = _configService.TasksConfig!;
        }
    }

    [ObservableProperty]
    [NotifyPropertyChangedFor(
        nameof(CosmicStrifeConfig),
        nameof(MissionAccomplishedConfig),
        nameof(ReceiveRewardsConfig),
        nameof(StartGameConfig),
        nameof(TrailblazePowerConfig),
        nameof(SelectedGardenOfPlentyLevels1Index),
        nameof(SelectedGardenOfPlentyLevels2Index),
        nameof(SelectedPlanarFissureLevelsIndex),
        nameof(SelectedRealmOfTheStrangeLevelsIndex),
        nameof(SelectedStrategyInvestHint),
        nameof(AccountText))]
    private partial TasksConfig CurrentConfig { get; set; }

    [ObservableProperty] public partial bool IsTpTaskAutoDetect { get; set; }

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(EnableContextMenu))]
    public partial object? SelectedTaskItem { get; set; }

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(CurrentTpTaskLevels), nameof(CurrentTpTaskMaxSingleTimes))]
    public partial int SelectedTpTaskIndex { get; set; }

    public int SelectedGardenOfPlentyLevels1Index
    {
        get => TrailblazePowerConfig.GardenOfPlentyLevel1;
        set
        {
            TrailblazePowerConfig.GardenOfPlentyLevel1 = value;
            OnPropertyChanged();
        }
    }

    public int SelectedGardenOfPlentyLevels2Index
    {
        get => TrailblazePowerConfig.GardenOfPlentyLevel2;
        set
        {
            TrailblazePowerConfig.GardenOfPlentyLevel2 = value;
            OnPropertyChanged();
        }
    }

    public int SelectedPlanarFissureLevelsIndex
    {
        get => TrailblazePowerConfig.PlanarFissureLevel;
        set
        {
            TrailblazePowerConfig.PlanarFissureLevel = value;
            OnPropertyChanged();
        }
    }

    public int SelectedRealmOfTheStrangeLevelsIndex
    {
        get => TrailblazePowerConfig.RealmOfTheStrangeLevel;
        set
        {
            TrailblazePowerConfig.RealmOfTheStrangeLevel = value;
            OnPropertyChanged();
        }
    }

    [ObservableProperty] public partial TpTaskLevel? SelectedTpTaskLevel { get; set; }

    [ObservableProperty] public partial int TpTaskRunTimes { get; set; } = 1;

    [ObservableProperty] public partial int TpTaskSingleTimes { get; set; } = 1;

    // 副本与关卡名称已由后端按界面语言返回，这里只拼接展示格式
    public string[] TpTaskNames => [.. _tpTasks.Select(t => t.Name)];

    // _tpTasks 在后端就绪前为空，以下取值一律用 ElementAtOrDefault 兜底，避免绑定求值时抛越界异常
    public TpTaskLevel[] CurrentTpTaskLevels => _tpTasks.ElementAtOrDefault(SelectedTpTaskIndex)?.Levels ?? [];

    private static string LevelLabel(TpTaskLevel level) =>
        System.Globalization.CultureInfo.CurrentUICulture.Name == "zh-CN"
            ? $"{level.Name}（{level.Result}）"
            : $"{level.Name} ({level.Result})";

    // 下标对应 tasks/config/trailblaze_power.toml 中 subtasks 的定义顺序
    public string[] GardenOfPlentyLevels1 =>
        [Resources.NotSelectedText, .. (_tpTasks.ElementAtOrDefault(1)?.Levels ?? []).Select(LevelLabel)];

    public string[] GardenOfPlentyLevels2 =>
        [Resources.NotSelectedText, .. (_tpTasks.ElementAtOrDefault(2)?.Levels ?? []).Select(LevelLabel)];

    public string[] PlanarFissureLevels =>
        [Resources.NotSelectedText, .. (_tpTasks.ElementAtOrDefault(0)?.Levels ?? []).Select(LevelLabel)];

    public string[] RealmOfTheStrangeLevels =>
        [Resources.NotSelectedText, .. (_tpTasks.ElementAtOrDefault(4)?.Levels ?? []).Select(LevelLabel)];

    public int CurrentTpTaskMaxSingleTimes => _tpTasks.ElementAtOrDefault(SelectedTpTaskIndex)?.MaxSingleTimes ?? 1;

    // 任务清单里存的是历史名称，展示时按副本 id 重新取当前语言名称
    private string TaskListItemName(TrailblazePowerTaskItem item) =>
        _tpTasks.FirstOrDefault(t => t.Id == item.Id)?.Name ?? item.Name;

    public string TaskListText =>
        TrailblazePowerConfig.TaskList.Count == 0
            ? Resources.NoTasksMessage
            : string.Format(Resources.Culture, Resources.TaskSummaryFormat, string.Join(Resources.ListSeparatorText, TrailblazePowerConfig.TaskList.Select(TaskListItemName).Take(3)), TrailblazePowerConfig.TaskList.Count);

    public CosmicStrifeConfig CosmicStrifeConfig => CurrentConfig.CosmicStrife;
    public MissionAccomplishedConfig MissionAccomplishedConfig => CurrentConfig.MissionAccomplished;
    public ReceiveRewardsConfig ReceiveRewardsConfig => CurrentConfig.ReceiveRewards;
    public StartGameConfig StartGameConfig => CurrentConfig.StartGame;
    public TrailblazePowerConfig TrailblazePowerConfig => CurrentConfig.TrailblazePower;

    public string AccountText
    {
        get => _isAccountTextBoxFocused
            ? StartGameConfig.Username
            : $"{StartGameConfig.Username[..Math.Min(3, StartGameConfig.Username.Length)]}****{StartGameConfig.Username[^Math.Min(3, StartGameConfig.Username.Length)..]}";
        set
        {
            StartGameConfig.Username = value;
            OnPropertyChanged();
        }
    }

    private bool _suppressStrategySelectionSync;

    public int CurrencyWarsStrategyIndex
    {
        get => CosmicStrifeConfig.CurrencyWarsStrategyIndex;
        set
        {
            // 重建攻略列表时下拉框会把临时选中项（-1/0）写回，忽略掉，避免冲掉已选攻略
            if (_suppressStrategySelectionSync || value < 0) return;
            if (value == CosmicStrifeConfig.CurrencyWarsStrategyIndex) return;
            CosmicStrifeConfig.CurrencyWarsStrategyIndex = value;
            OnPropertyChanged();
            if (Cache.Strategies.Count == 0) return;  // 列表还没加载好，别把已保存的配置清空
            // 切换攻略后投资环境/投资策略完全跟随该攻略的推荐值：没有推荐就清空，
            // 不能保留上一份攻略的内容，否则界面上会看到「环境是A、策略是B」的混合旧值。
            ApplyStrategyRecommendations(force: true);
        }
    }

    /// <summary>把所选攻略的投资环境/投资策略同步到配置。</summary>
    /// <param name="force">true-用户刚切换攻略，无条件覆盖；false-启动加载时只覆盖没被手动改过的值。</param>
    private void ApplyStrategyRecommendations(bool force)
    {
        var strategy = Cache.Strategies.ElementAtOrDefault(CosmicStrifeConfig.CurrencyWarsStrategyIndex);
        if (strategy is null) return;
        CosmicStrifeConfig.CurrencyWarsStrategy = strategy.FileName;

        // 投资环境：多个候选以空格分隔，? 前缀表示软优先。
        var environments = strategy.RecommendEnvironments.Count > 0
            ? string.Join(" ", strategy.RecommendEnvironments)
            : "";
        var environmentAuto = CosmicStrifeConfig.CurrencyWarsRerollInvestEnvironmentsAuto;
        var environmentUntouched = environmentAuto.Length == 0  // 旧版本没有快照，按自动带入处理
            || CosmicStrifeConfig.CurrencyWarsRerollInvestEnvironments == environmentAuto;
        if (force || environmentUntouched)
        {
            CosmicStrifeConfig.CurrencyWarsRerollInvestEnvironments = environments;
            CosmicStrifeConfig.CurrencyWarsRerollInvestEnvironmentsAuto = environments;
        }

        // 投资策略：攻略按优先级分号分隔，这里合并为同一阶段的候选表。
        // 带入的候选统一加 ? 前缀：软优先，只影响三选一时的挑选，不强制刷开局。
        var investStrategies = BuildInvestStrategyText(strategy.RecommendInvestStrategies, soft: true);
        var strategyAuto = CosmicStrifeConfig.CurrencyWarsRerollInvestStrategiesAuto;
        var strategyUntouched = strategyAuto.Length == 0
            || CosmicStrifeConfig.CurrencyWarsRerollInvestStrategies == strategyAuto;
        if (force || strategyUntouched)
        {
            CosmicStrifeConfig.CurrencyWarsRerollInvestStrategies = investStrategies;
            CosmicStrifeConfig.CurrencyWarsRerollInvestStrategiesAuto = investStrategies;
        }

        OnPropertyChanged(nameof(SelectedStrategyInvestHint));
    }

    /// <summary>
    /// 把攻略里按优先级排列的投资策略（分号分隔）转成配置格式：同一阶段内用 | 分隔候选，越靠左越优先。
    /// </summary>
    /// <param name="soft">true 时给每个候选加 ? 前缀，表示软优先（不强制刷开局）。</param>
    private static string BuildInvestStrategyText(string? recommend, bool soft = false)
    {
        if (string.IsNullOrWhiteSpace(recommend)) return "";
        var names = recommend
            .Split(new[] { ';', '；', '\n', '\r' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(name => name.Trim().TrimStart('?', '？').Replace(" ", ""))
            .Where(name => name.Length > 0)
            .Distinct();
        var prefix = soft ? "?" : "";
        return string.Join("|", names.Select(name => prefix + name));
    }

    /// <summary>投资策略输入框的格式说明</summary>
    public string SelectedStrategyInvestHint
    {
        get
        {
            var recommend = Cache.Strategies
                .ElementAtOrDefault(CosmicStrifeConfig.CurrencyWarsStrategyIndex)?.RecommendInvestStrategies;
            return string.IsNullOrWhiteSpace(recommend)
                ? Resources.CurrencyWarsInvestStrategyHintPlain
                : Resources.CurrencyWarsInvestStrategyHintRecommended;
        }
    }

    public ControlPanelViewModel ControlPanelViewModel { get; }

    public bool EnableContextMenu => SelectedTaskItem is not null;

    public int CurrencyWarsModeIndex
    {
        get => CosmicStrifeConfig.CurrencyWarsMode;
        set => CosmicStrifeConfig.CurrencyWarsMode = value;
    }

    public Cache Cache => _cacheService.Cache;

    public void ToggleAccountTextFocus(bool isFocused)
    {
        _isAccountTextBoxFocused = isFocused;
        OnPropertyChanged(nameof(AccountText));
    }

    public async Task GetTpConfigAsync()
    {
        if (_tpTasks.Length > 0) return;

        try
        {
            // 页面加载时后端可能尚未就绪，命令无响应会返回空数组，
            // 此处重试约 3 秒覆盖 Python 后端冷启动，避免副本列表一直为空
            for (var attempt = 1; attempt <= 5; attempt++)
            {
                _tpTasks = await _backendService.GetTpConfigAsync();
                if (_tpTasks.Length > 0) break;
                if (attempt < 5) await Task.Delay(TimeSpan.FromMilliseconds(800));
            }
        }
        catch (Exception ex)
        {
            _commonModel.ShowErrorToast(Resources.StageConfigLoadFailedError, ex.Message);
            return;
        }

        if (_tpTasks.Length == 0)
            _commonModel.ShowErrorToast(Resources.StageConfigLoadFailedError, Resources.StageConfigBackendErrorMessage);

        OnPropertyChanged(nameof(TpTaskNames));
        OnPropertyChanged(nameof(CurrentTpTaskLevels));
        OnPropertyChanged(nameof(GardenOfPlentyLevels1));
        OnPropertyChanged(nameof(GardenOfPlentyLevels2));
        OnPropertyChanged(nameof(PlanarFissureLevels));
        OnPropertyChanged(nameof(RealmOfTheStrangeLevels));
        OnPropertyChanged(nameof(CurrentTpTaskMaxSingleTimes));
    }

    [RelayCommand]
    private async Task SingleTask(string taskName)
    {
        await ControlPanelViewModel.StartSingleTask(taskName);
    }

    [RelayCommand]
    private async Task RefreshStrategies()
    {
        try
        {
            var strategies = await _backendService.GetStrategiesAsync();
            var previousIndex = CosmicStrifeConfig.CurrencyWarsStrategyIndex;
            var previousFile = CosmicStrifeConfig.CurrencyWarsStrategy;
            // 清空/重建 ItemsSource 期间下拉框会写回临时的选中项，先屏蔽，避免误清空投资配置
            _suppressStrategySelectionSync = true;
            try
            {
                Cache.Strategies.Clear();
                foreach (var strategy in strategies)
                    Cache.Strategies.Add(strategy);
            }
            finally
            {
                _suppressStrategySelectionSync = false;
            }
            // 优先按文件名恢复上次选择的攻略（列表顺序可能变化），名字找不到再退回索引
            var restored = -1;
            if (!string.IsNullOrEmpty(previousFile))
            {
                for (var i = 0; i < Cache.Strategies.Count; i++)
                {
                    if (Cache.Strategies[i].FileName != previousFile) continue;
                    restored = i;
                    break;
                }
            }
            if (restored < 0)
                restored = previousIndex >= 0 && previousIndex < Cache.Strategies.Count ? previousIndex : 0;
            CosmicStrifeConfig.CurrencyWarsStrategyIndex = restored;
            OnPropertyChanged(nameof(CurrencyWarsStrategyIndex));  // 让下拉框重新按配置取选中项
            // 启动/刷新后把自动带入的旧值（例如旧版本按别份攻略保存下来的环境）对齐到当前攻略；
            // 同一份攻略（仅索引变化）则保留手动修改过的值。
            var current = Cache.Strategies.ElementAtOrDefault(restored);
            ApplyStrategyRecommendations(force: current is not null && current.FileName != previousFile);
        }
        catch (Exception ex)
        {
            _commonModel.ShowErrorToast(Resources.StrategyLoadFailedError, ex.Message);
        }
    }

    [RelayCommand]
    private async Task InstallStrategy()
    {
        if (App.TopLevelObject is null) return;
        var files = await App.TopLevelObject.StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = Resources.SelectStrategyFileText,
            AllowMultiple = false,
            FileTypeFilter = [new FilePickerFileType(Resources.JsonStrategyFileText) { Patterns = ["*.json"] }]
        });
        if (files.Count == 0) return;

        try
        {
            var result = await _backendService.InstallStrategyAsync(files[0].Path.LocalPath);
            if (result is not { Success: true })
            {
                _commonModel.ShowErrorToast(Resources.StrategyImportFailedError, result?.Message ?? Resources.BackendNotRespondingError);
                return;
            }
            _commonModel.ShowSuccessToast(Resources.StrategyImportedMessage, result.Message);
            await RefreshStrategies();
        }
        catch (Exception ex)
        {
            _commonModel.ShowErrorToast(Resources.StrategyImportFailedError, ex.Message);
        }
    }

    /// <summary>
    /// 打开攻略目录，方便直接编辑/替换 JSON。目录归属后端，这里按后端读取攻略的顺序定位：
    /// 自定义后端工作目录 → 程序当前目录 → 程序根目录 → 逐级向上回溯（开发时在 bin/Debug 下）。
    /// </summary>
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

    private string? ResolveStrategiesDirectory()
    {
        foreach (var root in EnumerateBackendRoots())
        {
            if (string.IsNullOrWhiteSpace(root)) continue;
            var candidate = Path.Combine(root, "tasks", "currency_wars", "strategies");
            if (Directory.Exists(candidate)) return candidate;
        }

        return null;
    }

    private IEnumerable<string> EnumerateBackendRoots()
    {
        // 自定义后端的工作目录就是后端进程的根，优先按它定位
        var customWorkingDirectory = _settingsService.Settings.Advanced.CustomBackendWorkingDirectory;
        if (!string.IsNullOrWhiteSpace(customWorkingDirectory)) yield return customWorkingDirectory;
        yield return Environment.CurrentDirectory;
        yield return DataPath.AppRoot;

        var directory = new DirectoryInfo(DataPath.AppRoot);
        while (directory?.Parent is { } parent)
        {
            directory = parent;
            yield return directory.FullName;
        }
    }

    [RelayCommand]
    private async Task SelectedPath()
    {
        if (App.TopLevelObject is null) return;
        var files = await App.TopLevelObject.StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions());
        if (files.Count == 0) return;
        StartGameConfig.GamePath = files[0].Path.LocalPath;
    }

    [RelayCommand]
    private void DeleteSelectedTaskItem()
    {
        if (SelectedTaskItem is TrailblazePowerTaskItem item) TrailblazePowerConfig.TaskList.Remove(item);
    }

    [RelayCommand]
    private async Task ShowTaskListControl()
    {
        var taskListControl = new TpTaskListControl
        {
            DataContext = this
        };
        await SukiMessageBox.ShowDialog(new SukiMessageBoxHost
        {
            Content = taskListControl
        });
        OnPropertyChanged(nameof(TaskListText)); // 窗口关闭时更新显示文本
    }

    [RelayCommand]
    private async Task ShowAddTaskControl()
    {
        var result = await SukiMessageBox.ShowDialog(new SukiMessageBoxHost
        {
            Content = new TpAddTaskControl { DataContext = this },
            ActionButtonsPreset = SukiMessageBoxButtons.ApplyCancel
        });
        if (result is SukiMessageBoxResult.Apply) AddTaskItem();
    }

    private void AddTaskItem()
    {
        if (SelectedTpTaskLevel is null)
        {
            _commonModel.ShowInfoToast(Resources.InfoText, Resources.StageRequiredMessage);
            return;
        }

        TrailblazePowerConfig.TaskList.Add(new TrailblazePowerTaskItem
        {
            Name = _tpTasks[SelectedTpTaskIndex].Name,
            Id = _tpTasks[SelectedTpTaskIndex].Id,
            Level = SelectedTpTaskLevel.Id,
            LevelName = SelectedTpTaskLevel.Name,
            Count = TpTaskSingleTimes,
            RunTimes = TpTaskRunTimes,
            AutoDetect = IsTpTaskAutoDetect
        });
    }
}
