# -*- coding: utf-8 -*-
"""状态效果管理：使用 DT_BuffStatus 行与已加载的 效果类。"""
import json
import os
import tkinter as tk
from tkinter import messagebox, ttk

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
ACCENT = "#2f7df6"
TEXT = "#1f2733"
MUTED = "#7a8595"
FONT = "Microsoft YaHei UI"

NAME_MAP = {
    "GE_Ignite_C": "灼烧",
    "GE_Chaos_C": "混沌",
    "GE_BleedSmall_C": "流血·小",
    "GE_Frost_C": "冰霜",
    "GE_Suffocation_C": "窒息",
    "GE_HeiMoShang_RebornLoseHealth_C": "黑魔伤·复生失血",
    "GE_Hun_HeiMoShang_Buff_C": "黑魔伤·武器增益",
    "GE_Hun_HeiMoShang_Buff_Infinity_C": "黑魔伤·无限增益",
    "GE_Weapon_Long_Buff_Lv1_C": "长兵·武器增益 等级1",
    "GE_Weapon_Long_Buff_Lv2_C": "长兵·武器增益 等级2",
    "GE_Weapon_Long_Buff_Lv3_C": "长兵·武器增益 等级3",
    "GE_Weapon_Tang_Buff_Lv1_C": "唐门·武器增益 等级1",
    "GE_Weapon_Double_Buff_C": "双武器·增益",
    "GE_BaiYing_Buff_C": "白鹰·武器增益",
    "GE_Medicine_Buff_08_Sub_01_C": "药品·增益 08-01",
    "GE_Medicine_RecoverMedicineOnKillMonster_IncreaseShachiAttack_C": "药品·击杀回药与杀气攻击提升",
    "GE_Talent_CounterBuff_C": "天赋·反击增益",
    "GE_Medicine_Buff_01_C": "药品·增益 01",
    "GE_Medicine_Buff_02_C": "药品·增益 02",
    "GE_Medicine_Buff_03_Sub_01_C": "药品·增益 03-01",
    "GE_Medicine_Buff_04_C": "药品·增益 04",
    "GE_Medicine_Buff_05_C": "药品·增益 05",
    "GE_Medicine_Buff_06_C": "药品·增益 06",
    "GE_Medicine_Buff_07_C": "药品·增益 07",
    "GE_Medicine_Attack_C": "药品·攻击增益",
    "GE_Medicine_ReductionDamage_HealthRegen_C": "药品·减伤与回血",
    "GE_Medicine_RegenShachi_HealthRegen_C": "药品·杀气与回血",
    "GE_Medicine_RemoveDebuff_HealthRegen_C": "药品·净除减益并回血",
    "GE_Medicine_KuYeLu_HealthRegen_C": "药品·枯叶露回血",
    "GE_Medicine_LingYao_ShachiRegen_C": "药品·灵药杀气回复",
    "GE_Accessory_Execution_Effect_C": "饰品·处决增益 等级1",
    "GE_Accessory_Execution_Effect_Lv2_C": "饰品·处决增益 等级2",
    "GE_Accessory_Combo_DamageBuff_Lv1_C": "饰品·连招伤害增益 等级1",
    "GE_Accessory_Combo_DamageBuff_Lv2_C": "饰品·连招伤害增益 等级2",
    "GE_Accessory_Combo_DamageBuff_Lv3_C": "饰品·连招伤害增益 等级3",
    "GE_Accessory_Combo_Cooldown_C": "饰品·连招冷却",
    "GE_Accessory_Counter_Effect_C": "饰品·反击增益 等级1",
    "GE_Accessory_Counter_Effect_Lv2_C": "饰品·反击增益 等级2",
    "GE_Accessory_Bleed_Lv1_C": "饰品·流血 等级1",
    "GE_Accessory_Bleed_Lv2_C": "饰品·流血 等级2",
    "GE_Accessory_TimerEndure_Effect_C": "饰品·限时霸体",
    "GE_Weapon_Tang_ShunSha_Lv1_C": "唐门·瞬杀 等级1",
    "GE_Weapon_Tang_ShunSha_Lv2_C": "唐门·瞬杀 等级2",
    "GE_Weapon_Tang_ShunSha_Lv3_C": "唐门·瞬杀 等级3",
    "GE_InflictionDecrementOffCombat_C": "脱战异常衰减",
    "GE_Weapon_Tang_CanBuff_C": "唐门·武器增益状态",
    "GE_Weapon_Tang_Combo_01_C": "唐门·连招印记 1",
    "GE_Weapon_Tang_Combo_02_C": "唐门·连招印记 2",
    "GE_ShachiWeapon_BrutalAxe_Charge_C": "蛮斧·蓄力",
    "GE_ShachiWeapon_BrutalAxe_RunCharge_C": "蛮斧·奔跑蓄力",
    "GE_ShachiWeapon_BrutalAxe_RunCharge_Combo_C": "蛮斧·奔跑蓄力连招",
    "GE_Accessory_Attack_Lv1_C": "饰品·攻击 等级1",
    "GE_Accessory_ActHit_Lv1_C": "饰品·命中增益 等级1",
    "GE_Accessory_BreakAttack_Lv1_C": "饰品·破甲攻击 等级1",
    "GE_Accessory_Loot_Lv1_C": "饰品·聚宝盆 等级1",
    "GE_Talent_EnableDashDuringLightAttack_C": "天赋·轻攻击可冲刺",
    "GE_Talent_DecreaseStanceShachiCost_C": "天赋·架势杀气消耗降低",
    "GE_AddMedcineTime_C": "药品时间延长",
    "GE_AddAcceesorySlot_HeiShi_C": "黑石·饰品槽增加",
    "GE_LargeMemoryFlower_C": "大型记忆之花",
    "GE_MediumMemoryFlower_C": "中型记忆之花",
    "GE_SmallMemoryFlower_C": "小型记忆之花",
    "GE_ShachiCore_C": "杀气核心",
    "GE_SecondWind_C": "复苏之风",
    "GE_DashCooldown_C": "冲刺冷却",
    "GE_DodgeInvulnerable_C": "闪避无敌",
    "GE_PerfectDash_C": "完美闪避",
}
NAME_MAP.update({
    "GE_Accessory_BreakDrink_MaxShachi_C": "饰品·饮酒破招·杀气上限",
    "GE_Accessory_BreakDrink_MaxShachi_Lv2_C": "饰品·饮酒破招·杀气上限 等级2",
    "GE_Accessory_Drink_EndureTagForBuff_C": "饰品·饮酒获得霸体标记",
    "GE_Accessory_MartialWeapon_FreeShachiReady_C": "饰品·近战武器·免费杀气就绪",
    "GE_Accessory_RandomDrink_MaxShachi_Lv1_C": "饰品·随机饮酒·杀气上限 等级1",
    "GE_Accessory_RandomDrink_MaxShachi_Lv2_C": "饰品·随机饮酒·杀气上限 等级2",
    "GE_Accessory_RangedWeapon_FreeShachiReady_C": "饰品·远程武器·免费杀气就绪",
    "GE_Accessory_SwitchEndure_Endure_Lv1_C": "饰品·切换武器霸体 等级1",
    "GE_Accessory_SwitchEndure_Endure_Lv2_C": "饰品·切换武器霸体 等级2",
    "GE_Accessory_TimerEndure_Cooldown_Lv1_C": "饰品·限时霸体冷却 等级1",
    "GE_Accessory_TimerEndure_Cooldown_Lv2_C": "饰品·限时霸体冷却 等级2",
    "GE_BaiShanFengLeiJian_Thunder_C": "白山风雷剑·雷",
    "GE_BaiShanFengLeiJian_Unleashed_C": "白山风雷剑·解放",
    "GE_BaiShanFengLeiJian_Wind_C": "白山风雷剑·风",
    "GE_Chaos_DamageIncrease_C": "混沌·伤害提升",
    "GE_Chaos_FireBuff_C": "混沌·火增益",
    "GE_Chaos_FrostBuff_C": "混沌·冰增益",
    "GE_Chaos_PhysicsBuff_C": "混沌·物理增益",
    "GE_ChiRen_FireState_C": "赤刃·火焰状态",
    "GE_ChiZheCanJian_Prezui_3_C": "赤者残剑·醉意3",
    "GE_ChiZheCanJian_Zui_C": "赤者残剑·醉意",
    "GE_DualHook_EnhanceBuff_C": "双钩·强化增益",
    "GE_Horizontal_Charging": "横斩·蓄力",
    "GE_Horizontal_Overcharge": "横斩·过载",
    "GE_Hun_PoJun_Evolution_Active_C": "魂·破军进化激活",
    "GE_Hun_YuuBlade_Buff_C": "魂·幽刃增益",
    "GE_JigSaw_BloodSaw_C": "锯刃·血锯",
    "GE_LuanYing_Buff_C": "乱影增益",
    "GE_LuanYing_Buff_P2_C": "乱影增益 二阶段",
    "GE_Medicine_Ghost_Ghost_C": "药品·鬼影",
    "GE_Medicine_Medicine_02_C": "药品·药剂 02",
    "GE_Medicine_Medicine_04_C": "药品·药剂 04",
    "GE_Monster_HuoLiuXing_GreenFire_C": "怪物·火流星·绿火",
    "GE_ShuangYue_Reinforcement_Phase1_C": "双月·强化一阶段",
    "GE_ShuangYue_Reinforcement_Phase2_C": "双月·强化二阶段",
    "GE_TieKuangQuanTao_ChargeMax_C": "铁狂拳套·满蓄力",
    "GE_TieKuangQuanTao_Charge_C": "铁狂拳套·蓄力",
    "GE_Water": "水",
    "GE_Weapon_Iron_BleedBuff_C": "铁兵·流血增益",
    "GE_Weapon_Iron_ChargeBuff_Lv1_C": "铁兵·蓄力增益 等级1",
    "GE_Weapon_Iron_ChargeBuff_Lv2_C": "铁兵·蓄力增益 等级2",
    "GE_Weapon_Iron_ChargeBuff_Lv3_C": "铁兵·蓄力增益 等级3",
    "GE_Weapon_JueYing_Clone_Cooldown_C": "绝影·分身冷却",
    "GE_Weapon_SnakeDual_ComboMultiplier_C": "蛇形双刃·连招倍率",
    "GE_XieShan_Fire": "邪山·火",
    "GE_XieShan_FireIce_DamageBoost_60s_C": "邪山·冰火伤害提升（60秒）",
    "GE_XieShan_FireIce_DamageBoost_60s_FullCharge_C": "邪山·冰火伤害提升（60秒·满蓄力）",
    "GE_XieShan_FireIce_DamageBoost_C": "邪山·冰火伤害提升",
    "GE_XieShan_FireIce_DamageBoost_FullCharge_C": "邪山·冰火伤害提升（满蓄力）",
    "GE_XieShan_Ice": "邪山·冰",
    "GE_XieShan_LightningIce_PerfectDeflect_20s_C": "邪山·雷冰完美格挡（20秒）",
    "GE_XieShan_LightningIce_PerfectDeflect_20s_FullCharge_C": "邪山·雷冰完美格挡（20秒·满蓄力）",
    "GE_XieShan_LightningIce_PerfectDeflect_C": "邪山·雷冰完美格挡",
    "GE_XieShan_LightningIce_PerfectDeflect_FullCharge_C": "邪山·雷冰完美格挡（满蓄力）",
    "GE_XieShan_Thunder": "邪山·雷",
    "GE_YanYueDao_SpeicalSkill_CanReinforced_C": "偃月刀·特殊技可强化",
    "GE_ZhanMa_BloodShield_C": "战马·血盾",
    "GE_ZhanMa_SustainedBloodMax_C": "战马·持续流血上限",
    "GE_ZiMingJian_BuJuEnhanced_C": "紫冥剑·强化增益",
})


class BuffMixin:
    def _buff_path(self):
        return os.path.join(self.data_dir, "buff_catalog.json")

    @staticmethod
    def _buff_fallback_name(class_name):
        return "未命名状态效果"

    def _load_buff_catalog(self):
        raw = []
        try:
            with open(self._buff_path(), encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError, TypeError):
            raw = []
        out = []
        for rec in raw:
            if not isinstance(rec, dict):
                continue
            cn = str(rec.get("class_name") or "")
            if not cn:
                continue
            name = NAME_MAP.get(cn) or self._buff_fallback_name(cn)
            out.append({
                "row": str(rec.get("row") or ""),
                "name": name,
                "class_name": cn,
                "debuff": bool(rec.get("debuff")),
                "charge": str(rec.get("charge") or ""),
                "path": str(rec.get("path") or ""),
                "available_initial": bool(rec.get("available_initial")),
            })
        out.sort(key=lambda r: (r["debuff"], r["name"].lower(), r["row"]))
        self.buff_catalog_data = out
        return out

    def _page_buff(self):
        self.buff_catalog_data = []
        self.buff_filtered = []
        self.buff_search_var = tk.StringVar(value="")
        self.buff_filter_var = tk.StringVar(value="全部")
        self.buff_count_var = tk.StringVar(value="读取中...")
        self.buff_detail_var = tk.StringVar(value="选择一个 状态效果")
        self.buff_status_var = tk.StringVar(value="")

        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left")
        search = tk.Entry(top, textvariable=self.buff_search_var, width=24, relief="solid", bd=1)
        search.pack(side="left", padx=6)
        search.bind("<KeyRelease>", lambda _e: self._refresh_buff_list())
        tk.Label(top, text="筛选", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(10, 4))
        box = ttk.Combobox(top, textvariable=self.buff_filter_var, state="readonly", width=10,
                           values=["全部", "已加载", "增益", "减益"])
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda _e: self._refresh_buff_list())
        tk.Label(top, textvariable=self.buff_count_var, bg=BG, fg=MUTED,
                 font=(FONT, 9)).pack(side="left", padx=8)
        tk.Button(top, text="刷新已加载类", command=self._buff_refresh_loaded, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="重新读取", command=self.buff_reload, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right")

        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none",
                        relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        lb.bind("<<ListboxSelect>>", self._buff_selected)
        self.buff_listbox = lb

        right = tk.Frame(body, bg=CARD, width=380, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="状态效果", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.buff_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9),
                 wraplength=350, justify="left").pack(anchor="w", padx=12)
        btns = tk.Frame(right, bg=CARD)
        btns.pack(anchor="w", padx=12, pady=10)
        tk.Button(btns, text="应用选中状态", command=self._buff_apply_selected, bg=ACCENT, fg="white",
                  relief="flat", padx=12, pady=4).pack(side="left")
        tk.Button(btns, text="移除选中状态", command=self._buff_remove_selected, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=12, pady=4).pack(side="left", padx=6)
        tk.Button(btns, text="查询层数/激活数", command=self._buff_query_selected, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10, pady=4).pack(side="left")
        tk.Label(right, textvariable=self.buff_status_var, bg=CARD, fg=MUTED, font=(FONT, 8),
                 wraplength=350, justify="left").pack(anchor="w", padx=12, pady=(4, 0))
        tk.Button(right, text="查看当前激活状态", command=self._buff_open_active, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=(8, 0))
        tk.Label(right, text="从增益状态数据表读取。只操作运行期已加载的效果类，支持应用效果、移除效果和查询层数。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), wraplength=350, justify="left").pack(anchor="w", padx=12, pady=(8, 0))
        return f

    def buff_reload(self):
        self._load_buff_catalog()
        self._refresh_buff_list()

    def _refresh_buff_list(self):
        if not hasattr(self, "buff_listbox"):
            return
        q = self.buff_search_var.get().strip().lower()
        flt = self.buff_filter_var.get()
        out = []
        for rec in self.buff_catalog_data:
            if flt == "已加载" and not rec.get("available_initial"):
                continue
            elif flt == "增益" and rec.get("debuff"):
                continue
            elif flt == "减益" and not rec.get("debuff"):
                continue
            if q:
                hay = "%s %s %s %s" % (rec.get("name") or "", rec.get("class_name") or "",
                                       rec.get("row") or "", rec.get("charge") or "")
                if q not in hay.lower():
                    continue
            out.append(rec)
        self.buff_filtered = out
        self.buff_listbox.delete(0, tk.END)
        for rec in out:
            tag = "减益" if rec.get("debuff") else "增益"
            loaded = "已加载" if rec.get("available_initial") else "未加载"
            self.buff_listbox.insert(tk.END, "%s  [%s·%s]" % (
                rec.get("name"), tag, loaded))
        self.buff_count_var.set("状态 %d 条 · 显示 %d 条" % (len(self.buff_catalog_data), len(out)))

    def _buff_selected(self, _event=None):
        sel = self.buff_listbox.curselection()
        if not sel or sel[0] >= len(self.buff_filtered):
            return
        rec = self.buff_filtered[sel[0]]
        loaded = "已加载" if rec.get("available_initial") else "未加载"
        self.buff_detail_var.set("名称：%s\n类型：%s\n状态：%s" % (
            rec.get("name"), "减益" if rec.get("debuff") else "增益", loaded))

    def _buff_apply_selected(self):
        sel = self.buff_listbox.curselection()
        if not sel or sel[0] >= len(self.buff_filtered):
            messagebox.showinfo("提示", "先选择一个 状态效果")
            return
        rec = self.buff_filtered[sel[0]]
        cls_name = rec.get("class_name")
        self.buff_status_var.set("正在应用 %s ..." % rec.get("name"))
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { ok = false, error = "no player" } end
local asc = nil
local asc_arr = PBZ.safe(function() return FindAllOf("PBZAbilitySystemComponent") end) or {}
for _, a in ipairs(asc_arr) do
  if PBZ.safe(function() return a.OwnerActor == pawn end) == true or PBZ.safe(function() return a.AvatarActor == pawn end) == true then asc = a; break end
end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { ok = false, error = "GE class not loaded" } end
local ok, err = pcall(function() pawn:ApplyGameplayEffect(cls) end)
if not ok then return { ok = false, error = tostring(err) } end
local count = nil
if asc then
  local okc, c = pcall(function() return asc:GetGameplayEffectCount(cls, asc, false) end)
  if okc then count = c end
end
return { ok = true, count = count }
'''.replace("__CLASS__", json.dumps(cls_name))
        self._rpc_enqueue_eval(code, self._buff_apply_done, 45.0)

    def _buff_apply_done(self, res):
        name = ""
        if hasattr(self, "buff_filtered") and self.buff_listbox.size():
            sel = self.buff_listbox.curselection()
            if sel and sel[0] < len(self.buff_filtered):
                name = self.buff_filtered[sel[0]].get("name") or ""
        if not res.get("ok"):
            self.buff_status_var.set("应用失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.buff_status_var.set("应用失败：" + str(val.get("error")))
            return
        count = val.get("count") if isinstance(val, dict) else None
        if count is not None:
            self.buff_status_var.set("已应用：%s；当前层数 %s" % (name, count))
        else:
            self.buff_status_var.set("已提交应用：%s" % name)

    def _buff_remove_selected(self):
        sel = self.buff_listbox.curselection()
        if not sel or sel[0] >= len(self.buff_filtered):
            messagebox.showinfo("提示", "先选择一个 状态效果")
            return
        rec = self.buff_filtered[sel[0]]
        cls_name = rec.get("class_name")
        self.buff_status_var.set("正在移除 %s ..." % rec.get("name"))
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { ok = false, error = "no player" } end
local asc = nil
local asc_arr = PBZ.safe(function() return FindAllOf("PBZAbilitySystemComponent") end) or {}
for _, a in ipairs(asc_arr) do
  if PBZ.safe(function() return a.OwnerActor == pawn end) == true or PBZ.safe(function() return a.AvatarActor == pawn end) == true then asc = a; break end
end
if not asc then return { ok = false, error = "no ability component" } end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { ok = false, error = "GE class not loaded" } end
local cb = nil
local okc1, c1 = pcall(function() return asc:GetGameplayEffectCount(cls, asc, false) end)
if okc1 then cb = c1 end
local ok, err = pcall(function() asc:RemoveActiveGameplayEffectBySourceEffect(cls, asc, -1) end)
if not ok then return { ok = false, error = tostring(err) } end
local ca = nil
local okc2, c2 = pcall(function() return asc:GetGameplayEffectCount(cls, asc, false) end)
if okc2 then ca = c2 end
return { ok = true, count_before = cb, count_after = ca }
'''.replace("__CLASS__", json.dumps(cls_name))
        self._rpc_enqueue_eval(code, self._buff_remove_done, 45.0)

    def _buff_remove_done(self, res):
        name = ""
        if hasattr(self, "buff_filtered") and self.buff_listbox.size():
            sel = self.buff_listbox.curselection()
            if sel and sel[0] < len(self.buff_filtered):
                name = self.buff_filtered[sel[0]].get("name") or ""
        if not res.get("ok"):
            self.buff_status_var.set("移除失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.buff_status_var.set("移除失败：" + str(val.get("error")))
            return
        cb = val.get("count_before") if isinstance(val, dict) else None
        ca = val.get("count_after") if isinstance(val, dict) else None
        if cb == 0 and ca == 0:
            self.buff_status_var.set("当前没有该状态：%s（层数 0）" % name)
        elif cb is not None or ca is not None:
            self.buff_status_var.set("已移除：%s；层数 %s → %s" % (name, cb, ca))
        else:
            self.buff_status_var.set("已发送移除：%s" % name)

    def _buff_refresh_loaded(self):
        self.buff_status_var.set("正在扫描运行期已加载的 效果类...")
        code = r'''
local loaded = {}
ForEachUObject(function(obj)
  if PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n:sub(1, 3) == "GE_" or n:sub(-2) == "_C" then loaded[n] = true end
  end
end)
return loaded
'''
        self._rpc_enqueue_eval(code, self._buff_loaded_refresh_done, 45.0)

    def _buff_loaded_refresh_done(self, res):
        if not res.get("ok"):
            self.buff_status_var.set("扫描失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if not isinstance(val, dict):
            self.buff_status_var.set("扫描结果格式不支持")
            return
        n = 0
        for rec in self.buff_catalog_data:
            loaded = rec.get("class_name") in val
            rec["available_initial"] = loaded
            if loaded:
                n += 1
        self._refresh_buff_list()
        self.buff_status_var.set("已刷新：当前 %d 个状态 效果类已加载" % n)

    def _buff_query_selected(self):
        sel = self.buff_listbox.curselection()
        if not sel or sel[0] >= len(self.buff_filtered):
            messagebox.showinfo("提示", "先选择一个 状态效果")
            return
        rec = self.buff_filtered[sel[0]]
        cls_name = rec.get("class_name")
        self.buff_status_var.set("正在查询 %s ..." % rec.get("name"))
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { ok = false, error = "no player" } end
local asc = nil
local asc_arr = PBZ.safe(function() return FindAllOf("PBZAbilitySystemComponent") end) or {}
for _, a in ipairs(asc_arr) do
  if PBZ.safe(function() return a.OwnerActor == pawn end) == true or PBZ.safe(function() return a.AvatarActor == pawn end) == true then asc = a; break end
end
if not asc then return { ok = false, error = "no ability component" } end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { ok = false, error = "GE class not loaded" } end
local okc, c = pcall(function() return asc:GetGameplayEffectCount(cls, asc, false) end)
local oka, active = pcall(function() return asc:GetActiveEffects({}) end)
local active_count = nil
if oka and type(active) == "table" then active_count = #active end
return { ok = true, count = okc and c or nil, active_count = active_count }
'''.replace("__CLASS__", json.dumps(cls_name))
        self._rpc_enqueue_eval(code, self._buff_query_done, 45.0)

    def _buff_query_done(self, res):
        name = ""
        if hasattr(self, "buff_filtered") and self.buff_listbox.size():
            sel = self.buff_listbox.curselection()
            if sel and sel[0] < len(self.buff_filtered):
                name = self.buff_filtered[sel[0]].get("name") or ""
        if not res.get("ok"):
            self.buff_status_var.set("查询失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.buff_status_var.set("查询失败：" + str(val.get("error")))
            return
        if isinstance(val, dict):
            self.buff_status_var.set("当前层数：%s；角色激活效果总数：%s（%s）" % (
                val.get("count"), val.get("active_count"), name))
        else:
            self.buff_status_var.set("查询完成")

    def _buff_class_display(self, class_name):
        return NAME_MAP.get(class_name) or self._buff_fallback_name(class_name or "?")

    def _buff_open_active(self):
        win = getattr(self, "buff_active_win", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.deiconify()
                    win.lift()
                    self._buff_active_refresh()
                    return
            except tk.TclError:
                pass
        win = tk.Toplevel(self.root)
        win.title("当前激活的 状态效果")
        win.geometry("700x470")
        win.configure(bg=BG)
        self.buff_active_win = win

        top = tk.Frame(win, bg=BG)
        top.pack(fill="x", padx=10, pady=8)
        tk.Label(top, text="当前激活效果", bg=BG, fg=TEXT, font=(FONT, 11, "bold")).pack(side="left")
        tk.Label(top, text="显示", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(14, 4))
        self.buff_active_filter_var = tk.StringVar(value="全部")
        filter_box = ttk.Combobox(top, textvariable=self.buff_active_filter_var, state="readonly",
                                  width=9, values=["全部", "临时效果", "永久/被动"])
        filter_box.pack(side="left")
        filter_box.bind("<<ComboboxSelected>>", lambda _e: self._buff_active_apply_filter())
        tk.Button(top, text="刷新", command=self._buff_active_refresh, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="移除所选（按 效果类）", command=self._buff_active_remove,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="清除全部临时", command=self._buff_active_remove_temporary,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)

        self.buff_active_status_var = tk.StringVar(value="读取中...")
        tk.Label(win, textvariable=self.buff_active_status_var, bg=BG, fg=MUTED, font=(FONT, 9),
                 anchor="w", justify="left").pack(fill="x", padx=10, pady=(0, 6))

        body = tk.Frame(win, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        lb = tk.Listbox(body, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none",
                        relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(body, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        self.buff_active_listbox = lb
        self.buff_active_items = []
        self.buff_active_effects = []
        self._buff_active_refresh()

    def _buff_active_refresh(self):
        win = getattr(self, "buff_active_win", None)
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except tk.TclError:
            return
        self.buff_active_status_var.set("正在读取当前激活效果...")
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { error = "no player" } end
local arr = PBZ.safe(function() return FindAllOf("PBZAbilitySystemComponent") end) or {}
local asc = nil
for _, a in ipairs(arr) do
  if PBZ.safe(function() return a.OwnerActor == pawn end) == true or PBZ.safe(function() return a.AvatarActor == pawn end) == true then asc = a; break end
end
if not asc then return { error = "no ability component" } end
local ge = PBZ.safe(function() return asc.ActiveGameplayEffects.GameplayEffects_Internal end)
if not ge then return { error = "no active effect container" } end
local n = PBZ.safe(function() return ge:GetArrayNum() end) or 0
local out = {}
for i = 1, n do
  local e = PBZ.safe(function() return ge[i] end)
  if e then
    local spec = PBZ.safe(function() return e.Spec end)
    local def = spec and PBZ.safe(function() return spec.Def end) or nil
    local cname = def and PBZ.safe(function() return def:GetClass():GetFName():ToString() end) or ""
    out[#out + 1] = {
      class_name = cname,
      stack = spec and PBZ.safe(function() return spec.StackCount end) or nil,
      duration = spec and PBZ.safe(function() return spec.Duration end) or nil,
      inhibited = e and PBZ.safe(function() return e.bIsInhibited end) == true or false,
    }
  end
end
return { count = n, effects = out }
'''
        self._rpc_enqueue_eval(code, self._buff_active_on_list, 25.0)

    def _buff_active_on_list(self, res):
        win = getattr(self, "buff_active_win", None)
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except tk.TclError:
            return
        if not res.get("ok"):
            self.buff_active_status_var.set("读取失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if not isinstance(val, dict) or not isinstance(val.get("effects"), list):
            self.buff_active_status_var.set("读取失败：返回格式不支持")
            return
        effects = val.get("effects")
        self.buff_active_effects = effects
        self.buff_active_total = val.get("count", len(effects))
        self._buff_active_apply_filter()

    def _buff_active_apply_filter(self):
        if not hasattr(self, "buff_active_listbox"):
            return
        effects = getattr(self, "buff_active_effects", [])
        flt_box = getattr(self, "buff_active_filter_var", None)
        flt = flt_box.get() if flt_box is not None else "全部"
        self.buff_active_items = []
        self.buff_active_listbox.delete(0, tk.END)
        for eff in effects:
            cname = str(eff.get("class_name") or "")
            dur = eff.get("duration")
            is_temp = isinstance(dur, (int, float)) and dur >= 0
            if flt == "临时效果" and not is_temp:
                continue
            if flt == "永久/被动" and is_temp:
                continue
            name = self._buff_class_display(cname)
            stack = eff.get("stack")
            if isinstance(dur, (int, float)) and dur < 0:
                dur_text = "∞"
            elif isinstance(dur, (int, float)):
                dur_text = "%.2f秒" % dur
            else:
                dur_text = "?"
            inh = "  [已抑制]" if eff.get("inhibited") else ""
            self.buff_active_listbox.insert(tk.END, "%s  ×%s  持续:%s%s" % (
                name, stack if stack is not None else "?", dur_text, inh))
            self.buff_active_items.append({"class_name": cname, "name": name})
        self.buff_active_status_var.set("共 %s 个激活效果 · 显示 %d 个（含基础 / 装备 / 天赋 / 记忆之花效果）" % (
            getattr(self, "buff_active_total", len(effects)), len(self.buff_active_items)))

    def _buff_active_remove(self):
        win = getattr(self, "buff_active_win", None)
        if win is None:
            return
        try:
            if not win.winfo_exists() or not self.buff_active_listbox.curselection():
                messagebox.showinfo("提示", "先选择一个当前激活效果", parent=win)
                return
        except (tk.TclError, AttributeError):
            return
        sel = self.buff_active_listbox.curselection()[0]
        if sel >= len(self.buff_active_items):
            return
        item = self.buff_active_items[sel]
        if not messagebox.askyesno(
                "确认",
                "将移除当前激活效果：%s\n部分被动 / 装备效果被移除可能影响角色能力，继续？" % item.get("name"),
                parent=win):
            return
        cls_name = item.get("class_name")
        self.buff_active_status_var.set("正在移除 %s ..." % item.get("name"))
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { ok = false, error = "no player" } end
local asc = nil
local asc_arr = PBZ.safe(function() return FindAllOf("PBZAbilitySystemComponent") end) or {}
for _, a in ipairs(asc_arr) do
  if PBZ.safe(function() return a.OwnerActor == pawn end) == true or PBZ.safe(function() return a.AvatarActor == pawn end) == true then asc = a; break end
end
if not asc then return { ok = false, error = "no ability component" } end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { ok = false, error = "GE class not loaded" } end
local cb = nil
local okc1, c1 = pcall(function() return asc:GetGameplayEffectCount(cls, asc, false) end)
if okc1 then cb = c1 end
local ok, err = pcall(function() asc:RemoveActiveGameplayEffectBySourceEffect(cls, asc, -1) end)
if not ok then return { ok = false, error = tostring(err) } end
local ca = nil
local okc2, c2 = pcall(function() return asc:GetGameplayEffectCount(cls, asc, false) end)
if okc2 then ca = c2 end
return { ok = true, count_before = cb, count_after = ca }
'''.replace("__CLASS__", json.dumps(cls_name))
        self._rpc_enqueue_eval(code, self._buff_active_remove_done, 45.0)

    def _buff_active_remove_temporary(self):
        win = getattr(self, "buff_active_win", None)
        if win is None:
            return
        if not messagebox.askyesno(
                "确认清除临时效果",
                "将移除当前所有持续时间 >= 0 的临时激活效果。\n"
                "永久被动、装备/天赋/记忆之花效果不会处理；继续？",
                parent=win):
            return
        self.buff_active_status_var.set("正在清除全部临时效果...")
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { ok = false, error = "no player" } end
local arr = PBZ.safe(function() return FindAllOf("PBZAbilitySystemComponent") end) or {}
local asc = nil
for _, a in ipairs(arr) do
  if PBZ.safe(function() return a.OwnerActor == pawn end) == true or PBZ.safe(function() return a.AvatarActor == pawn end) == true then asc = a; break end
end
if not asc then return { ok = false, error = "no ability component" } end
local ge = PBZ.safe(function() return asc.ActiveGameplayEffects.GameplayEffects_Internal end)
if not ge then return { ok = false, error = "no active effect container" } end
local n = PBZ.safe(function() return ge:GetArrayNum() end) or 0
local seen, classes = {}, {}
for i = 1, n do
  local e = PBZ.safe(function() return ge[i] end)
  local spec = e and PBZ.safe(function() return e.Spec end) or nil
  local def = spec and PBZ.safe(function() return spec.Def end) or nil
  local dur = spec and PBZ.safe(function() return spec.Duration end) or nil
  if def and type(dur) == "number" and dur >= 0 then
    local cls = PBZ.safe(function() return def:GetClass() end)
    if cls then
      local key = PBZ.safe(function() return cls:GetFullName() end) or tostring(cls)
      if not seen[key] then
        seen[key] = true
        classes[#classes + 1] = cls
      end
    end
  end
end
if #classes == 0 then return { ok = true, removed = 0, failed = 0, total_classes = 0 } end
local removed, failed = 0, 0
for _, cls in ipairs(classes) do
  local ok = pcall(function() asc:RemoveActiveGameplayEffectBySourceEffect(cls, asc, -1) end)
  if ok then removed = removed + 1 else failed = failed + 1 end
end
return { ok = true, removed = removed, failed = failed, total_classes = #classes }
'''
        self._rpc_enqueue_eval(code, self._buff_active_remove_temp_done, 45.0)

    def _buff_active_remove_temp_done(self, res):
        win = getattr(self, "buff_active_win", None)
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except tk.TclError:
            return
        if not res.get("ok"):
            self.buff_active_status_var.set("清除临时效果失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if not isinstance(val, dict) or val.get("ok") is False:
            self.buff_active_status_var.set("清除临时效果失败：" + str(val.get("error") if isinstance(val, dict) else "返回格式不支持"))
            return
        self.buff_active_status_var.set("已清除临时效果：%s 类，失败 %s 类；刷新中..." % (
            val.get("removed"), val.get("failed")))
        self.root.after(300, self._buff_active_refresh)

    def _buff_active_remove_done(self, res):
        win = getattr(self, "buff_active_win", None)
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except tk.TclError:
            return
        if not res.get("ok"):
            self.buff_active_status_var.set("移除失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.buff_active_status_var.set("移除失败：" + str(val.get("error")))
            return
        if isinstance(val, dict):
            self.buff_active_status_var.set("移除完成：层数 %s → %s；刷新中..." % (
                val.get("count_before"), val.get("count_after")))
        self.root.after(300, self._buff_active_refresh)
