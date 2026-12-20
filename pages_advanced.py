# -*- coding: utf-8 -*-
"""影之刃零修改器进阶页面：成就、任务、装备强化、外观、召唤/Boss。作为 App 的 mixin 使用。"""
import json
import os
import time
import tkinter as tk
from tkinter import ttk, messagebox

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
ACCENT = "#2f7df6"
TEXT = "#1f2733"
MUTED = "#7a8595"
FONT = "Microsoft YaHei UI"


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json_atomic(path, obj):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    except OSError:
        return False
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return True
        except OSError:
            time.sleep(0.02)
    return False


def _fmt_num(v):
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        if float(v).is_integer():
            return str(int(v))
        return ("%.2f" % v).rstrip("0").rstrip(".")
    return str(v)


def _decode_rpc(x):
    if isinstance(x, dict):
        if "map" in x and isinstance(x["map"], list):
            return {str(p.get("key")): _decode_rpc(p.get("value")) for p in x["map"]}
        if "array" in x and isinstance(x["array"], list):
            return [_decode_rpc(i) for i in x["array"]]
    return x


class AdvancedPagesMixin:
    # ---------- RPC ----------
    def _rpc_enqueue_eval(self, code, callback, timeout=15.0):
        self.rpc_queue.append((code, callback, timeout))

    def _rpc_process(self):
        if self.rpc_inflight is not None:
            seq, cb, t0, timeout = self.rpc_inflight
            res = _read_json(os.path.join(self.runtime, "rpc_result.json"))
            if isinstance(res, dict) and res.get("seq") == seq:
                self.rpc_inflight = None
                try:
                    os.remove(os.path.join(self.runtime, "rpc.json"))
                except OSError:
                    pass
                if res.get("ok"):
                    result = res.get("result") or {}
                    if result.get("error"):
                        cb({"ok": False, "error": result.get("error")})
                    else:
                        cb({"ok": True, "value": _decode_rpc(result.get("value"))})
                else:
                    cb({"ok": False, "error": res.get("error") or "rpc failed"})
                return
            if time.time() - t0 > timeout:
                self.rpc_inflight = None
                try:
                    os.remove(os.path.join(self.runtime, "rpc.json"))
                except OSError:
                    pass
                cb({"ok": False, "error": "RPC 超时（游戏未运行/暂停或模组未加载）"})
            return
        if self.rpc_queue:
            code, cb, timeout = self.rpc_queue.pop(0)
            res = _read_json(os.path.join(self.runtime, "rpc_result.json"))
            if isinstance(res, dict):
                self.rpc_seq = max(self.rpc_seq, int(res.get("seq") or 0))
            self.rpc_seq += 1
            _write_json_atomic(os.path.join(self.runtime, "rpc.json"),
                               {"seq": self.rpc_seq, "op": "eval", "code": code})
            self.rpc_inflight = (self.rpc_seq, cb, time.time(), timeout)

    # ---------- 成就 ----------
    def _page_achievements(self):
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left")
        tk.Entry(top, textvariable=self.ach_search_var, width=22, relief="solid", bd=1).pack(side="left", padx=6)
        tk.Label(top, textvariable=self.ach_count_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=8)
        tk.Button(top, text="刷新", command=self.ach_refresh, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="解锁全部", command=lambda: self.ach_bulk("unlock"), bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, selectmode="extended", bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none", relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        lb.bind("<<ListboxSelect>>", self._ach_selected)
        self.ach_listbox = lb
        right = tk.Frame(body, bg=CARD, width=330, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="成就详情", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.ach_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9), wraplength=300, justify="left").pack(anchor="w", padx=12)
        btns = tk.Frame(right, bg=CARD)
        btns.pack(anchor="w", padx=12, pady=12)
        tk.Button(btns, text="解锁选中", command=lambda: self.ach_action("unlock"), bg=ACCENT, fg="white", relief="flat", padx=12, pady=4).pack(side="left")
        tk.Button(btns, text="移除选中", command=lambda: self.ach_action("remove"), bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=4).pack(side="left", padx=6)
        tk.Label(right, text="可多选。移除会同时清理本地存档与 Steam 缓存进度；若游戏内缓存未刷新，重新读档后一致。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), wraplength=300, justify="left").pack(anchor="w", padx=12)
        return f

    def ach_refresh(self):
        code = r'''
local ach = FindFirstOf("PBZAchievementSubsystem")
if not ach or not ach:IsValid() then return { error = "未找到成就子系统" } end
local om = FindFirstOf("PBZOnlineManager")
local save = ach.Save
local has = {}
if save then
  local arr = save.UnlockedIds
  if arr then
    for i = 1, arr:GetArrayNum() do
      local s = PBZ.safe(function() return arr[i]:ToString() end)
      if s then has[s] = true end
    end
  end
end
local out = {}
for i = 1, 66 do
  local id = string.format("ACH_%03d", i)
  local prog = 0
  if om then prog = PBZ.safe(function() return om:GetAchievementProgress(id) end) or 0 end
  out[#out + 1] = { id = id, saved = has[id] == true, progress = prog, unlocked = ach:IsUnlocked(FName(id)) }
end
return out
'''
        self.ach_count_var.set("读取中...")
        self._rpc_enqueue_eval(code, self._ach_on_list, 12.0)

    def _ach_on_list(self, res):
        if not res.get("ok"):
            self.ach_count_var.set("读取失败：" + str(res.get("error")))
            return
        states = {}
        for x in res.get("value") or []:
            if isinstance(x, dict) and x.get("id"):
                states[x["id"]] = x
        self.ach_states = states
        self.refresh_achievement_list()

    def _ach_is_unlocked(self, item_id):
        st = self.ach_states.get(item_id) or {}
        return bool(st.get("saved")) or float(st.get("progress") or 0) >= 99.5

    def refresh_achievement_list(self):
        if not hasattr(self, "ach_listbox"):
            return
        q = self.ach_search_var.get().strip().lower()
        rows = []
        for it in self.achievements_data:
            name = it.get("name") or it.get("id") or ""
            desc = it.get("desc") or ""
            if q and q not in name.lower() and q not in desc.lower() and q not in it.get("id", "").lower():
                continue
            rows.append((it, self._ach_is_unlocked(it["id"])))
        self.ach_filtered = rows
        self.ach_listbox.delete(0, tk.END)
        for it, unlocked in rows:
            self.ach_listbox.insert(tk.END, "%s %s" % ("✔" if unlocked else "○", it.get("name") or it["id"]))
        done = sum(1 for _, u in rows if u)
        self.ach_count_var.set("已解锁 %d / %d" % (done, len(rows)))

    def _ach_selected(self, _event=None):
        sel = self.ach_listbox.curselection()
        if not sel:
            return
        it, unlocked = self.ach_filtered[sel[0]]
        st = self.ach_states.get(it["id"]) or {}
        self.ach_detail_var.set("%s\n%s\nID：%s\n状态：%s  进度：%s%%" % (
            it.get("name"), it.get("desc", ""), it["id"],
            "已解锁" if unlocked else "未解锁", _fmt_num(st.get("progress", 0))))

    @staticmethod
    def _ach_unlock_code(item_id):
        return r'''
local ach = FindFirstOf("PBZAchievementSubsystem")
if not ach or not ach:IsValid() then return { error = "未找到成就子系统" } end
local id = %s
local ok, err = pcall(function() ach:UnlockAchievement(FName(id)) end)
return { ok = ok, err = err and tostring(err) or nil }
''' % json.dumps(item_id)

    @staticmethod
    def _ach_remove_code(item_id):
        return r'''
local ach = FindFirstOf("PBZAchievementSubsystem")
if not ach or not ach:IsValid() then return { error = "未找到成就子系统" } end
local id = %s
local save = ach.Save
if save then
  local arr = save.UnlockedIds
  local keep = {}
  for i = 1, arr:GetArrayNum() do
    local x = arr[i]
    local s = PBZ.safe(function() return x:ToString() end)
    if s and s ~= id then keep[#keep + 1] = FName(s) end
  end
  save.UnlockedIds = keep
end
local om = FindFirstOf("PBZOnlineManager")
local plat = om and PBZ.safe(function() return om.CurrentOnlinePlatform end) or nil
if plat then
  local ca = PBZ.safe(function() return plat.CachedAchievements end)
  if ca then PBZ.safe(function() ca:Remove(id) end) end
end
return { ok = true }
''' % json.dumps(item_id)

    def ach_action(self, mode):
        sel = self.ach_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择成就")
            return
        if not self.telemetry:
            messagebox.showinfo("提示", "游戏未连接")
            return
        items = [self.ach_filtered[i][0] for i in sel if i < len(self.ach_filtered)]
        if not items:
            return
        self.ach_pending += len(items)
        for it in items:
            code = self._ach_unlock_code(it["id"]) if mode == "unlock" else self._ach_remove_code(it["id"])
            self._rpc_enqueue_eval(code, self._ach_action_done, 10.0)
        self.ach_detail_var.set("正在执行：%s ×%d" % ("解锁" if mode == "unlock" else "移除", len(items)))

    def _ach_action_done(self, res):
        self.ach_pending = max(0, self.ach_pending - 1)
        if not res.get("ok"):
            self.ach_detail_var.set("操作失败：" + str(res.get("error")))
        if self.ach_pending == 0:
            self.root.after(300, self.ach_refresh)

    def ach_bulk(self, mode):
        if mode != "unlock" or not self.telemetry:
            return
        items = [it for it in self.achievements_data if not self._ach_is_unlocked(it["id"])]
        if not items:
            return
        self.ach_pending += len(items)
        for it in items:
            self._rpc_enqueue_eval(self._ach_unlock_code(it["id"]), self._ach_action_done, 10.0)
        self.ach_detail_var.set("正在解锁剩余 %d 个成就（逐个排队执行）..." % len(items))

    # ---------- 任务 ----------
    def _page_quests(self):
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, textvariable=self.quest_count_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(12, 4))
        self.quest_search_var = tk.StringVar(value="")
        qsearch = tk.Entry(top, textvariable=self.quest_search_var, width=20, relief="solid", bd=1)
        qsearch.pack(side="left", padx=4)
        qsearch.bind("<KeyRelease>", lambda _e: self.refresh_quest_list())
        tk.Label(top, text="状态", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(8, 4))
        self.quest_status_filter_var = tk.StringVar(value="全部")
        qbox = ttk.Combobox(top, textvariable=self.quest_status_filter_var, state="readonly", width=8,
                            values=["全部", "进行中", "已完成"])
        qbox.pack(side="left", padx=4)
        qbox.bind("<<ComboboxSelected>>", lambda _e: self.refresh_quest_list())
        tk.Button(top, text="刷新任务", command=self.quest_refresh, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right")
        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none", relief="flat", highlightthickness=0, exportselection=False)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        lb.bind("<<ListboxSelect>>", self._quest_selected)
        self.quest_listbox = lb
        self.quest_filtered = []
        right = tk.Frame(body, bg=CARD, width=360, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="任务操作", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.quest_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9), wraplength=330, justify="left").pack(anchor="w", padx=12)
        tk.Label(right, text="任务分支", bg=CARD, fg=TEXT, font=(FONT, 10, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        bf = tk.Frame(right, bg=CARD)
        bf.pack(fill="x", padx=12)
        blb = tk.Listbox(bf, bg=CARD, fg=TEXT, font=(FONT, 9), height=5, activestyle="none",
                         relief="solid", bd=1, highlightthickness=0, exportselection=False)
        bs = ttk.Scrollbar(bf, orient="vertical", command=blb.yview)
        blb.config(yscrollcommand=bs.set)
        blb.pack(side="left", fill="both", expand=True)
        bs.pack(side="right", fill="y")
        blb.bind("<<ListboxSelect>>", self._quest_branch_selected)
        self.quest_branch_listbox = blb
        self.quest_branch_filtered = []
        self.quest_branch_status_var = tk.StringVar(value="")
        bbtns = tk.Frame(right, bg=CARD)
        bbtns.pack(anchor="w", padx=12, pady=(6, 2))
        tk.Button(bbtns, text="完成所选分支", command=self._quest_branch_complete,
                  bg=ACCENT, fg="white", relief="flat", padx=10, pady=3).pack(side="left")
        tk.Button(bbtns, text="完成全部分支", command=self._quest_all_branches_complete,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=3).pack(side="left", padx=6)
        tk.Label(right, textvariable=self.quest_branch_status_var, bg=CARD, fg=MUTED,
                 font=(FONT, 8), wraplength=330, justify="left").pack(anchor="w", padx=12, pady=(0, 4))
        tk.Button(right, text="完成所选任务", command=self._quest_complete, bg=ACCENT, fg="white", relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=10)
        tk.Button(right, text="完成全部未完成任务", command=self._quest_complete_all, bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=(0, 10))
        tk.Button(right, text="重置叙事（全部任务，实验）", command=self._quest_reset_narrative, bg="#fff1e6", fg=TEXT,
                  relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=(0, 8))
        tk.Button(right, text="重新开始所选任务（实验）", command=self._quest_restart_selected, bg="#fff1e6", fg=TEXT,
                  relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=(0, 8))
        tk.Label(right, text="整任务走 FinishQuest(QuestClass, true)；分支走 FinishQuestBranch(QuestClass, BranchIDs, true)。完成后刷新。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), wraplength=330, justify="left").pack(anchor="w", padx=12, pady=(0, 8))
        return f

    def quest_refresh(self):
        code = r'''
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local function asList(x)
  local t = {}
  if x == nil then return t end
  local function unwrap(v)
    if v == nil then return nil end
    local g = PBZ.safe(function() return v:get() end)
    if g ~= nil then return g end
    return v
  end
  local n = PBZ.safe(function() return x:GetArrayNum() end)
  if type(n) == "number" then
    for i = 1, n do t[#t + 1] = unwrap(x[i]) end
  elseif type(x) == "table" then
    for i = 1, #x do t[#t + 1] = unwrap(x[i]) end
  end
  return t
end
local out = {}
for _, q in ipairs(asList(PBZ.safe(function() return comp:GetQuests() end))) do
  if q and PBZ.isValid(q) then
    local key = PBZ.safe(function() return q.FlowLocTextQuestName.Key end) or ""
    local tag = PBZ.safe(function() return q.QuestTag:ToString() end) or ""
    local branches = PBZ.safe(function() return q.Branches end)
    local blist = asList(branches)
    local branch_items = {}
    for bi, br in ipairs(blist) do
      if br and PBZ.isValid(br) then
        branch_items[#branch_items + 1] = {
          index = bi,
          id = PBZ.safe(function() return br.ID:ToString() end) or "",
          desc_key = PBZ.safe(function() return br.FlowLocDesc.Key:ToString() end) or "",
          target_key = PBZ.safe(function() return br.FlowLocTarget.Key:ToString() end) or "",
          state = PBZ.safe(function() return br:GetBranchState() end),
        }
      end
    end
    out[#out + 1] = { handle = PBZ.addHandle(q), key = key, tag = tag,
      cls = PBZ.safe(function() return q:GetClass():GetFullName() end) or "",
      state = PBZ.safe(function() return q.CurrentState end) or 0,
      complete = PBZ.safe(function() return q:IsQuestComplete() end) == true,
      primary = q.bIsPrimaryQuest == true, hidden = q.bIsHidden == true,
      branches = #blist, branch_items = branch_items }
  end
end
return out
'''
        self.quest_count_var.set("读取中...")
        self._rpc_enqueue_eval(code, self._quest_on_list, 12.0)

    def _quest_on_list(self, res):
        if not res.get("ok"):
            self.quest_count_var.set("读取失败：" + str(res.get("error")))
            self.quest_data = []
            if hasattr(self, "quest_listbox"):
                self.quest_listbox.delete(0, tk.END)
            return
        self.quest_data = res.get("value") or []
        self.refresh_quest_list()

    def refresh_quest_list(self):
        if not hasattr(self, "quest_listbox"):
            return
        flt = self.quest_status_filter_var.get() if hasattr(self, "quest_status_filter_var") else "全部"
        qtext = (self.quest_search_var.get().strip().lower() if hasattr(self, "quest_search_var") else "")
        rows = []
        for q in self.quest_data:
            complete = bool(q.get("complete"))
            if flt == "进行中" and complete:
                continue
            if flt == "已完成" and not complete:
                continue
            name = (self.loc.get(q.get("key") or "", "") or q.get("key")
                    or q.get("tag") or ("任务 %s" % q.get("handle")))
            if qtext:
                hay = "%s %s %s" % (name, q.get("key") or "", q.get("tag") or "")
                if qtext not in hay.lower():
                    continue
            rows.append(q)
        self.quest_filtered = rows
        self.quest_listbox.delete(0, tk.END)
        if hasattr(self, "quest_branch_listbox"):
            self.quest_branch_listbox.delete(0, tk.END)
            self.quest_branch_filtered = []
            if hasattr(self, "quest_branch_status_var"):
                self.quest_branch_status_var.set("")
        for q in rows:
            name = (self.loc.get(q.get("key") or "", "") or q.get("key")
                    or q.get("tag") or ("任务 %s" % q.get("handle")))
            mark = "✔" if q.get("complete") else ("●" if q.get("primary") else "○")
            self.quest_listbox.insert(tk.END, "%s %s" % (mark, name))
        self.quest_count_var.set("%d 个任务 · 显示 %d" % (len(self.quest_data), len(rows)))

    def _quest_selected(self, _event=None):
        sel = self.quest_listbox.curselection()
        if not sel:
            return
        q = self.quest_filtered[sel[0]]
        name = (self.loc.get(q.get("key") or "", "") or q.get("key")
                or q.get("tag") or "?")
        self.quest_detail_var.set("%s\n状态：%s\n标签：%s\n类型：%s\n分支数：%s\n类：%s\n句柄：%s" % (
            name, "已完成" if q.get("complete") else "进行中",
            q.get("tag", ""), "主线" if q.get("primary") else "普通",
            q.get("branches", 0), q.get("cls", ""), q.get("handle")))
        self._quest_branch_list_fill(q)

    def _quest_branch_list_fill(self, q):
        if not hasattr(self, "quest_branch_listbox"):
            return
        self.quest_branch_listbox.delete(0, tk.END)
        items = list(q.get("branch_items") or [])
        self.quest_branch_filtered = items
        if not items:
            self.quest_branch_status_var.set("此任务没有可见分支")
            return
        for b in items:
            desc = self.loc.get(b.get("desc_key") or "") or b.get("desc_key") or ""
            target = self.loc.get(b.get("target_key") or "") or b.get("target_key") or ""
            label = desc or target or ("分支 %s" % b.get("index"))
            if b.get("id"):
                label += "  [%s]" % b.get("id")
            if b.get("state") is not None:
                state_text = {0: "未激活", 1: "进行中", 2: "已完成"}.get(b.get("state"), "状态%s" % b.get("state"))
                label += "  %s" % state_text
            self.quest_branch_listbox.insert(tk.END, label)
        self.quest_branch_status_var.set("已读取 %d 个分支；选择后可单独完成" % len(items))

    def _quest_branch_selected(self, _event=None):
        sel = self.quest_branch_listbox.curselection()
        if not sel or sel[0] >= len(self.quest_branch_filtered):
            return
        b = self.quest_branch_filtered[sel[0]]
        desc = self.loc.get(b.get("desc_key") or "") or b.get("desc_key") or b.get("id") or ""
        state_text = {0: "未激活", 1: "进行中", 2: "已完成"}.get(b.get("state"), "状态%s" % b.get("state"))
        self.quest_branch_status_var.set("已选分支 #%s  %s  %s" % (
            b.get("index"), desc, state_text))

    def _quest_take_snapshot(self, tag):
        fn = getattr(self, "_saves_create_backup", None)
        if fn is None:
            return True
        path = fn("pre-quest-" + tag)
        if path:
            return True
        status_var = getattr(self, "save_status_var", None)
        msg = status_var.get() if hasattr(status_var, "get") else ""
        messagebox.showerror("操作中止", "无法创建任务操作前的存档快照，任务修改未发送。\n" + str(msg))
        return False

    def _quest_branch_complete(self):
        qsel = self.quest_listbox.curselection()
        bsel = self.quest_branch_listbox.curselection()
        if not qsel:
            messagebox.showinfo("提示", "先选择任务")
            return
        if not bsel or bsel[0] >= len(self.quest_branch_filtered):
            messagebox.showinfo("提示", "先选择分支")
            return
        q = self.quest_filtered[qsel[0]]
        b = self.quest_branch_filtered[bsel[0]]
        if b.get("state") == 2:
            self.quest_branch_status_var.set("该分支已经是完成状态，无需再次完成")
            return
        qdesc = self.loc.get(q.get("key") or "") or q.get("key") or ("任务 %s" % q.get("handle"))
        bdesc = (self.loc.get(b.get("desc_key") or "") or self.loc.get(b.get("target_key") or "")
                 or b.get("id") or "?")
        if not messagebox.askyesno(
                "确认完成分支",
                "将完成分支：\n任务：%s\n分支：%s（ID %s）\n\n继续？" % (qdesc, bdesc, b.get("id"))):
            self.quest_branch_status_var.set("已取消")
            return
        if not self._quest_take_snapshot("branch"):
            return
        self.quest_branch_status_var.set("正在完成所选分支...")
        code = r'''
local q = PBZ.handles[%d]
if not q or not PBZ.isValid(q) then return { error = "任务对象已失效，请刷新" } end
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local arr = PBZ.safe(function() return q.Branches end)
local n = PBZ.safe(function() return arr:GetArrayNum() end) or 0
local idx = %d
if idx < 1 or idx > n then return { error = "分支索引无效，请刷新" } end
local raw = arr[idx]
local br = PBZ.safe(function() return raw:get() end) or raw
if not br or not PBZ.isValid(br) then return { error = "分支对象无效" } end
local ids = { br.ID }
local ok, err = pcall(function() comp:FinishQuestBranch(q:GetClass(), ids, true) end)
return { ok = ok, err = err and tostring(err) or nil }
''' % (int(q.get("handle") or 0), int(b.get("index") or 0))
        self._rpc_enqueue_eval(code, self._quest_branch_action_done, 12.0)

    def _quest_all_branches_complete(self):
        qsel = self.quest_listbox.curselection()
        if not qsel:
            messagebox.showinfo("提示", "先选择任务")
            return
        q = self.quest_filtered[qsel[0]]
        pending = [b for b in (q.get("branch_items") or []) if b.get("state") != 2]
        if not pending:
            self.quest_branch_status_var.set("该任务没有未完成的分支")
            return
        qdesc = self.loc.get(q.get("key") or "") or q.get("key") or ("任务 %s" % q.get("handle"))
        if not messagebox.askyesno(
                "确认完成分支",
                "将完成任务的 %d 个未完成分支：\n%s\n\n继续？" % (len(pending), qdesc)):
            self.quest_branch_status_var.set("已取消")
            return
        if not self._quest_take_snapshot("allbranches"):
            return
        self.quest_branch_status_var.set("正在完成该任务全部分支...")
        code = r'''
local q = PBZ.handles[%d]
if not q or not PBZ.isValid(q) then return { error = "任务对象已失效，请刷新" } end
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local arr = PBZ.safe(function() return q.Branches end)
local n = PBZ.safe(function() return arr:GetArrayNum() end) or 0
local ids = {}
for i = 1, n do
  local raw = arr[i]
  local br = PBZ.safe(function() return raw:get() end) or raw
  if br and PBZ.isValid(br) then
    local st = PBZ.safe(function() return br:GetBranchState() end)
    if st ~= 2 then ids[#ids + 1] = br.ID end
  end
end
if #ids == 0 then return { error = "没有未完成分支" } end
local ok, err = pcall(function() comp:FinishQuestBranch(q:GetClass(), ids, true) end)
return { ok = ok, err = err and tostring(err) or nil }
''' % int(q.get("handle") or 0)
        self._rpc_enqueue_eval(code, self._quest_branch_action_done, 12.0)

    def _quest_branch_action_done(self, res):
        if not res.get("ok"):
            self.quest_branch_status_var.set("分支操作失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.quest_branch_status_var.set("分支操作失败：" + str(val.get("err")))
            return
        self.quest_branch_status_var.set("分支完成已发送，刷新中...")
        self.root.after(400, self.quest_refresh)

    def _quest_complete(self):
        sel = self.quest_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择任务")
            return
        q = self.quest_filtered[sel[0]]
        qdesc = self.loc.get(q.get("key") or "") or q.get("key") or ("任务 %s" % q.get("handle"))
        if not messagebox.askyesno(
                "确认完成任务",
                "将直接完成整个任务：\n%s\n\n该任务的所有分支会被标记完成。继续？" % qdesc):
            self.quest_detail_var.set("已取消")
            return
        if not self._quest_take_snapshot("finish"):
            return
        code = r'''
local q = PBZ.handles[%d]
if not q or not PBZ.isValid(q) then return { error = "任务对象已失效，请刷新" } end
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local ok, err = pcall(function() comp:FinishQuest(q:GetClass(), true) end)
return { ok = ok, err = err and tostring(err) or nil }
''' % int(q.get("handle") or 0)
        self.quest_detail_var.set("正在完成任务...")
        self._rpc_enqueue_eval(code, self._quest_action_done, 12.0)

    def _quest_complete_all(self):
        items = [q for q in (getattr(self, "quest_data", None) or []) if not q.get("complete")]
        if not items:
            self.quest_detail_var.set("没有未完成的活跃任务")
            return
        if not messagebox.askyesno(
                "确认完成任务",
                "将完成 %d 个未完成任务（整个任务完成）。\n继续？" % len(items)):
            self.quest_detail_var.set("已取消")
            return
        if not self._quest_take_snapshot("finishall"):
            return
        for q in items:
            code = r'''
local q = PBZ.handles[%d]
if not q or not PBZ.isValid(q) then return { error = "任务对象已失效，请刷新" } end
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local ok, err = pcall(function() comp:FinishQuest(q:GetClass(), true) end)
return { ok = ok, err = err and tostring(err) or nil }
''' % int(q.get("handle") or 0)
            self._rpc_enqueue_eval(code, self._quest_action_done, 12.0)
        self.quest_detail_var.set("已排队完成 %d 个未完成任务" % len(items))

    def _quest_reset_narrative(self):
        if not messagebox.askyesno(
                "确认重置叙事",
                "将调用 PBZNarrativeComponent.ResetNarrativeComponent()。\n"
                "这可能重置全部任务进度；操作前会先尝试创建 pre-quest-reset 存档备份。\n\n继续？"):
            return
        safety = None
        if hasattr(self, "_saves_create_backup"):
            safety = self._saves_create_backup("pre-quest-reset")
            if not safety:
                messagebox.showerror("操作中止", "无法创建存档备份，未执行重置：" + str(self.save_status_var.get()))
                return
        code = r'''
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local ok, err = pcall(function() comp:ResetNarrativeComponent() end)
return { ok = ok, err = err and tostring(err) or nil }
'''
        self.quest_detail_var.set("正在重置叙事组件（pre-quest-reset 已备份）...")
        self._rpc_enqueue_eval(code, self._quest_reset_done, 15.0)

    def _quest_reset_done(self, res):
        if not res.get("ok"):
            self.quest_detail_var.set("重置失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.quest_detail_var.set("重置失败：" + str(val.get("err")))
            return
        self.quest_detail_var.set("重置请求已发送，刷新任务列表...")
        self.root.after(800, self.quest_refresh)

    def _quest_restart_selected(self):
        sel = self.quest_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择任务")
            return
        q = self.quest_filtered[sel[0]]
        qdesc = self.loc.get(q.get("key") or "") or q.get("key") or ("任务 %s" % q.get("handle"))
        if not messagebox.askyesno(
                "确认重新开始任务",
                "将调用 BeginQuestAndRandomBranch(QuestClass) 重新开始：\n%s\n\n"
                "实验功能：可能重置或重新激活该任务的分支；操作前会自动创建 pre-quest-restart 存档备份。\n继续？" % qdesc):
            return
        safety = None
        if hasattr(self, "_saves_create_backup"):
            safety = self._saves_create_backup("pre-quest-restart")
            if not safety:
                messagebox.showerror("操作中止", "无法创建存档备份，未执行重新开始：" + str(self.save_status_var.get()))
                return
        code = r'''
local q = PBZ.handles[%d]
if not q or not PBZ.isValid(q) then return { error = "任务对象已失效，请刷新" } end
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comp = PBZ.safe(function() return pawn.PBZNarrativeComponent end)
if not comp or not comp:IsValid() then return { error = "未找到任务组件" } end
local ok, res = pcall(function() return comp:BeginQuestAndRandomBranch(q:GetClass()) end)
if not ok then return { error = tostring(res) } end
return { ok = true, returned = res and PBZ.safe(function() return res:GetFullName() end) or "" }
''' % int(q.get("handle") or 0)
        self.quest_detail_var.set("正在重新开始所选任务（pre-quest-restart 已备份）...")
        self._rpc_enqueue_eval(code, self._quest_restart_done, 15.0)

    def _quest_restart_done(self, res):
        if not res.get("ok"):
            self.quest_detail_var.set("重新开始失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("error"):
            self.quest_detail_var.set("重新开始失败：" + str(val.get("error")))
            return
        self.quest_detail_var.set("重新开始请求已发送，刷新任务列表...")
        self.root.after(800, self.quest_refresh)

    def _quest_action_done(self, res):
        if not res.get("ok"):
            self.quest_detail_var.set("操作失败：" + str(res.get("error")))
        else:
            self.quest_detail_var.set("操作已发送，刷新中...")
            self.root.after(400, self.quest_refresh)

    # ---------- 装备强化 / 一键 ----------
    def _page_character(self):
        self.character_info_var = tk.StringVar(value="读取中...")
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="角色信息", bg=BG, fg=TEXT, font=(FONT, 13, "bold")).pack(side="left")
        tk.Button(top, text="刷新", command=self.character_refresh, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right")
        card = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=8)
        tk.Label(card, textvariable=self.character_info_var, bg=CARD, fg=TEXT, font=(FONT, 10),
                 justify="left").pack(anchor="w", padx=14, pady=12)
        form_card = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        form_card.pack(fill="x", pady=6)
        tk.Label(form_card, text="Hun 模型形态（仅 NormalHun / SequenceHun；不是多角色切换）", bg=CARD, fg=TEXT, font=(FONT, 10, "bold")).pack(anchor="w", padx=14, pady=(10, 4))
        hunbtns = tk.Frame(form_card, bg=CARD)
        hunbtns.pack(anchor="w", padx=14, pady=(0, 8))
        tk.Button(hunbtns, text="NormalHun（普通）", command=lambda: self._character_set_hun(0),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=4).pack(side="left")
        tk.Button(hunbtns, text="SequenceHun（过场）", command=lambda: self._character_set_hun(1),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=4).pack(side="left", padx=6)
        self.character_hun_status_var = tk.StringVar(value="")
        tk.Label(form_card, textvariable=self.character_hun_status_var, bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", padx=14, pady=(0, 8))
        tk.Label(f, text="本构建 EPBZHunType 仅含 NormalHun 与 SequenceHun；SetHunType 只切换 Hun 的模型形态，不切换可玩角色。\n"
                         "普通形态为 0，过场形态为 1；上方 CurrentHunType 显示当前值。",
                 bg=BG, fg=MUTED, font=(FONT, 9), justify="left").pack(anchor="w", pady=4)
        poss_card = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        poss_card.pack(fill="x", pady=6)
        tk.Label(poss_card, text="角色附身 / 模型切换（实验）", bg=CARD, fg=TEXT,
                 font=(FONT, 10, "bold")).pack(anchor="w", padx=14, pady=(10, 4))
        prow = tk.Frame(poss_card, bg=CARD)
        prow.pack(anchor="w", padx=14, pady=(0, 4))
        tk.Label(prow, text="已加载角色类", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(side="left")
        self.possess_class_var = tk.StringVar(value="")
        self.possess_picker = ttk.Combobox(prow, textvariable=self.possess_class_var, width=34, state="normal")
        self.possess_picker.pack(side="left", padx=6)
        tk.Button(prow, text="扫描已加载类", command=self._possess_scan_classes,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="left", padx=4)
        tk.Button(prow, text="生成并附身", command=self._possess_spawn,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=10).pack(side="left", padx=4)
        tk.Button(prow, text="恢复 Hun", command=self._possess_restore,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=10).pack(side="left", padx=4)
        self.possess_status_var = tk.StringVar(value="")
        tk.Label(poss_card, textvariable=self.possess_status_var, bg=CARD, fg=MUTED, font=(FONT, 9),
                 justify="left", anchor="w").pack(fill="x", padx=14, pady=(0, 6))
        tk.Label(poss_card, text="会生成一个已加载角色 Actor，并让 PlayerController 附身它；实验功能，该角色可能没有完整的玩家技能或界面。恢复 Hun 会重新控制原角色并销毁替身。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), justify="left", wraplength=1050).pack(anchor="w", padx=14, pady=(0, 8))
        return f

    def character_refresh(self):
        code = r'''
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comps = FindAllOf("PBZAppearanceComponent") or {}
local comp = nil
for _, c in ipairs(comps) do
  local owner = PBZ.safe(function() return c:GetOwner() end)
  if owner == pawn then comp = c break end
end
if not comp then comp = comps[1] end
if not comp then return { error = "未找到外观组件" } end
local cid = PBZ.safe(function() return comp.CharacterId end)
local hun = PBZ.safe(function() return comp.CurrentHunType end)
return {
  character_id = PBZ.safe(function() return cid:ToString() end) or tostring(cid),
  hun_type = type(hun) == "number" and hun or -1,
  hun_raw = tostring(hun),
}
'''
        self.character_info_var.set("读取中...")
        self._rpc_enqueue_eval(code, self._character_on_info, 12.0)

    def _character_on_info(self, res):
        if not res.get("ok"):
            self.character_info_var.set("读取失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if val.get("error"):
            self.character_info_var.set("读取失败：" + str(val.get("error")))
            return
        names = {0: "NormalHun（普通模型）", 1: "SequenceHun（过场模型）"}
        hun = val.get("hun_type")
        hun_text = names.get(hun) or ("未知（%s）" % val.get("hun_raw"))
        self.character_info_var.set("CharacterId：%s\nCurrentHunType：%s" % (
            val.get("character_id") or "?", hun_text))

    def _character_set_hun(self, hun_type):
        self.character_hun_status_var.set("正在切换 Hun 模型形态...")
        code = r'''
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local comps = FindAllOf("PBZAppearanceComponent") or {}
local comp = nil
for _, c in ipairs(comps) do
  local owner = PBZ.safe(function() return c:GetOwner() end)
  if owner == pawn then comp = c; break end
end
if not comp then comp = comps[1] end
if not comp then return { error = "未找到外观组件" } end
local before = PBZ.safe(function() return comp.CurrentHunType end)
local ok, err = pcall(function() comp:SetHunType(%d) end)
if not ok then return { error = tostring(err) } end
local after = PBZ.safe(function() return comp.CurrentHunType end)
return { ok = true, before = before, after = after }
''' % int(hun_type)
        self._rpc_enqueue_eval(code, self._character_hun_done, 12.0)

    def _character_hun_done(self, res):
        if not res.get("ok"):
            self.character_hun_status_var.set("切换失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if val.get("error"):
            self.character_hun_status_var.set("切换失败：" + str(val.get("error")))
            return
        names = {0: "NormalHun（普通）", 1: "SequenceHun（过场）"}
        self.character_hun_status_var.set("已切换形态：%s → %s" % (
            names.get(val.get("before"), val.get("before")), names.get(val.get("after"), val.get("after"))))
        self.root.after(300, self.character_refresh)

    def _possess_scan_classes(self):
        code = r'''
local names = {}
ForEachUObject(function(obj)
  if PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n:sub(1, 11) == "BP_Monster_" or n:sub(1, 7) == "BP_NPC_" or n == "BP_Renewal_Hun_C" or n == "BP_RenewalNPC_C" then
      names[n] = true
    end
  end
end)
local out = {}
for k in pairs(names) do out[#out + 1] = k end
table.sort(out)
return out
'''
        self.possess_status_var.set("正在扫描当前已加载的角色类...")
        self._rpc_enqueue_eval(code, self._possess_classes_done, 20.0)

    def _possess_classes_done(self, res):
        if not res.get("ok"):
            self.possess_status_var.set("扫描失败：" + str(res.get("error")))
            return
        val = res.get("value") or []
        names = [str(x) for x in val if isinstance(x, str)] if isinstance(val, list) else []
        if not names:
            self.possess_status_var.set("当前没有扫描到已加载的 BP_Monster / BP_NPC 角色类")
            return
        if hasattr(self, "possess_picker"):
            self.possess_picker["values"] = names
        if not (self.possess_class_var.get() or "").strip():
            self.possess_class_var.set(names[0])
        preview = ", ".join(names[:12]) + (" ..." if len(names) > 12 else "")
        self.possess_status_var.set("已加载角色类 %d 个：%s" % (len(names), preview))

    def _possess_spawn(self):
        raw = (self.possess_class_var.get() or "").strip()
        if not raw:
            messagebox.showinfo("提示", "先填写或扫描已加载的角色类")
            return
        class_name = raw if raw.endswith("_C") else raw + "_C"
        if not all(ch.isalnum() or ch == "_" for ch in class_name):
            messagebox.showinfo("提示", "类名只允许字母、数字和下划线")
            return
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = PBZ.safe(function() return UEHelpers.GetPlayerController() end)
local world = PBZ.safe(function() return UEHelpers.GetWorld() end)
local original = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pc or not world or not original then return { error = "未进入存档" } end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { error = "类未加载：请先扫描已加载类或进入有该角色的场景" } end
local loc = PBZ.safe(function() return original:K2_GetActorLocation() end)
local rot = PBZ.safe(function() return original:K2_GetActorRotation() end)
local fwd = PBZ.safe(function() return original:GetActorForwardVector() end)
if not loc or not fwd then return { error = "读取原始角色位置失败" } end
local to = { X = loc.X + fwd.X * 350, Y = loc.Y + fwd.Y * 350, Z = loc.Z + 20 }
local okSpawn, actor = pcall(function() return world:SpawnActor(cls, to, { Pitch = 0, Yaw = rot and rot.Yaw or 0, Roll = 0 }) end)
if not okSpawn or not actor then return { error = okSpawn and "生成返回空对象" or tostring(actor) } end
local okPos, errPos = pcall(function() return pc:Possess(actor) end)
local after = PBZ.safe(function() return pc.Pawn:GetFullName() end)
local actorFull = PBZ.safe(function() return actor:GetFullName() end)
if not okPos or not after or after ~= actorFull then
  pcall(function() actor:K2_DestroyActor() end)
  return { error = "附身失败：" .. (okPos and "Pawn 未切换" or tostring(errPos)) }
end
return { ok = true, original_handle = PBZ.addHandle(original), actor_handle = PBZ.addHandle(actor),
  original = PBZ.safe(function() return original:GetFullName() end), actor = after, class = target }
'''.replace("__CLASS__", json.dumps(class_name))
        self.possess_status_var.set("正在生成并附身 %s ..." % class_name)
        self._rpc_enqueue_eval(code, self._possess_spawn_done, 25.0)

    def _possess_spawn_done(self, res):
        if not res.get("ok"):
            self.possess_status_var.set("附身失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if not isinstance(val, dict) or val.get("error"):
            self.possess_status_var.set("附身失败：" + str(val.get("error") if isinstance(val, dict) else "返回格式不支持"))
            return
        self.possess_original_handle = val.get("original_handle")
        self.possess_actor_handle = val.get("actor_handle")
        if self.possess_actor_handle is not None and self.possess_actor_handle not in self.spawn_handles:
            self.spawn_handles.append(self.possess_actor_handle)
        self.possess_status_var.set("已附身：%s\n原角色：%s" % (val.get("actor"), val.get("original")))

    def _possess_restore(self):
        orig_handle = getattr(self, "possess_original_handle", None)
        orig_expr = str(int(orig_handle)) if isinstance(orig_handle, (int, float)) else "0"
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = PBZ.safe(function() return UEHelpers.GetPlayerController() end)
if not pc then return { error = "未找到 PlayerController" } end
local current = PBZ.safe(function() return pc.Pawn end)
local original = nil
local h = __HANDLE__
if h > 0 then original = PBZ.handles[h] end
if not original or not PBZ.isValid(original) then
  for _, a in ipairs(FindAllOf("Actor") or {}) do
    if PBZ.isValid(a) then
      local cname = PBZ.safe(function() return a:GetClass():GetFName():ToString() end) or ""
      if cname == "BP_Renewal_Hun_C" then original = a; break end
    end
  end
end
if not original then return { error = "找不到原始 Hun 角色" } end
local ok, err = pcall(function() return pc:Possess(original) end)
local after = PBZ.safe(function() return pc.Pawn:GetFullName() end)
if not ok or not after or after ~= PBZ.safe(function() return original:GetFullName() end) then
  return { error = "恢复失败：" .. (ok and "Pawn 未切换" or tostring(err)) }
end
local destroyed = false
if current and current ~= original and PBZ.isValid(current) then
  local okd = pcall(function() current:K2_DestroyActor() end)
  destroyed = okd
end
return { ok = true, pawn = after, destroyed = destroyed }
'''.replace("__HANDLE__", orig_expr)
        self.possess_status_var.set("正在恢复 Hun 控制...")
        self._rpc_enqueue_eval(code, self._possess_restore_done, 20.0)

    def _possess_restore_done(self, res):
        if not res.get("ok"):
            self.possess_status_var.set("恢复失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if not isinstance(val, dict) or val.get("error"):
            self.possess_status_var.set("恢复失败：" + str(val.get("error") if isinstance(val, dict) else "返回格式不支持"))
            return
        self.possess_original_handle = None
        self.possess_actor_handle = None
        self.possess_status_var.set("已恢复 Hun：%s（替身已销毁=%s）" % (
            val.get("pawn"), "是" if val.get("destroyed") else "否"))
        self.root.after(300, self.character_refresh)

    def _page_cheats(self):
        f = tk.Frame(self.content, bg=BG)
        tk.Label(f, text="以下操作通过游戏内 PBZCheatManager 执行，需要先进入存档。", bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w")
        groups = [
            ("武器强化", [
                ("主武器全部满级", "UpgradeAllMainWeaponsMax"),
                ("杀气武器全部满级", "UpgradeAllShaChiWeaponsMax"),
                ("全部药品满级", "UpgradeAllMedicinesMax"),
                ("主武器全部铸魂", "SnapSoulAllMainWeapons"),
                ("杀气武器全部铸魂", "SnapSoulAllShaChiWeapons"),
            ]),
            ("物品与成长", [
                ("获得全部武器", "GetAllWeapons"),
                ("获得全部药品", "GetAllMedicines"),
                ("获得全部饰品", "GM_GetAllAccessories"),
                ("获得全部物品", "GM_GetAllItems"),
                ("补充全部材料", "GM_FillAllMaterilas"),
                ("激活全部天赋", "GM_ActivateAllTalent"),
                ("图鉴全部发现", "GM_DiscoverAllEnemies"),
                ("回满生命", "GM_FullHeal"),
            ]),
        ]
        for title, items in groups:
            card = tk.LabelFrame(f, text=title, bg=BG, fg=TEXT, font=(FONT, 10, "bold"), padx=10, pady=8)
            card.pack(fill="x", pady=6)
            for i, (label, func) in enumerate(items):
                tk.Button(card, text=label, command=lambda fn=func, lb=label: self.cheat_call(fn, lb),
                          bg="#e8eefb", fg=TEXT, relief="flat", padx=8, pady=6).grid(
                    row=i // 4, column=i % 4, sticky="we", padx=4, pady=4)
            for c in range(4):
                card.grid_columnconfigure(c, weight=1)
        tk.Label(f, textvariable=self.cheat_status_var, bg=BG, fg=MUTED, font=(FONT, 9),
                 wraplength=900, justify="left").pack(anchor="w", pady=6)
        return f

    def cheat_call(self, func, label):
        code = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
if not pc or not pc:IsValid() then return { error = "未进入存档" } end
local cm = PBZ.safe(function() return pc.CheatManager end)
if not cm or not cm:IsValid() then return { error = "未找到 CheatManager（需进入存档）" } end
local ok, err = pcall(function() cm:%s() end)
return { ok = ok, err = err and tostring(err) or nil }
''' % func
        self.cheat_status_var.set("执行中：" + label)
        self._rpc_enqueue_eval(code, lambda res, lb=label: self._cheat_done(res, lb), 12.0)

    def _cheat_done(self, res, label):
        if not res.get("ok"):
            self.cheat_status_var.set("%s：失败 - %s" % (label, res.get("error")))
        else:
            val = res.get("value") or {}
            if val.get("ok"):
                self.cheat_status_var.set("%s：已执行" % label)
            else:
                self.cheat_status_var.set("%s：失败 - %s" % (label, val.get("err") or "未知错误"))

    # ---------- 外观 ----------
    OUTFIT_HELPER = r'''
local function getComp()
  local pawn = PBZ.playerPawn()
  local comps = FindAllOf("PBZAppearanceComponent") or {}
  local comp = nil
  for _, c in ipairs(comps) do
    local owner = PBZ.safe(function() return c:GetOwner() end)
    if owner == pawn then comp = c break end
  end
  if not comp then comp = comps[1] end
  return comp
end
'''

    def _page_appearance(self):
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, textvariable=self.outfit_count_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left")
        tk.Button(top, text="刷新", command=self.outfit_refresh, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="解锁全部", command=self._outfit_unlock_all, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Label(f, text="解锁 / 装备外观套装；要卸下当前外观，点“装备默认”。ID 来自 PBZAppearanceComponent。", bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(4, 0))
        lb = tk.Listbox(f, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none", relief="flat", highlightthickness=1)
        sb = ttk.Scrollbar(f, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, pady=6)
        sb.pack(side="left", fill="y", pady=6)
        self.outfit_listbox = lb
        self.outfit_current = []
        btns = tk.Frame(f, bg=BG)
        btns.pack(side="left", fill="y", padx=(10, 0), pady=6)
        tk.Button(btns, text="解锁选中", command=lambda: self._outfit_action("unlock"), bg=ACCENT, fg="white", relief="flat", padx=10, pady=5).pack(fill="x")
        tk.Button(btns, text="装备选中", command=lambda: self._outfit_action("equip"), bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=5).pack(fill="x", pady=6)
        tk.Button(btns, text="装备默认", command=self._outfit_equip_default, bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=5).pack(fill="x")
        return f

    def outfit_refresh(self):
        code = self.OUTFIT_HELPER + r'''
local comp = getComp()
if not comp or not comp:IsValid() then return { error = "未找到外观组件（需进入存档）" } end
local function asList(x)
  local t = {}
  if x == nil then return t end
  local function unwrap(v)
    if v == nil then return nil end
    local g = PBZ.safe(function() return v:get() end)
    if g ~= nil then return g end
    return v
  end
  local n = PBZ.safe(function() return x:GetArrayNum() end)
  if type(n) == "number" then
    for i = 1, n do t[#t + 1] = unwrap(x[i]) end
  elseif type(x) == "table" then
    for i = 1, #x do t[#t + 1] = unwrap(x[i]) end
  end
  return t
end
local function names(x)
  local t = {}
  for _, v in ipairs(asList(x)) do
    t[#t + 1] = PBZ.safe(function() return v:ToString() end) or tostring(v)
  end
  return t
end
local owned = names(PBZ.safe(function() return comp:GetOwnedOutfits() end))
local locked = names(PBZ.safe(function() return comp:GetLockedOutfits() end))
local cur = PBZ.safe(function() return comp:GetCurrentOutfit() end)
return { owned = owned, locked = locked, current = cur and (PBZ.safe(function() return cur:ToString() end) or tostring(cur)) or "" }
'''
        self.outfit_count_var.set("读取中...")
        self._rpc_enqueue_eval(code, self._outfit_on_list, 12.0)

    def _outfit_on_list(self, res):
        if not res.get("ok"):
            self.outfit_count_var.set("读取失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        self.outfit_state = {
            "owned": val.get("owned") or [],
            "locked": val.get("locked") or [],
            "current": val.get("current") or "",
        }
        if hasattr(self, "outfit_listbox"):
            lb = self.outfit_listbox
            lb.delete(0, tk.END)
            rows = []
            for x in self.outfit_state["locked"]:
                rows.append(("locked", x))
            for x in self.outfit_state["owned"]:
                rows.append(("owned", x))
            self.outfit_current = rows
            for kind, x in rows:
                mark = "●" if x == self.outfit_state["current"] else "○"
                label = self._appearance_label(x)
                lb.insert(tk.END, "%s [%s] %s" % (mark, "已解锁" if kind == "owned" else "未解锁", label))
            self.outfit_count_var.set("已拥有 %d / 未解锁 %d / 当前 %s" % (
                len(self.outfit_state["owned"]), len(self.outfit_state["locked"]),
                self.outfit_state["current"] or "-"))

    def _appearance_label(self, outfit_id):
        if not hasattr(self, "_appearance_name_cache"):
            data = _read_json(os.path.join(self.data_dir, "appearances_zh.json")) or []
            self._appearance_name_cache = {
                x.get("id"): (x.get("name") or x.get("id"))
                for x in data if isinstance(x, dict)
            }
        return self._appearance_name_cache.get(outfit_id) or self.loc.get(outfit_id, "") or outfit_id

    def _outfit_action(self, action):
        sel = self.outfit_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择外观")
            return
        kind, outfit_id = self.outfit_current[sel[0]]
        if action == "unlock" and kind == "owned":
            return
        if action == "equip":
            call = "EquipOutfit(FName(id), false)"
        elif action == "unlock":
            call = "UnlockOutfit(FName(id))"
        else:
            call = "RevokeOutfit(FName(id))"
        code = self.OUTFIT_HELPER + r'''
local comp = getComp()
if not comp or not comp:IsValid() then return { error = "未找到外观组件" } end
local id = %s
local ret
local ok, err = pcall(function() ret = comp:%s end)
return { ok = ok, err = err and tostring(err) or nil, ret = ret }
''' % (json.dumps(outfit_id), call)
        self.outfit_count_var.set("执行中...")
        self._rpc_enqueue_eval(code, self._outfit_action_done, 12.0)

    def _outfit_equip_default(self):
        code = self.OUTFIT_HELPER + r'''
local comp = getComp()
if not comp or not comp:IsValid() then return { error = "未找到外观组件" } end
local id = "Hun_OutFit_Default"
if PBZ.safe(function() return comp:IsOutfitOwned(FName(id)) end) == false then
  PBZ.safe(function() comp:UnlockOutfit(FName(id)) end)
end
local ret
local ok, err = pcall(function() ret = comp:EquipOutfit(FName(id), false) end)
return { ok = ok, err = err and tostring(err) or nil, ret = ret }
'''
        self.outfit_count_var.set("执行中...")
        self._rpc_enqueue_eval(code, self._outfit_action_done, 12.0)

    def _outfit_action_done(self, res):
        if not res.get("ok"):
            self.outfit_count_var.set("操作失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and (val.get("ok") is False or val.get("ret") is False):
            self.outfit_count_var.set("操作失败：" + str(val.get("err") or "游戏返回 false"))
            return
        self.root.after(400, self.outfit_refresh)

    def _outfit_unlock_all(self):
        items = self.outfit_state.get("locked") or []
        if not items:
            return
        for outfit_id in items:
            code = self.OUTFIT_HELPER + r'''
local comp = getComp()
if not comp or not comp:IsValid() then return { error = "未找到外观组件" } end
local id = %s
local ok, err = pcall(function() comp:UnlockOutfit(FName(id)) end)
return { ok = ok, err = err and tostring(err) or nil }
''' % json.dumps(outfit_id)
            self._rpc_enqueue_eval(code, self._outfit_action_done, 12.0)
        self.outfit_count_var.set("正在解锁全部外观（排队执行）...")

    # ---------- 召唤 / Boss ----------
    def _page_summon(self):
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left")
        tk.Entry(top, textvariable=self.summon_search_var, width=22, relief="solid", bd=1).pack(side="left", padx=6)
        ttk.Combobox(top, textvariable=self.summon_filter_var, values=["全部", "普通敌人", "Boss", "场景内"],
                     state="readonly", width=8).pack(side="left", padx=6)
        tk.Label(top, textvariable=self.summon_count_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=6)
        tk.Button(top, text="扫描场景", command=self._summon_scan_scene, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=8).pack(side="left", padx=4)
        tk.Button(top, text="拉到面前（仅场景内）", command=self._summon_selected, bg=ACCENT, fg="white", relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="直接生成（实验，需类已加载）", command=self._summon_spawn_direct, bg="#fff1e6", fg=TEXT,
                  relief="flat", padx=8).pack(side="right", padx=4)
        tk.Button(top, text="清除本次生成", command=self._summon_clear, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=8).pack(side="right", padx=4)
        tk.Label(f, text="“拉到面前”只从当前场景里找同类型存活敌人并传送到你面前；“直接生成”用运行期已加载的对应 Actor 类调用 World.SpawnActor 创建新对象，类尚未加载时会提示失败。\n"
                         "列表里的 [场景×N] 表示当前场景扫描到 N 个该类型敌人；生成后的对象可在“清除本次生成”里销毁。",
                 bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(2, 0))
        custom = tk.Frame(f, bg=BG)
        custom.pack(fill="x", pady=(4, 0))
        tk.Label(custom, text="已加载角色类", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left")
        self.spawn_class_var = tk.StringVar(value="")
        self.spawn_class_picker = ttk.Combobox(custom, textvariable=self.spawn_class_var, width=36, state="normal")
        self.spawn_class_picker.pack(side="left", padx=6)
        tk.Button(custom, text="扫描已加载类", command=self._summon_scan_loaded_classes,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="left", padx=4)
        tk.Button(custom, text="按类名生成", command=self._summon_spawn_custom,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="left")
        tk.Label(custom, text="可手动输入或先扫描", bg=BG, fg=MUTED, font=(FONT, 8)).pack(side="left", padx=8)
        lb = tk.Listbox(f, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none", relief="flat", highlightthickness=1)
        sb = ttk.Scrollbar(f, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, pady=6)
        sb.pack(side="left", fill="y", pady=6)
        self.summon_listbox = lb
        self.summon_filtered = []
        tk.Label(f, textvariable=self.spawn_status_var, bg=BG, fg=MUTED, font=(FONT, 9), wraplength=900,
                 justify="left").pack(side="left", fill="y", padx=(10, 0), pady=6, anchor="n")
        return f

    def _summon_present_counts(self):
        keys = getattr(self, "_summon_codex_keys", None)
        if keys is None:
            keys = set(str(it.get("key") or "") for it in self.codex_data if it.get("key"))
            self._summon_codex_keys = keys
        counts = {}
        data = self.actors or {}
        for a in data.get("actors") or []:
            cls = str(a.get("class") or "")
            if not cls:
                continue
            key = cls[:-2] if cls.endswith("_C") else cls
            if key not in keys:
                continue
            hp = a.get("hp")
            if isinstance(hp, (int, float)) and hp <= 0:
                continue
            counts[key] = counts.get(key, 0) + 1
        return counts

    def _summon_scan_scene(self):
        self.actor_request += 1
        self.write_config()
        self.spawn_status_var.set("正在扫描场景敌人...")
        self.root.after(1200, lambda: self.load_actors(force=True))

    def refresh_summon_list(self):
        if not hasattr(self, "summon_listbox"):
            return
        flt = self.summon_filter_var.get()
        q = self.summon_search_var.get().strip().lower()
        present = self._summon_present_counts()
        rows = []
        for it in self.codex_data:
            if flt == "Boss" and not it.get("boss"):
                continue
            if flt == "普通敌人" and it.get("boss"):
                continue
            count = present.get(it.get("key"), 0)
            if flt == "场景内" and not count:
                continue
            name = str(it.get("name") or it.get("key") or "")
            if q and q not in name.lower() and q not in str(it.get("key") or "").lower():
                continue
            rows.append(it)
        self.summon_filtered = rows
        self.summon_listbox.delete(0, tk.END)
        for it in rows:
            tag = "BOSS" if it.get("boss") else "普通"
            count = present.get(it.get("key"), 0)
            label = "[%s] %s" % (tag, it.get("name") or it.get("key"))
            if count:
                label += "  [场景×%d]" % count
            self.summon_listbox.insert(tk.END, label)
        self.summon_count_var.set("%d 个 / 场景内 %d 类" % (len(rows), len(present)))

    def _summon_selected(self):
        sel = self.summon_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择敌人")
            return
        it = self.summon_filtered[sel[0]]
        name = it.get("key")
        code = r'''
local pawn = PBZ.playerPawn()
if not pawn then return { error = "未进入存档" } end
local name = %s
local loc = pawn:K2_GetActorLocation()
local fwd = pawn:GetActorForwardVector()
local best, bestD = nil, nil
for _, a in ipairs(FindAllOf("Actor") or {}) do
  local cls = PBZ.safe(function() return a:GetClass():GetFName():ToString() end)
  if cls == name or cls == name .. "_C" then
    local hp = PBZ.safe(function() return a.AttributeSetBase.Health.CurrentValue end)
    if hp == nil or hp > 0 then
      local l = PBZ.safe(function() return a:K2_GetActorLocation() end)
      if l then
        local dx, dy, dz = l.X - loc.X, l.Y - loc.Y, l.Z - loc.Z
        local d = dx * dx + dy * dy + dz * dz
        if bestD == nil or d < bestD then best, bestD = a, d end
      end
    end
  end
end
if not best then return { error = "当前场景没有这种存活敌人；本版本不生成新对象" } end
local to = { X = loc.X + fwd.X * 300, Y = loc.Y + fwd.Y * 300, Z = loc.Z }
local rot = PBZ.safe(function() return best:K2_GetActorRotation() end) or { Pitch = 0, Yaw = 0, Roll = 0 }
local ok, err = pcall(function() return best:K2_TeleportTo(to, rot) end)
if not ok then return { error = tostring(err) } end
local after = PBZ.safe(function() return best:K2_GetActorLocation() end)
return { ok = true,
  full = PBZ.safe(function() return best:GetFullName() end),
  x = after and after.X, y = after and after.Y, z = after and after.Z }
''' % json.dumps(name)
        self.spawn_status_var.set("正在拉取场景中的 %s ..." % (it.get("name") or name))
        self._rpc_enqueue_eval(code, self._summon_done, 20.0)

    def _summon_done(self, res):
        if not res.get("ok"):
            self.spawn_status_var.set("拉取失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if val.get("error"):
            self.spawn_status_var.set("拉取失败：" + str(val.get("error")))
            return
        self.spawn_status_var.set("已拉到面前：%s\n位置 (%.0f, %.0f, %.0f)" % (
            val.get("full") or "", val.get("x") or 0, val.get("y") or 0, val.get("z") or 0))

    def _summon_spawn_direct(self):
        sel = self.summon_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择敌人")
            return
        it = self.summon_filtered[sel[0]]
        key = str(it.get("key") or "")
        class_name = key if key.endswith("_C") else key + "_C"
        code = r'''
local UEHelpers = require("UEHelpers")
local world = PBZ.safe(function() return UEHelpers.GetWorld() end)
local pawn = PBZ.safe(function() return PBZ.playerPawn() end)
if not world or not pawn then return { error = "未进入存档" } end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { error = "类未加载：请先进入有该敌人的场景或等游戏加载" } end
local loc = PBZ.safe(function() return pawn:K2_GetActorLocation() end)
local rot = PBZ.safe(function() return pawn:K2_GetActorRotation() end)
local fwd = PBZ.safe(function() return pawn:GetActorForwardVector() end)
if not loc or not fwd then return { error = "读取玩家位置失败" } end
local to = { X = loc.X + fwd.X * 350, Y = loc.Y + fwd.Y * 350, Z = loc.Z + 20 }
local rotTable = { Pitch = 0, Yaw = rot and rot.Yaw or 0, Roll = 0 }
local ok, actor = pcall(function() return world:SpawnActor(cls, to, rotTable) end)
if not ok then return { error = tostring(actor) } end
if actor == nil then return { error = "SpawnActor 返回空对象" } end
local handle = PBZ.addHandle(actor)
return { ok = true, handle = handle, full = PBZ.safe(function() return actor:GetFullName() end),
  x = to.X, y = to.Y, z = to.Z, class = target }
'''.replace("__CLASS__", json.dumps(class_name))
        self.spawn_status_var.set("正在直接生成 %s ..." % (it.get("name") or class_name))
        self._rpc_enqueue_eval(code, self._summon_spawn_done, 20.0)

    def _summon_spawn_done(self, res):
        if not res.get("ok"):
            self.spawn_status_var.set("直接生成失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if val.get("error"):
            self.spawn_status_var.set("直接生成失败：" + str(val.get("error")))
            return
        handle = val.get("handle")
        if handle is not None and handle not in self.spawn_handles:
            self.spawn_handles.append(handle)
        self.spawn_status_var.set("已直接生成：%s\n位置 (%.0f, %.0f, %.0f)" % (
            val.get("full") or val.get("class") or "", val.get("x") or 0, val.get("y") or 0, val.get("z") or 0))

    def _summon_spawn_custom(self):
        raw = (self.spawn_class_var.get() or "").strip()
        if not raw:
            messagebox.showinfo("提示", "先填写已加载的角色类名")
            return
        class_name = raw if raw.endswith("_C") else raw + "_C"
        if not all(ch.isalnum() or ch == "_" for ch in class_name):
            messagebox.showinfo("提示", "类名只允许字母、数字和下划线")
            return
        code = r'''
local UEHelpers = require("UEHelpers")
local world = PBZ.safe(function() return UEHelpers.GetWorld() end)
local pawn = PBZ.safe(function() return PBZ.playerPawn() end)
if not world or not pawn then return { error = "未进入存档" } end
local target = __CLASS__
local cls = nil
ForEachUObject(function(obj)
  if cls == nil and PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n == target then cls = obj end
  end
end)
if not cls then return { error = "类未加载：请确认类名，或先进入有该角色的场景" } end
local loc = PBZ.safe(function() return pawn:K2_GetActorLocation() end)
local rot = PBZ.safe(function() return pawn:K2_GetActorRotation() end)
local fwd = PBZ.safe(function() return pawn:GetActorForwardVector() end)
if not loc or not fwd then return { error = "读取玩家位置失败" } end
local to = { X = loc.X + fwd.X * 350, Y = loc.Y + fwd.Y * 350, Z = loc.Z + 20 }
local rotTable = { Pitch = 0, Yaw = rot and rot.Yaw or 0, Roll = 0 }
local ok, actor = pcall(function() return world:SpawnActor(cls, to, rotTable) end)
if not ok then return { error = tostring(actor) } end
if actor == nil then return { error = "SpawnActor 返回空对象" } end
local handle = PBZ.addHandle(actor)
return { ok = true, handle = handle, full = PBZ.safe(function() return actor:GetFullName() end),
  x = to.X, y = to.Y, z = to.Z, class = target }
'''.replace("__CLASS__", json.dumps(class_name))
        self.spawn_status_var.set("正在按类名直接生成 %s ..." % class_name)
        self._rpc_enqueue_eval(code, self._summon_spawn_done, 20.0)

    def _summon_scan_loaded_classes(self):
        code = r'''
local names = {}
ForEachUObject(function(obj)
  if PBZ.safe(function() return obj:IsClass() end) == true then
    local n = PBZ.safe(function() return obj:GetFName():ToString() end) or ""
    if n:sub(1, 11) == "BP_Monster_" or n:sub(1, 7) == "BP_NPC_" or n == "BP_Renewal_Hun_C" or n == "BP_RenewalNPC_C" then
      names[n] = true
    end
  end
end)
local out = {}
for k in pairs(names) do out[#out + 1] = k end
table.sort(out)
return out
'''
        self.spawn_status_var.set("正在扫描当前已加载的角色类...")
        self._rpc_enqueue_eval(code, self._summon_loaded_classes_done, 20.0)

    def _summon_loaded_classes_done(self, res):
        if not res.get("ok"):
            self.spawn_status_var.set("扫描已加载类失败：" + str(res.get("error")))
            return
        val = res.get("value") or []
        names = [str(x) for x in val if isinstance(x, str)] if isinstance(val, list) else []
        if not names:
            self.spawn_status_var.set("当前没有扫描到已加载的 BP_Monster / BP_NPC / Boss 类")
            return
        if hasattr(self, "spawn_class_picker"):
            self.spawn_class_picker["values"] = names
        if not (self.spawn_class_var.get() or "").strip():
            self.spawn_class_var.set(names[0])
        preview = ", ".join(names[:12]) + (" ..." if len(names) > 12 else "")
        self.spawn_status_var.set("已加载角色类 %d 个：%s" % (len(names), preview))

    def _summon_clear(self):
        if not self.spawn_handles:
            self.spawn_status_var.set("本次没有召唤过对象")
            return
        ids = ",".join(str(int(h)) for h in self.spawn_handles)
        code = r'''
local ids = {%s}
local destroyed = 0
for _, h in ipairs(ids) do
  local a = PBZ.handles[h]
  if a and PBZ.isValid(a) then
    local ok = pcall(function() a:K2_DestroyActor() end)
    if ok then destroyed = destroyed + 1 end
  end
end
return { destroyed = destroyed }
''' % ids
        self.spawn_handles = []
        self.spawn_status_var.set("正在清除本次召唤...")
        self._rpc_enqueue_eval(code, lambda res: self.spawn_status_var.set(
            "已清除 %s 个" % ((res.get("value") or {}).get("destroyed") if res.get("ok") else res.get("error"))), 12.0)
