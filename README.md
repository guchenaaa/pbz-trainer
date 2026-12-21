# 影之刃零 修改器 v2.4

> 作者：信仰小猪　未经许可禁止私自售卖

适配《影之刃零》（Phantom Blade Zero，单机）的 UE4SS Lua 模块 + Python 外部管理器。
进程：`PBZ.exe`，Windows x64。字段路径来自公开实测（Steam build 26266538 / 26367565，本机为 `CL-302256_JKS-17280`）。

## 本机安装位置

- 游戏：`D:\BaiduNetdiskDownload\Phantom Blade Zero\Phantom Blade Zero\platform\steam\PBZ.exe`
- loader：`...\platform\steam\dwmapi.dll` + `...\platform\steam\ue4ss\`（UE4SS 3.0.1 + PR #1484 配置）
- 模组：`...\platform\steam\ue4ss\Mods\PBZTrainer\Scripts\main.lua`（v2.4.0）
- 管理器：[manager.py](manager.py)，`settings.json` 已指向 `...\PBZTrainer\runtime`
- 进阶页面：[pages_advanced.py](pages_advanced.py)、[pages_weapons.py](pages_weapons.py)、[pages_esp.py](pages_esp.py)；名称/敌人/武器数据在 `data\` 下（来自游戏内 DataTable 与本地化表导出）
- 启动：`python manager.py`（先重启游戏加载新版 main.lua）

## 通信文件（runtime 目录）

| 文件 | 方向 | 内容 |
|---|---|---|
| `config.json` | 管理器 → 模组 | 开关、属性锁、物品/玩家操作队列、扫描请求、自动弹反参数 |
| `telemetry-<session>.jsonl` | 模组 → 管理器 | 每 200ms 一条：血量/杀气/暗源/精纯杀气、13 项属性、金币、位置、药品、Boss、弹反统计 |
| `inventory.json` | 模组 → 管理器 | 背包全部条目（id、名称、数量、类型、材料类型） |
| `actors.json` | 模组 → 管理器 | 场景 Actor 列表（类名、描述、坐标、距离），供世界传送用 |
| `discover.txt` | 模组 → 管理器 | 所有 PBZ 类、属性、函数与子系统实例，供继续接入高级模块 |
| `attrs.txt` | 模组 → 管理器 | AttributeSetBase 全部属性与数值（用于映射未知名） |
| `parry-cmd.txt` | 模组 → 管理器 | 自动弹反/闪避指令，管理器按毫秒排程按键 |
| `rpc.json` / `rpc_result.json` | 双向 | v2.4 通用调用通道：describe_class / list_objects / inspect / inspect_all / call / eval |

## v2.4 的通用 RPC 通道

`rpc.json`（单条请求，带递增 `seq`）由模组在游戏线程执行，结果写回 `rpc_result.json`。
可用 `tools/rpc.py` 直接调用，无需再改模组或重启：

```powershell
python tools\rpc.py describe --class PBZAchievementSubsystem
python tools\rpc.py list --class PBZQuest --limit 50
python tools\rpc.py inspect --object '{"kind":"class","name":"PBZAchievementSubsystem"}' --path Save
python tools\rpc.py call --object '{"kind":"pawn"}' --func K2_GetActorLocation
python tools\rpc.py call --object '{"kind":"class","name":"PBZAchievementSubsystem"}' --func GetAllAchievementIDs
python tools\rpc.py eval --code 'return 1 + 1'
```

对象定位：`pc` / `pawn` / `class` / `path` / `world` / `gameinstance` / `gamemode` / `gamestate` / `engine` / `handle`，以及 `prop`（从基对象按点路径取属性）。
参数类型：`number` / `int` / `float` / `bool` / `str` / `name` / `path` / `class` / `struct` / `handle`。
`eval` 在游戏线程执行任意 Lua，可访问 `PBZ.safe/isValid/plain/resolve/runtime/log` 等助手和 UE4SS 全局 API；返回的数组/映射/对象/结构体会被统一序列化。

## 已实现

- **角色属性（13 项）**：生命值、生命上限、攻击力、杀气、杀气上限、破甲力、杀气回复、暗源、暗源上限、步行/慢跑/冲刺/蹲行速度。逐项锁定，值为 `-1` 时锁到上限（对有上限属性生效），其他数字固定。另有精纯杀气（`spirit`）用于“无限精纯杀气”。杀气回复已映射到 `ShachiRegen`；破甲力在 `AttributeSetBase` 中没有单独字段，暂显示 `--`，后续从武器数据计算。
- **金币（意识尘埃）**：读当前值，设为 / 增加 / 减少，走游戏自身的 `ChangeDustNum`。
- **物品**：读取背包全部条目，按名称搜索；分类可按材料、武器、防具、药品、记忆之花（名称/材料类型过滤）；通过游戏自身的 `AddPropsToBackPack` / `RemovePropsFromBackPack` 修改数量；“全部材料补满”把所有材料类型 1-7 的目标数量写满；物品页新增“全部物品补满”，按 `fill` 目标值把所有已拥有可编辑物品排队设满（点击后先显示件数与目标值并二次确认；单元测试验证筛选、排队与取消）。右侧还有“按 ID 添加未拥有物品”（物品 ID + 数量 + 添加，走 `IsValidItemID` + `AddPropsToBackPack`）；已实测 `Item_002` 由 0 加到 1 后再设回 0。
- **物品图鉴**：新增“物品图鉴”页，`data\item_catalog.json` 由 `DT_InventoryData` 的 IntegrationItemID / Item_Common / Item_Piece 关系加运行期背包 ID 生成，并用 `IsValidItemID` + `GetPropData` 校验（640 条）。支持搜索、按“有名称 / 材料 / 道具 / 书籍 / 书页 / 回忆 / 其他”筛选、按数量添加选中物品，以及“批量添加图鉴物品（每种 1 个，需确认；勾选“含无名称条目”后把无名称条目也纳入批量队列，未勾选时只添加名称完整的条目）”。批量添加按每批 40 个分块执行并显示进度，单批失败会中止并请求刷新；分块/完成/中止逻辑已用桩测试验证。
- **药品**：药瓶不消耗（持续补满上下药槽）；增加药品额外使用次数（`MedicineExtraUsage`）。
- **战斗**：自动弹反/闪避（右键格挡、Shift 闪避，只在游戏前台按键；提前量可调，按游戏慢动作校正）；攻击倍率、受到伤害倍率（缩放 Attack/ShachiAttack 与各 TakenReductionMultiplier_* 属性）。
- **移动**：飞行/穿墙（`MovementMode=Flying` + 关碰撞）、移动速度倍率；保存当前位置、传送、撤销上次传送。
- **显示**：游戏速度倍率（`SetGlobalTimeDilation`，游戏慢动作后自动补回）；FOV 覆盖（30-130，`PBZPlayerCameraManager:GetCurrentActivateCameraComponent().CurrentFocalLength` 按 `Filmback.SensorWidth` 换算，管理器每 250ms 心跳写入 `runtime\fov_override.txt`，游戏内 16ms 循环持续覆盖；管理器停止后约 8 秒自动恢复动态视野。实测 75 → 89.5 → 75.8）。
- **自动拾取（试验）**：管理器“常用 → 物品”新增开关；游戏内 16ms 循环每约 0.5 秒扫描 `FindAllOf("PBZPickupActor")` 并把 `bAutoPickup` 设为 true，管理器心跳写 `runtime\autopickup.txt`。当前场景没有 `PBZPickupActor`，控制文件写入已验证，游戏内实际拾取效果待有掉落物时验证。
- **自动 QTE（试验）**：管理器“常用 → 战斗”新增开关；游戏内 16ms 循环每约 0.5 秒扫描 `PBZQTEObject` / `_Hold` / `_Pressed`，发现活动对象后调用 `pc:FinishQTEObject(o)`，每个对象只调用一次；控制文件 `runtime\autoqte.txt`。循环启动/停止与心跳写入已实测，实际 QTE 场景下的效果待验证。
- **自动处决（试验）**：管理器“常用 → 战斗”新增开关；遥测 `combat.inCombat` 或 `boss.active` 为真且游戏位于前台、遥测在 2 秒内时，每 250ms 向游戏按一次交互键 E（默认键位）；脱战、游戏失焦或遥测过期时不按键。不是调用 `SimpleExecution`，实际处决效果需要在破防提示出现时验证。
- **自动连招（试验）**：管理器“常用 → 战斗”新增开关；同样的战斗状态门槛下每 250ms 发送一次鼠标左键按下/释放（默认轻攻击），按住 35ms；默认键位轻攻击=鼠标左键。脱战、失焦、遥测过期或关闭时不点击。
- **自动功能诊断 / 状态**：战斗页实时显示自动处决、自动连招的开关状态、已发送次数及当前“战斗中 / 脱战待命 / 遥测过期待命 / 游戏非前台”；另提供“检查当前掉落物”（`FindAllOf("PBZPickupActor")`）与“检查当前 QTE 对象”（`PBZQTEObject` / `_Hold` / `_Pressed`）按钮，只读显示当前对象数量、可拾取/已标记自动数量及样本 ItemId。
- **Buff 管理**：新增“Buff管理”页面，数据来自 `data\buff_catalog.json`（`DT_BuffStatus` 共 127 行，101 行有 GE 类，快照中 15 个 GE 类已加载）。支持搜索、按“已加载 / 增益 / 减益”筛选、查看行号/路径；“应用选中状态”调用 `pawn:ApplyGameplayEffect(Class)`，“移除选中状态”调用 `ASC:RemoveActiveGameplayEffectBySourceEffect(Class, ASC, -1)`，层数用 `ASC:GetGameplayEffectCount(Class, ASC, false)` 读取；页面还提供“查询层数/激活数”（`GetActiveEffects` 返回值数量）与“刷新已加载类”（`ForEachUObject` 实时扫描）；只使用运行期已加载的类，不解析或加载 SoftClass。已在当前存档实测药品增益 `GE_Medicine_Buff_08_Sub_01_C`：层数 0 → 应用后 1 → 移除后 0，游戏无崩溃。未加载的 86 个类仍需游戏自然加载。新增“查看当前激活状态”弹窗：读取 `ASC.ActiveGameplayEffects.GameplayEffects_Internal`，显示当前激活 GE 的类名、层数、持续时间（负数显示 ∞）和抑制标记，可按“全部 / 临时效果 / 永久被动”筛选，并支持按 GE 类移除当前激活效果（带确认）；筛选逻辑已用桩测试验证；弹窗顶部“清除全部临时”按钮会先确认，再只移除持续时间 >= 0 的临时效果（永久被动、装备/天赋/记忆之花效果不会处理），其代码生成、回调与实机清除已测试：39 个永久激活效果时临时应用药品增益（计数 0→1），执行清除临时后 removed=1、failed=0，剩余 39 个永久 / 0 个临时，无崩溃；当前存档已实测读取到 23 个激活效果（含装备 / 天赋 / 记忆之花被动），按类移除路径沿用已验证的 `RemoveActiveGameplayEffectBySourceEffect`。
- **世界传送**：扫描场景 Actor 列表（名称/类/距离），传送到选中对象；手动坐标传送；3 个存档位置。
- **探测**：扫描 PBZ 类、属性、函数与子系统实例；按关键词筛选显示；一键打开 `discover.txt` / `attrs.txt` / `UE4SS.log`。
- **热键**：Ctrl+F1 锁血、Ctrl+F2 无限杀气、Ctrl+F3 无限暗源、Ctrl+F4 无限精纯杀气、Ctrl+F5 自动弹反、Ctrl+F6 自动处决、Ctrl+F7 自动连招、Ctrl+F8 自动拾取、Ctrl+F9 自动 QTE。
- **成就管理**：66 个成就的中文名与描述（来自游戏内 `DT_LocTable`），多选解锁、移除、解锁全部；移除同时清理本地 `UnlockedIds` 与 Steam 缓存进度。
- **任务管理**：列出当前任务（`PBZNarrativeComponent.GetQuests`），显示名称/状态/类型/分支数；列表读取与 `FinishQuest(QuestClass, true)` 完成按钮均已实测（“攻击”任务完成后刷新为 ✔）。另新增“完成全部未完成任务”按钮，会按每个未完成任务排队调用同一 `FinishQuest`；离线桩验证了筛选和句柄队列（当前活跃任务 0，实机没有任务可点）。“完成所选任务”和“完成全部未完成任务”提交前也会弹出确认框。任务页支持按任务名称/键/标签搜索，并可按“全部 / 进行中 / 已完成”筛选。
- **任务分支（新增）**：任务页右侧新增分支列表与“完成所选分支 / 完成全部分支”按钮；读取 `PBZQuest.Branches` 的 `ID`、`FlowLocDesc.Key`、`FlowLocTarget.Key` 与 `GetBranchState()`，完成时调用 `comp:FinishQuestBranch(q:GetClass(), {BranchID}, true)`。分支读取已实机验证；`FinishQuestBranch` 调用已在已完成的教学任务 `Tutorial_Quest_Attack_0` 的分支上验证（状态 2→2、任务仍为完成、无报错）。页面现在显示分支状态（未激活/进行中/已完成），会跳过已完成分支，批量完成只提交未完成分支，并在提交前弹出确认框；对活跃未完成分支的实机完成仍待验证（避免改动当前进度）。分支完成、任务完成和重置/重新开始前会自动创建 `pre-quest-*` 存档快照；备份失败时中止任务修改。
- **外观解锁**：读取 `PBZAppearanceComponent` 的已拥有/未解锁套装并映射中文名；列表读取、`UnlockOutfit`、`EquipOutfit(id, false)` 已实测（风雪可装备，当前外观随刷新变化）。`RevokeOutfit` 实测返回 false（不能用来卸下当前外观），页面按钮已改为“装备选中 / 装备默认”，装默认即恢复默认外观。
- **装备强化**：读取 `PBZBackPackSubsystem` 已拥有的主武器/杀气武器及等级，使用 `UpgradeWeapon(WeaponID, IsNormalWeapon, UpgradeLevel)` 升级；**第三个参数是“升多少级”而不是目标等级**，界面按目标等级算出增量。现在也读取 `GetAccessoryInfos()` 的已拥有饰品（`AC_...`）及 `CurrentLevel` / `GetAccessoryMaxRefineLevel`，名称通过 `accessory_zh.json` + `loc_zh.tsv` 映射；使用 `UpgradeAccessory(AccessoryID, UpgradeLevel)`，按差值调用。已实测：AC_Attack（筋力绑带）与 AC_Loot（聚宝盆）从 0/1 升到 1/1；Tang Lv.1→3、WoodenSwordHun Lv.1→30。武器铸魂读取 `IsWeaponSnapSouled` / `IsWeaponSnapSoulProgressComplete`，使用 `SnapSoulWeapon(WeaponID, IsNormalWeapon)`；已实测 Tang、WoodenSwordHun 铸魂成功，列表显示 `[已铸魂]`，并有“全部武器铸魂”入口。新增顶部“全部装备满级+铸魂”按钮，排队调用已验证的主武器/杀气武器/饰品满级和全部铸魂。
- **物品名称本地化**：物品列表优先把 `name`/`id` 用 `loc_zh.tsv` 转中文，其次用 `inventory_zh.json` 的 `iid→中文` 兜底；搜索、筛选、排序和详情都改用显示名。
- **武器中文名**：通过 `GetMainWeaponTableData` / `GetShaqiWeaponTableData` 读取 `WeaponName.Key`（`Weapon_000/001/002/022`），再用 `loc_zh.tsv` 映射；已实测显示 木制黑伤、黑伤、残钢刃、黑伤双刃。
- **角色信息 / Hun 形态**：`PBZAppearanceComponent.CharacterId` 当前为 `Hun`；`EPBZHunType` 仅含 `NormalHun`（0）、`SequenceHun`（1）。角色页新增 NormalHun / SequenceHun 模型形态按钮，调用 `PBZAppearanceComponent.SetHunType`；已实测 0→1→0 可恢复。该按钮只切换 Hun 的模型形态，不是多角色切换；本构建未找到第二个可玩角色接口。
- **角色附身 / 模型切换（实验）**：角色页新增“角色附身”区域，可扫描已加载角色类、生成并附身、恢复 Hun；实现为 `World:SpawnActor(Class, Loc, Rot)` 然后用 `PlayerController:Possess(actor)` 切换 Pawn，恢复时重新 Possess 原始 `BP_Renewal_Hun_C` 并销毁替身。已实测 `BP_NPC_Narrative_C`：生成、附身成功（Pawn 切到 NPC），恢复成功（`destroyed=true`，最终 Pawn 回到 `BP_Renewal_Hun_C`），无崩溃。附身角色可能没有完整玩家技能/界面，属于实验性角色模型切换，不等同官方多角色切换。
- **技能 / 能力**：读取 `PBZAbilityNodesManager` 的 5 组共 32 个节点（黑石 8、杀气琥珀 8、记忆之花 8、榕树之心上/下各 4），通过 `PBZAbilityNodesComponent.IsActivateAbilityNode` 读取状态，`GetAbilityTableNodeData` 读取中文名称/描述/最高等级。支持“激活 / 满级选中”“取消选中”“激活全部（满级）”“重置全部”；ASC 取玩家自己的 `PBZAbilitySystemComponent`。实测 `HeiShi3` 开关、`ActivateAllNodes` 32 个全部激活、`DeactivateAllNodes` 后恢复原有 4 个节点，意识尘埃不变。左侧“记忆之花”入口现在打开此页并按“记忆之花”组筛选。
- **生物召唤 / Boss 挑战（安全版：场景拉取）**：已导出 `DT_CodexEnemyDataTable` 的 177 条敌人数据（102 普通 + 75 Boss，中文名）并做了选择页。选中敌人后，RPC 扫描 `FindAllOf("Actor")`，找当前场景中同类型的最近存活敌人，用 `K2_TeleportTo` 拉到玩家面前；不生成新对象，不做类/资产加载。**已实测**：把一只 `BP_Monster_MaleThug_Sword_Blue_C`（暴徒）拉到玩家前方约 297 单位，游戏未崩。真正生成新对象在本机构建上试过的入口（`PBZCheatManager`、`PBZSpawnSubsystem` CDO 的 `GetNPCClassByName`、BP 类名/类路径加载）全部触发 UE4SS Fatal Error，已停用。 新增强制生成入口“直接生成（实验，需类已加载）”：通过 `World:SpawnActor(Class, Location, Rotation)` 创建新 Actor；类对象只从 `ForEachUObject` 的运行期已加载类中查找，不做类名/路径加载。已用当前已加载的 NPC 类 `BP_NPC_GuiFengKe_C`、敌人类 `BP_Monster_BombManRespawn_C` 和 Boss 类 `BP_Monster_MoTian_C` 实机验证生成成功并可销毁；未加载的敌人类/Boss 类仍需先在对应场景中被游戏加载。召唤页还提供“已加载角色类”输入框和“按类名生成”，可手动填写 BP 类名（例如 BP_NPC_GuiFengKe_C）；类不在运行期已加载类中时会返回类未加载错误。
- **召唤页场景标记**：新增“扫描场景”按钮和“场景内”筛选；`actors.json` 扫描结果会把当前场景中存在的类型在列表里标成 `[场景×N]`，并刷新 `场景内 N 类` 计数。实测当前归档扫描到 6 类敌人（暴徒×4、投掷暴徒×2、长枪暴徒×2、双斧暴徒×1、疯妇×3、双镐疯妇×2）。这条扫描只走已验证的 `FindAllOf("Actor")` 接口。
- **ESP 叠加层 + 小地图**：ESP 开启时通过一次 RPC eval 在游戏内启动 16ms 数据循环：缓存相关 Actor 引用，约每 4 秒（`os.time`）分 120 个/批重扫场景，每 16ms 更新位置/HP/相机并写 `runtime\esp3.json`；管理器每 16ms 读取，只在文件更新时重绘（实测约 35Hz，当前场景约 97 个相关 Actor）。旧的“管理器每 1.2 秒请求 FindAllOf 全场景 1500 Actor”路径已移除。关闭 ESP 时写 `esp3_control.txt` 心跳为 0，循环停止写入。绘制：敌人红框+血条+中文名/距离、NPC 绿点、任务/机关黄点、物品/铃铛紫点、右上角 100m 雷达。敌人类名来自 `DT_CodexEnemyDataTable`。实机截图验证通过（`analysis\esp_shot2.png`）。

- **存档备份 / 还原（新增）**：新增“存档备份”页面，自动定位 `<游戏目录>\ProjectPBZ\Saved\SaveGames`；备份保存在程序目录 `backups\saves\`；支持立即备份、查看备份列表与大小、打开存档/备份目录、删除选中备份（需确认且仅允许删除备份目录内的备份，不会触碰当前存档）。还原前会检查 `PBZ.exe` 是否在运行，要求完全退出游戏并自动创建 `pre-restore-*` 安全备份，再覆盖存档目录。管理器每次启动时会自动创建 `auto-时间戳` 备份并只保留最近 10 份 auto 备份；启动自动备份、列表、还原与安全备份流程已在临时目录桩测试验证。新增“还原最近任务快照”：按目录修改时间选取最新 `pre-quest-*` 快照，要求游戏退出后确认还原；快照选择逻辑已桩测试。

## 已停用 / 已知崩溃点

- 直接访问 `pc.CheatManager` 在本机构建会让游戏进入 Fatal Error，因此“装备强化 / 一键”页面入口已撤回，相关 `PBZCheatManager` 一键功能（全部满级、全部铸魂、获得全部物品等）暂不可用。
- 对 `PBZSpawnSubsystem` 的 CDO 做类反射（`ForEachFunction` / `GetSuperStruct` / `GetFunctionFlags`）会让游戏进入 Fatal Error；召唤/Boss 的生成入口暂停从这条线接，改用不触碰该类反射的路线。
- 用 UE4SS 查/加载 Blueprint 类也会崩溃：`FindFirstOf("BP_Monster_*_C")`、`FindObject("BlueprintGeneratedClass", "BP_*_C")`、`StaticFindObject` / `LoadAsset` 指向 BP 类对象路径，分别触发 `UE4SS.dll+0x2BE3E7` / `+0xB0B98E` 的 Fatal Error。不要再用类名或类路径做加载。
- 任何返回 `UClass` 的游戏函数（如 `GetNPCClassByName`、`GetMedicineEffect`）以及尝试解析/加载 GameplayEffect 类的路径，都会触发 `+0xB0B98E`；Buff 管理不再通过这类路径获取 GE 类，只查找运行期已经加载的类对象。
- `DT_BuffStatus` 行结构已确认（`PBZBuffStatusRow`：`GameplayEffectClass` / `UpgradeToGE` 为 SoftClass，另有 `ChargeID`、`Icon`、`StackIcons`、`bIsDebuff`、`DisplayType`、`DisplayGroup`、`DisplayPriority`、`UpgradeToChargeID`）；但读取 `GameplayEffectClass` 软引用并解析类时同样触发 `+0xB0B98E`，因此 Buff 应用/移除在当前 UE4SS 上无可行路径。
- 已验证可安全读取的软引用路径：DataTable 行 `EnemyClass` 是 `TSoftObjectPtr`，`GetObjectID()` 返回 `FSoftObjectPath`，其 `GetAssetPathName()` 能拿到类路径（例如 `/PBZCombatAsset/ActorData/Mobs/.../BP_Monster_..._C`）；`FindAllOf("Actor")` + `actor:GetClass()` 也一直安全（ESP 正在用）。但两者得到的类对象不能再交给 `LoadAsset`/`StaticFindObject` 解析。
- 查找 `PBZCombatUtils` 的类/CDO 对象（`StaticFindObject` / `FindFirstOf`）会触发 `+0x2BE3E7`；原本想接的 `SimpleExecution` 自动处决入口因此暂停。后续不要再用 `FindFirstOf` 探测未验证的类名。
- 2026-12-19 21:26:37 对玩家 `PBZAbilitySystemComponent` 的类继承链调用 `ForEachFunction` 做函数签名探测，再次触发 Fatal Error；已重启游戏并停止该类反射。不要对 ASC/Execution 等组件的类链做 `ForEachFunction` 探测。
- 调用 `UKismetTextLibrary.Conv_TextToString` 转换成就 FText 会崩溃；成就中文名改为从导出后的本地化表 `data\loc_zh.tsv` 离线解析。
- 管理器/RPC 回调在游戏进程退出后不再推进；探测某些未知接口（`PBZCheatManager`、生成子系统 CDO 的进一步调用）曾导致游戏退出，相关入口暂停使用。
- RPC 在游戏失去焦点、窗口被遮挡或进入暂停状态时也会不推进；超时如果没有产生新的 `crash_*.dmp`，先确认游戏窗口是否在前台，不要直接判定为崩溃。

## 崩溃转储分析（2026-12-19）

`ue4ss\crash_*.dmp` 里的崩溃全部是 `EXCEPTION_ACCESS_VIOLATION (0xC0000005)`，异常地址都在 **UE4SS.dll** 内，不是 PBZ.exe 自身逻辑：

| 转储时间 | UE4SS.dll 偏移 | 触发操作 |
|---|---|---|
| 00:52:54、00:55:34 | `+0x2E60C2`，读 `0x40` | 对 `PBZSpawnSubsystem` CDO 做 `ForEachFunction` / `GetSuperStruct` / `GetFunctionFlags` 反射 |
| 20:33:30、20:34:51、20:36:23 | `+0x2BE3E7`，读 `0x10` | 访问 `pc.CheatManager` |
| 20:20:01、20:21:34 | `+0x2DB4D1`，读 `0x70` | 早期成就批量反射调用 |
| 20:23:11 | `+0xB630AB`，读 `0x70` | 早期 FText 转换探测 |
| 01:25:05 | `+0x2BE3E7`，读 `0x10` | 按 BP 类名 `FindFirstOf` 并读类 |
| 01:26:07 | `+0xB0B98E`，读 `0x10` | `FindObject("BlueprintGeneratedClass", BP类名)` |
| 01:29:04 | `+0xB0B98E`，读 `0x10` | `StaticFindObject` / `LoadAsset` 加载 BP 类对象路径 |
| 01:31:32 | `+0xB0B98E`，读 `0x10` | `PBZSpawnSubsystem` CDO 调用 `GetNPCClassByName`（内部解析 BP 类） |
| 01:44:09 | `+0xB0B98E`，读 `0x10` | 探测药品效果（`GetMedicineEffect` / 药品相关返回类调用） |
| 19:23:48 | `+0xB0B98E`，读 `0x10` | 读取 `DT_BuffStatus` 行的 `GameplayEffectClass` 软引用并解析 GE 类 |
| 19:33:44 | `+0x2BE3E7`，读 `0x10` | 查找 `PBZCombatUtils` 类/CDO（`StaticFindObject` / `FindFirstOf`），尝试接自动处决 |

结论：这些崩溃来自 UE4SS 反射/类加载 API 在该游戏上的空指针缺陷；管理器现有页面不再调用上述路径。后续不要用 `FindFirstOf`/`FindObject`/`StaticFindObject` 探测未知类。重开游戏前如 `runtime\rpc.json` 有残留，工具/管理器会清掉，避免启动时重放旧请求。

## 待接入

以下按截图规划但还没有完成（入口仍是“探测 / 高级”或尚未实现）：

- Buff 管理：可应用/移除/查询已加载的 Buff、刷新已加载类、查看并移除当前激活效果；快照中仅 15/101 个 GE 类已加载，未加载的类仍需靠游戏自然加载
- 多角色切换：未找到第二个官方可玩角色接口；角色页已有 NormalHun / SequenceHun 形态切换和“角色附身（实验）”（通过 `World:SpawnActor + PlayerController:Possess` 控制已加载角色 Actor，已实测 `BP_NPC_Narrative_C` 附身并恢复 Hun，但被附身角色可能没有完整玩家技能/UI）
- 任务重新开始 / 阶段级回退：新增“重新开始所选任务（实验）”（`BeginQuestAndRandomBranch`，自动备份 `pre-quest-restart-*`）与“重置叙事（全部任务，实验）”（`ResetNarrativeComponent`，自动备份 `pre-quest-reset-*`）按钮，提交前确认；均未实机执行。任务/分支操作前也会自动创建 `pre-quest-*` 快照，可在存档页用“还原最近任务快照”做退出游戏后的快照回退（未实机执行）；真正的游戏内阶段级回退仍未实现
- 自动处决仅提供“战斗中自动按 E”的试验开关（`PBZCombatUtils.SimpleExecution` 入口因类/CDO 查找崩溃暂停）；自动连招/自动处决/自动拾取/自动 QTE 都待实机战斗验证
- 真正生成敌人 / Boss：已加入 `World:SpawnActor` 直接生成；已用当前已加载的敌人类 `BP_Monster_BombManRespawn_C` 与 Boss 类 `BP_Monster_MoTian_C` 实机验证生成、销毁成功；未加载的类仍需游戏先加载

这些待接入模块的接口已在 `discover.txt` / `DT_*` 数据表里找到大部分；Buff 仍受类加载限制。

## 字段来源

- 属性：`pc.Pawn.AttributeSetBase.<Attr>.CurrentValue` / `.BaseValue`
- 金币：`pc.Pawn.ConsciousnessDust`，加减用 `pc.Pawn:ChangeDustNum(isAdd, absDiff)`
- 物品：`FindFirstOf("PBZBackPackSubsystem")` 的 `Inventories`（TMap<FName, PBZInventoryInfo>）；数量增减用 `AddPropsToBackPack(n, key, false)` / `RemovePropsFromBackPack(n, key, true)`
- 物品图鉴：`IsValidItemID(ItemId)` 校验，`GetPropData(ItemId)` 读取 `ItemName`/类型/材料类型；候选 ID 来自 `DT_InventoryData` 与运行期 `Inventories`
- 药品：`MedicineInfos`（TMap<FName, PBZMedicineInfo>）的 `CurrentTime/MaxTime`，`MedicineExtraUsage`
- 战术：`AttributeSetBase` 的 `Attack`、`ShachiAttack`、`JogSpeed`、`SprintSpeed`、`WalkSpeed`、`CrouchSpeed`、`TakenReductionMultiplier_*`
- 位置与传送：`pawn:K2_GetActorLocation()` / `K2_TeleportTo(to, rot)`
- 玩家：`UEHelpers.GetPlayerController().Pawn`（不要按类名抓玩家）
- 相机 FOV：`pc.PlayerCameraManager:GetCurrentActivateCameraComponent()` 的 `CurrentFocalLength` 与 `Filmback.SensorWidth`
- 场景拾取：`FindAllOf("PBZPickupActor")` 的 `bAutoPickup` / `bIsPickable`
- QTE：活动 PC 类链上的原生 `PBZPlayerController` 提供 `FinishQTEObject(QTEObject)`、`FinishQTEByInputAction(InputAction)`、`ChangeParam_QTEPressed(InputAction, Alpha, bIsPress, bIsVoluntaryExit)`、`ApplyQTE(InputAction, RowName, XPercentage, YPercentage)`、`ActivateQTEInputMode(QTEInputParam)`；活动对象用 `FindAllOf("PBZQTEObject")` / `_Hold` / `_Pressed` 扫描
- 公开参考：[zhanshuguicai/pbz-trainer](https://github.com/zhanshuguicai/pbz-trainer)（字段实测与部分逻辑）、[sdkdsd/PBZ-Trainer](https://github.com/sdkdsd/PBZ-Trainer)

## 注意

- `FindFirstOf` 只在缓存失效时调用；`FindAllOf` 仅在“扫描场景对象/物品/发现”这类一次性请求里运行。
- 管理器启动时创建 `Local\PBZTrainerManager` 命名互斥体，只允许一个实例运行；实测第二实例获取返回 false。
- `inventory_zh.json` 的 `iid` 对部分碎片/集成物品不是可直接添加的物品 ID（如 `杀气琥珀碎片` 行对应的是基础物品 ID）；`物品图鉴` 使用经过 `IsValidItemID` + `GetPropData` 校验的 `item_catalog.json`，按 ID 添加仍以游戏实际校验为准。
- 关闭管理器会关闭所有锁、倍率、自动弹反并清空待执行操作。
- 每次游戏更新后，先看 `attrs.txt` / `discover.txt` 是否需要重新确认属性名。


## 便携 EXE

- 解压后直接运行 `影之刃零修改器\影之刃零修改器.exe`；目录内已附带独立的 Python 运行环境和 C# 启动器，不需要另装 Python。请把程序放在普通可写目录（例如桌面），不要在只读或沙盒目录中运行。
- 首次运行若没有找到 runtime，会在界面提示选择 `...\ue4ss\Mods\PBZTrainer\runtime`；也可以在 exe 同目录放置 `settings.json`（格式参考 `settings.example.json`）。
- 重新构建：运行 `build_exe.ps1`（需要 .NET Framework 编译器和本机 Python，用于打包运行环境和启动器）；GitHub Actions 也会在每次推送后自动构建并更新 `latest` Release 的 `PBZTrainer-win64.zip`。
- `loader/` 下的第三方 UE4SS 文件不纳入 GitHub 仓库。

## 检测更新

- 顶部“检测更新”按钮会查询 GitHub 主分支最新提交，与当前构建信息比较；发现更新后提示并打开 Release 下载页。

## 自动同步到 GitHub

- 配置 `tools/github_sync.json`（可复制 `tools/github_sync.example.json`），填写 `owner`、`repo`、`branch`、`token_file`；token 也可以来自环境变量 `GITHUB_TOKEN` 或 `GH_TOKEN`。
- 先用 `python tools\github_sync.py --dry-run` 预览文件列表；正式同步运行 `python tools\github_sync.py`。
- 可用 Windows 计划任务每 5 分钟执行 `python tools\github_sync.py --auto`；有改动时脚本通过 GitHub Git Data API 创建提交并更新分支，无改动时不创建提交。
- 自动同步不包含 `settings.json`、`backups/`、`analysis/`、`loader/`、构建产物和 token/状态文件。
