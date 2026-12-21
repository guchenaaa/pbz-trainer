#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
影之刃零修改器 2.2 —— 外部管理器，配合 UE4SS 模组 PBZTrainer 2.2。
写 runtime/config.json，读 telemetry-*.jsonl / inventory.json / actors.json / discover.txt / parry-cmd.txt。
仅使用 Python 标准库。
"""
import argparse
import ctypes
import glob
import json
import math
import os
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pages_advanced import AdvancedPagesMixin
from pages_weapons import WeaponsMixin
from pages_esp import EspMixin
from pages_skills import SkillsMixin
from pages_catalog import CatalogMixin
from pages_buff import BuffMixin
from pages_saves import SavesMixin

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    BUNDLE_DIR = APP_DIR
DATA_DIR = os.path.join(BUNDLE_DIR, "data")
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
POSITIONS_PATH = os.path.join(APP_DIR, "positions.json")

BG = "#eef3fb"
CARD = "#ffffff"
SIDEBAR = "#f8faff"
BORDER = "#e1e8f3"
ACCENT = "#3d7cf6"
TEXT = "#263247"
MUTED = "#8793a8"
FONT = "Microsoft YaHei UI"

FOV_LOOP_CODE = r'''
if PBZ.fovOverrideStarted then return "already" end
PBZ.fovOverrideStarted = true
local UEHelpers = require("UEHelpers")
local CONTROL = PBZ.runtime .. "/fov_override.txt"
local target = nil

local function readFile()
  local f = io.open(CONTROL, "rb")
  if not f then return nil end
  local s = f:read("a")
  f:close()
  return s
end

local function tick()
  local ctl = readFile()
  local newTarget = nil
  if ctl then
    local t, stamp = ctl:match("([%d%.]+)%s+(%d+)")
    local ts = stamp and tonumber(stamp) or 0
    local n = t and tonumber(t) or 0
    if math.abs(os.time() - ts) <= 8 and n >= 30 and n <= 140 then
      newTarget = n
    end
  end
  target = newTarget
  if not target then return end
  local pc = UEHelpers.GetPlayerController()
  local cam = pc and PBZ.safe(function() return pc.PlayerCameraManager end)
  local comp = cam and PBZ.safe(function() return cam:GetCurrentActivateCameraComponent() end)
  if not comp then return end
  local fb = PBZ.safe(function() return comp.Filmback end)
  local sw = PBZ.safe(function() return fb.SensorWidth end) or 23.76
  local focal = sw / (2 * math.tan(math.rad(target) / 2))
  PBZ.safe(function() comp.CurrentFocalLength = focal end)
end

PBZ.fovOverrideHandle = LoopInGameThreadWithDelay(16, function()
  local ok, err = pcall(tick)
  if not ok then PBZ.log("fov loop error: %s", tostring(err)) end
end)
return "loop started"
'''

AUTOPICKUP_LOOP_CODE = r'''
if PBZ.autoPickupStarted then return "already" end
PBZ.autoPickupStarted = true
local CONTROL = PBZ.runtime .. "/autopickup.txt"
local enabled = false
local ticks = 0

local function readFile()
  local f = io.open(CONTROL, "rb")
  if not f then return nil end
  local s = f:read("a")
  f:close()
  return s
end

PBZ.autoPickupHandle = LoopInGameThreadWithDelay(16, function()
  ticks = ticks + 1
  if ticks % 30 ~= 0 then return end
  local ctl = readFile()
  local stamp = ctl and tonumber(ctl:match("^1%s+(%d+)")) or 0
  enabled = stamp and math.abs(os.time() - stamp) <= 8 or false
  if not enabled then return end
  local actors = PBZ.safe(function() return FindAllOf("PBZPickupActor") end) or {}
  for _, a in ipairs(actors) do
    if PBZ.isValid(a) then
      PBZ.safe(function() a.bAutoPickup = true end)
    end
  end
end)
return "loop started"
'''

AUTOQTE_LOOP_CODE = r'''
if PBZ.autoQteStarted then return "already" end
PBZ.autoQteStarted = true
local UEHelpers = require("UEHelpers")
local CONTROL = PBZ.runtime .. "/autoqte.txt"
local called = {}
local ticks = 0

local function readFile()
  local f = io.open(CONTROL, "rb")
  if not f then return nil end
  local s = f:read("a")
  f:close()
  return s
end

PBZ.autoQteHandle = LoopInGameThreadWithDelay(16, function()
  ticks = ticks + 1
  if ticks % 30 ~= 0 then return end
  local ctl = readFile()
  local stamp = ctl and tonumber(ctl:match("^1%s+(%d+)")) or 0
  local enabled = stamp and math.abs(os.time() - stamp) <= 8 or false
  if not enabled then
    called = {}
    return
  end
  local pc = UEHelpers.GetPlayerController()
  if not pc then return end
  local current = {}
  for _, name in ipairs({"PBZQTEObject", "PBZQTEObject_Hold", "PBZQTEObject_Pressed"}) do
    local arr = PBZ.safe(function() return FindAllOf(name) end) or {}
    for _, o in ipairs(arr) do
      if PBZ.isValid(o) then
        local key = tostring(o)
        current[key] = true
        if not called[key] then
          called[key] = true
          PBZ.safe(function() pc:FinishQTEObject(o) end)
        end
      end
    end
  end
  for k in pairs(called) do
    if not current[k] then called[k] = nil end
  end
end)
return "loop started"
'''

ATTRS = [
    ("hp", "生命值", True),
    ("hpMax", "生命上限", False),
    ("attack", "攻击力", False),
    ("shachi", "杀气", True),
    ("shachiMax", "杀气上限", False),
    ("armorBreak", "破甲力", False),
    ("shachiRecovery", "杀气回复", False),
    ("dark", "暗源", True),
    ("darkMax", "暗源上限", False),
    ("walk", "步行速度", False),
    ("jog", "慢跑速度", False),
    ("sprint", "冲刺速度", False),
    ("crouch", "蹲行速度", False),
]
EXTRA_ATTRS = [("spirit", "精纯杀气", True)]

WEAPON_KW = ["刀", "剑", "枪", "戟", "斧", "锤", "弓", "弩", "鞭", "棍", "杖", "爪", "刃", "双刺", "拳套", "钩"]
ARMOR_KW = ["甲", "衣", "袍", "冠", "帽", "靴", "履", "护腕", "护腿", "披风", "饰品", "佩", "环", "坠", "帛", "巾"]
MED_KW = ["药", "丹", "丸", "散", "膏"]

NAV_ITEMS = [
    ("section", "信息编辑"),
    ("button", "角色属性", "attr", {}),
    ("button", "金币资源", "money", {}),
    ("button", "成就管理", "achievements", {}),
    ("button", "任务管理", "quests", {}),
    ("button", "状态管理", "buff", {}),
    ("section", "召唤 / 挑战"),
    ("button", "生物召唤", "summon", {}),
    ("button", "首领挑战", "summon", {"boss": True}),
    ("section", "物品添加"),
    ("button", "武器", "item", {"filter": "武器"}),
    ("button", "防具", "item", {"filter": "防具"}),
    ("button", "道具", "item", {"filter": "全部"}),
    ("button", "物品图鉴", "catalog", {}),
    ("button", "装备强化", "weapons", {}),
    ("button", "记忆之花", "skills", {"filter": "记忆之花"}),
    ("button", "外观解锁", "appearance", {}),
    ("button", "角色信息", "character", {}),
    ("button", "技能 / 能力", "skills", {}),
    ("section", "辅助"),
    ("button", "常用", "common", {}),
    ("button", "透视", "esp", {}),
    ("button", "世界传送", "teleport", {}),
    ("button", "存档备份", "saves", {}),
    ("section", ""),
    ("button", "探测 / 高级", "probe", {"keyword": ""}),
    ("button", "设置", "settings", {}),
]

NAV_ICONS = {
    "角色属性": "◆", "金币资源": "●", "成就管理": "★", "任务管理": "≡",
    "状态管理": "✦", "生物召唤": "◈", "首领挑战": "♛", "武器": "⚔",
    "防具": "◇", "道具": "○", "物品图鉴": "▣", "装备强化": "⚒",
    "记忆之花": "✿", "外观解锁": "❖", "角色信息": "☺", "技能 / 能力": "✧",
    "常用": "⚙", "透视": "◎", "世界传送": "➤", "存档备份": "▤",
    "探测 / 高级": "⌕", "设置": "⚙",
}


# ---------------- 基础工具 ----------------
def load_settings():
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    except OSError:
        return False
    for _ in range(6):
        try:
            os.replace(tmp, path)
            return True
        except OSError:
            time.sleep(0.02)
    return False


def steam_runtime_candidates():
    out = []
    vdfs = []
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    for base in (pf86, pf):
        for hit in glob.glob(os.path.join(base, "*", "steamapps", "libraryfolders.vdf")):
            vdfs.append(hit)
    for drive in ("C", "D", "E", "F"):
        hit = os.path.join(drive + ":\\", "Steam", "steamapps", "libraryfolders.vdf")
        if os.path.isfile(hit):
            vdfs.append(hit)
    libs = []
    for vdf in dict.fromkeys(vdfs):
        libs.append(os.path.dirname(os.path.dirname(os.path.dirname(vdf))))
        try:
            with open(vdf, encoding="utf-8", errors="ignore") as f:
                txt = f.read()
        except OSError:
            continue
        for p in re.findall(r'"path"\s+"([^"]+)"', txt):
            libs.append(p.replace("\\\\", "\\"))
    for lib in dict.fromkeys(libs):
        game = os.path.join(lib, "steamapps", "common", "PBZ")
        if not os.path.isdir(game):
            continue
        for rel in (
            os.path.join("platform", "steam", "ue4ss", "Mods", "PBZTrainer", "runtime"),
            os.path.join("ue4ss", "Mods", "PBZTrainer", "runtime"),
        ):
            out.append(os.path.join(game, rel))
        try:
            out.extend(glob.glob(os.path.join(game, "**", "PBZTrainer", "runtime"), recursive=True))
        except OSError:
            pass
    return out


def pick_runtime_dir(explicit, root):
    if explicit:
        return os.path.abspath(explicit)
    saved = load_settings().get("runtime_dir")
    if saved and os.path.isdir(saved):
        return saved
    for cand in steam_runtime_candidates():
        if os.path.isdir(cand):
            save_settings({"runtime_dir": cand})
            return cand
    if root is not None:
        chosen = filedialog.askdirectory(
            parent=root,
            title="选择游戏模组的运行文件夹（通常位于游戏的 ue4ss\\Mods\\PBZTrainer\\runtime）",
        )
        if chosen:
            save_settings({"runtime_dir": chosen})
            return chosen
    return None


def tail_json_line(path, size=262144):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            total = f.tell()
            f.seek(max(0, total - size))
            data = f.read()
    except OSError:
        return None
    for line in reversed(data.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            continue
    return None


def safe_int(v, default=0):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return default


def fmt_num(v):
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        if float(v).is_integer():
            return str(int(v))
        return ("%.2f" % v).rstrip("0").rstrip(".")
    return str(v)


# ---------------- 键盘 / 鼠标（自动弹反） ----------------
def game_foreground():
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return False
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not h:
            return False
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(1024)
            if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return False
            return os.path.basename(buf.value).lower() == "pbz.exe"
        finally:
            kernel32.CloseHandle(h)
    except Exception:
        return False


def send_mouse(right_down):
    try:
        user32 = ctypes.windll.user32
        if right_down:
            user32.mouse_event(0x0008, 0, 0, 0, 0)   # RIGHTDOWN
        else:
            user32.mouse_event(0x0010, 0, 0, 0, 0)   # RIGHTUP
    except Exception:
        pass


def send_left_mouse(left_down):
    try:
        user32 = ctypes.windll.user32
        if left_down:
            user32.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
        else:
            user32.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP
    except Exception:
        pass


def send_key(vk, down):
    try:
        user32 = ctypes.windll.user32
        user32.keybd_event(vk, 0, 0 if down else 2, 0)
    except Exception:
        pass


def decode_rpc(x):
    """把模组 rpcPlain 输出的 {array}/{map} 转成普通 Python 值。"""
    if isinstance(x, dict):
        if "map" in x and isinstance(x["map"], list):
            out = {}
            for pair in x["map"]:
                out[str(pair.get("key"))] = decode_rpc(pair.get("value"))
            return out
        if "array" in x and isinstance(x["array"], list):
            return [decode_rpc(i) for i in x["array"]]
    return x


# ---------------- 主窗口 ----------------
class App(AdvancedPagesMixin, WeaponsMixin, EspMixin, SkillsMixin, CatalogMixin, BuffMixin, SavesMixin):
    def __init__(self, root, runtime):
        self.root = root
        self.runtime = runtime
        os.makedirs(runtime, exist_ok=True)
        prev = read_json(os.path.join(runtime, "config.json"))
        if not isinstance(prev, dict):
            prev = {}
        self.revision = safe_int(prev.get("revision"), 0)
        self.item_seq = max([safe_int(op.get("seq"), 0) for op in (prev.get("itemOps") or [])] + [0])
        self.player_seq = max([safe_int(op.get("seq"), 0) for op in (prev.get("playerOps") or [])] + [0])
        self.item_ops = []
        self.player_ops = []
        self.inventory_request = safe_int(prev.get("inventoryRequest"), 0)
        self.discover_request = safe_int(prev.get("discoverRequest"), 0)
        self.actor_request = safe_int(prev.get("actorRequest"), 0)
        self.inventory_request_ts = 0.0
        self.actor_request_ts = 0.0
        self.telemetry = {}
        self.autoexec_sent = 0
        self.autocombo_sent = 0
        self.telemetry_path = None
        self.telemetry_mtime = None
        self.inventory = None
        self.inventory_mtime = None
        self.actors = None
        self.actors_mtime = None
        self.current_page = None
        self.current_probe_keyword = ""
        self.parry_session = None
        self.parry_last_seq = 0
        self.positions = self._load_positions()
        self.data_dir = DATA_DIR
        self.app_dir = APP_DIR
        self.achievements_data = read_json(os.path.join(self.data_dir, "achievements_zh.json")) or []
        self.codex_data = read_json(os.path.join(self.data_dir, "codex_enemies.json")) or []
        self.loc = {}
        try:
            with open(os.path.join(self.data_dir, "loc_zh.tsv"), encoding="utf-8") as f:
                for line in f:
                    k, sep, v = line.rstrip("\n").partition("\t")
                    if sep:
                        self.loc[k] = v
        except OSError:
            pass
        rpc_res = read_json(os.path.join(runtime, "rpc_result.json"))
        self.rpc_seq = safe_int(rpc_res.get("seq"), 0) if isinstance(rpc_res, dict) else 0
        rpc_file = os.path.join(runtime, "rpc.json")
        try:
            if os.path.exists(rpc_file) and time.time() - os.path.getmtime(rpc_file) > 30:
                os.remove(rpc_file)
        except OSError:
            pass
        self.rpc_queue = []
        self.rpc_inflight = None
        self.ach_states = {}
        self.ach_filtered = []
        self.ach_pending = 0
        self.quest_data = []
        self.outfit_state = {"owned": [], "locked": [], "current": ""}
        self.spawn_handles = []
        self.attr_vars = {}
        self.attr_entries = {}
        self.attr_cur = {}
        self.item_current = []

        root.title("影之刃零修改器")
        root.geometry("1240x820")
        root.minsize(1040, 680)
        root.configure(bg=BG)

        self._setup_style()
        self._make_vars()
        self._build_layout()
        self._build_pages()
        self.root.after(2500, self._deferred_startup_backup)
        self.show_page("attr")
        self.write_config()
        self.root.after(3000, self._auto_probe)
        self.refresh()
        self.parry_poll()
        self.hotkey_poll()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- 变量 ----------
    def _make_vars(self):
        self.attr_vars = {}
        self.attr_entries = {}
        self.attr_cur = {}
        for key, _label, _hasmax in ATTRS + EXTRA_ATTRS:
            self.attr_vars[key] = tk.BooleanVar(value=False)
            self.attr_cur[key] = tk.StringVar(value="当前 --")
        # 精纯杀气不单独占属性页一行，用隐藏 Entry 固定 -1（锁满）
        hidden = tk.Entry(self.root)
        hidden.insert(0, "-1")
        self.attr_entries["spirit"] = hidden

        self.var_med = tk.BooleanVar(value=False)
        self.var_fly = tk.BooleanVar(value=False)
        self.var_parry = tk.BooleanVar(value=False)
        self.var_deflect = tk.BooleanVar(value=True)
        self.var_dodge = tk.BooleanVar(value=True)
        self.var_autopickup = tk.BooleanVar(value=False)
        self.var_autoqte = tk.BooleanVar(value=False)
        self.var_autoexec = tk.BooleanVar(value=False)
        self.var_autocombo = tk.BooleanVar(value=False)
        self.fov_override_active = False
        self.fov_target = None
        self.autopickup_active = False
        self.autoqte_active = False

        self.money_var = tk.StringVar(value="--")
        self.status_var = tk.StringVar(value="未连接游戏")
        self.version_warn = tk.StringVar(value="")
        self.parry_stat_var = tk.StringVar(value="格挡 0 / 闪避 0 / 受击 0")
        self.item_count_var = tk.StringVar(value="0 项")
        self.item_detail_var = tk.StringVar(value="未选择物品")
        self.item_amount_var = tk.StringVar(value="")
        self.item_filter_var = tk.StringVar(value="全部")
        self.item_search_var = tk.StringVar(value="")
        self.probe_keyword_var = tk.StringVar(value="")
        self.probe_title_var = tk.StringVar(value="探测 / 高级")
        self.teleport_info_var = tk.StringVar(value="尚未扫描场景对象")
        self.actor_search_var = tk.StringVar(value="")
        self.runtime_label_var = tk.StringVar(value="运行目录：" + self.runtime)
        self.pos_x = tk.StringVar(value="")
        self.pos_y = tk.StringVar(value="")
        self.pos_z = tk.StringVar(value="")
        self.ach_search_var = tk.StringVar(value="")
        self.ach_count_var = tk.StringVar(value="")
        self.ach_detail_var = tk.StringVar(value="")
        self.quest_count_var = tk.StringVar(value="")
        self.quest_detail_var = tk.StringVar(value="")
        self.outfit_count_var = tk.StringVar(value="")
        self.cheat_status_var = tk.StringVar(value="")
        self.summon_filter_var = tk.StringVar(value="全部")
        self.summon_search_var = tk.StringVar(value="")
        self.summon_count_var = tk.StringVar(value="")
        self.spawn_status_var = tk.StringVar(value="")

        self.item_search_var.trace_add("write", lambda *a: self.refresh_item_list())
        self.item_filter_var.trace_add("write", lambda *a: self.refresh_item_list())
        self.actor_search_var.trace_add("write", lambda *a: self.refresh_actor_list())
        self.ach_search_var.trace_add("write", lambda *a: self.refresh_achievement_list())
        self.summon_search_var.trace_add("write", lambda *a: self.refresh_summon_list())
        self.summon_filter_var.trace_add("write", lambda *a: self.refresh_summon_list())

        self.entries = {}

    def _make_entry(self, parent, name, default):
        ent = tk.Entry(parent, width=12, justify="right", relief="solid", bd=1)
        ent.insert(0, default)
        ent.bind("<Return>", lambda e: self.write_config())
        ent.bind("<FocusOut>", lambda e: self.write_config())
        self.entries[name] = ent
        return ent

    # ---------- 布局 ----------
    def _setup_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                        arrowcolor=ACCENT, padding=4)
        style.map("TCombobox", fieldbackground=[("readonly", CARD), ("disabled", BG)],
                  foreground=[("readonly", TEXT), ("disabled", MUTED)],
                  selectbackground=[("readonly", CARD)], selectforeground=[("readonly", TEXT)])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background="#e7eefb", foreground=MUTED,
                        padding=(14, 7), borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", CARD)],
                  foreground=[("selected", ACCENT)])
        style.configure("Vertical.TScrollbar", background="#dbe5f4", troughcolor=BG,
                        bordercolor=BG, arrowcolor=MUTED, darkcolor="#dbe5f4", lightcolor="#dbe5f4")

    def _build_layout(self):
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=0)
        self.root.grid_columnconfigure(1, weight=1)
        self._build_sidebar()
        main = tk.Frame(self.root, bg=BG)
        main.grid(row=0, column=1, sticky="nsew")
        header = tk.Frame(main, bg=BG, height=64)
        header.pack(fill="x")
        header.pack_propagate(False)
        self.page_title = tk.Label(header, text="", bg=BG, fg=TEXT, font=(FONT, 16, "bold"))
        self.page_title.pack(side="left", padx=20)
        tk.Label(header, text="版本 2.4", bg="#e8f1ff", fg=ACCENT,
                 font=(FONT, 9, "bold"), padx=10, pady=3).pack(side="right", padx=20)
        self.update_btn = tk.Button(header, text="检测更新", command=self.check_update,
                                    bg="#e8f1ff", fg=ACCENT, activebackground="#dbe9ff",
                                    activeforeground=ACCENT, relief="flat", bd=0,
                                    font=(FONT, 9, "bold"), padx=10, pady=3, cursor="hand2")
        self.update_btn.pack(side="right", padx=(0, 8))
        tk.Label(header, textvariable=self.version_warn, bg=BG, fg="#c0392b",
                 font=(FONT, 9)).pack(side="right", padx=4)
        self.content = tk.Frame(main, bg=BG)
        self.content.pack(fill="both", expand=True)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        status = tk.Frame(self.root, bg=SIDEBAR, height=30,
                          highlightbackground=BORDER, highlightthickness=1)
        status.grid(row=1, column=0, columnspan=2, sticky="ew")
        status.pack_propagate(False)
        tk.Label(status, textvariable=self.status_var, bg=SIDEBAR, fg=MUTED,
                 font=(FONT, 9)).pack(side="left", padx=16)
        tk.Label(status, text="作者：信仰小猪 · 未经许可禁止私自售卖", bg=SIDEBAR,
                 fg="#b33a2b", font=(FONT, 8)).pack(side="right", padx=16)

    def _build_sidebar(self):
        side = tk.Frame(self.root, bg=SIDEBAR, highlightbackground=BORDER, highlightthickness=1)
        side.grid(row=0, column=0, sticky="ns")
        canvas = tk.Canvas(side, width=198, bg=SIDEBAR, highlightthickness=0, bd=0)
        scroll = ttk.Scrollbar(side, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="y")
        scroll.pack(side="right", fill="y")
        inner = tk.Frame(canvas, bg=SIDEBAR)
        canvas.create_window((0, 0), window=inner, anchor="nw", width=198)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        def on_wheel(event):
            canvas.yview_scroll(int(-event.delta / 120), "units")
        canvas.bind("<MouseWheel>", on_wheel)
        inner.bind("<MouseWheel>", on_wheel)

        brand = tk.Frame(inner, bg=SIDEBAR)
        brand.pack(fill="x", padx=10, pady=(12, 6))
        try:
            image = tk.PhotoImage(file=os.path.join(BUNDLE_DIR, "assets", "app.png")).subsample(4)
            self._brand_image = image
            tk.Label(brand, image=image, bg=SIDEBAR).pack(side="left")
        except Exception:
            self._brand_image = None
        brand_text = tk.Frame(brand, bg=SIDEBAR)
        brand_text.pack(side="left", padx=10)
        tk.Label(brand_text, text="影之刃零", bg=SIDEBAR, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w")
        tk.Label(brand_text, text="修改器 · 版本 2.4", bg=SIDEBAR, fg=ACCENT, font=(FONT, 8)).pack(anchor="w", pady=(2, 0))
        tk.Label(brand_text, text="作者：信仰小猪", bg=SIDEBAR, fg="#b33a2b", font=(FONT, 8)).pack(anchor="w", pady=(2, 0))
        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x", padx=12, pady=(4, 2))

        for item in NAV_ITEMS:
            if item[0] == "section":
                tk.Label(inner, text=item[1], bg=SIDEBAR, fg=MUTED, font=(FONT, 8),
                         anchor="w").pack(fill="x", padx=14, pady=(10, 3))
                continue
            _, label, page, kwargs = item
            glyph = NAV_ICONS.get(label, "•")
            btn = tk.Button(inner, text="%s   %s" % (glyph, label), anchor="w", relief="flat", bd=0,
                            bg=SIDEBAR, fg=TEXT, activebackground="#e8f1ff", activeforeground=ACCENT,
                            font=(FONT, 10), padx=10, pady=6, cursor="hand2", highlightthickness=0,
                            command=lambda p=page, k=kwargs: self.show_page(p, **k))
            btn.pack(fill="x", padx=8, pady=1)
            btn.bind("<MouseWheel>", on_wheel)
            self._nav_buttons = getattr(self, "_nav_buttons", {})
            self._nav_buttons[(page, tuple(sorted(kwargs.items())))] = btn
        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(inner, text="影之刃零修改器", bg=SIDEBAR, fg=MUTED, font=(FONT, 8)).pack(anchor="w", padx=14, pady=(0, 10))

    def _set_active_nav(self, key):
        for k, btn in getattr(self, "_nav_buttons", {}).items():
            if k == key:
                btn.config(bg="#e8f1ff", fg=ACCENT, font=(FONT, 10, "bold"))
            else:
                btn.config(bg=SIDEBAR, fg=TEXT, font=(FONT, 10))

    def show_page(self, name, **kwargs):
        page = self._ensure_page(name)
        if page is None:
            return
        for p in self.pages.values():
            p.grid_remove()
        page.grid(row=0, column=0, sticky="nsew", padx=20, pady=(2, 14))
        self.current_page = name
        self._set_active_nav((name, tuple(sorted(kwargs.items()))))
        titles = {
            "attr": "角色属性", "money": "金币资源", "item": "物品", "common": "常用",
            "teleport": "世界传送", "probe": "探测 / 高级", "settings": "设置",
            "achievements": "成就管理", "quests": "任务管理", "cheats": "装备强化 / 一键功能",
            "appearance": "外观解锁", "summon": "生物召唤",
            "weapons": "装备强化", "esp": "透视叠加层", "character": "角色信息",
            "skills": "技能 / 能力",
            "catalog": "物品图鉴",
            "buff": "状态管理",
            "saves": "存档备份",
        }
        if name == "item":
            self.item_filter_var.set(kwargs.get("filter", "全部"))
            self.page_title.config(text="物品 / " + self.item_filter_var.get())
            self._request_inventory()
            self.load_inventory(force=True)
            self.refresh_item_list()
        elif name == "probe":
            kw = kwargs.get("keyword", "")
            self.current_probe_keyword = kw
            self._apply_probe_keyword(kw)
            self.page_title.config(text="探测 / 高级")
        elif name == "achievements":
            self.page_title.config(text=titles[name])
            self.ach_refresh()
        elif name == "quests":
            self.page_title.config(text=titles[name])
            self.quest_refresh()
        elif name == "appearance":
            self.page_title.config(text=titles[name])
            self.outfit_refresh()
        elif name == "weapons":
            self.page_title.config(text=titles[name])
            self.weapons_refresh()
        elif name == "summon":
            is_boss = bool(kwargs.get("boss"))
            self.summon_filter_var.set("首领" if is_boss else "全部")
            self.page_title.config(text="首领挑战" if is_boss else "生物召唤")
            self.refresh_summon_list()
        elif name == "character":
            self.page_title.config(text=titles[name])
            self.character_refresh()
        elif name == "skills":
            flt = kwargs.get("filter") or "全部"
            self.skills_filter_var.set(flt)
            self.page_title.config(text=titles[name] + (" / 记忆之花" if flt == "记忆之花" else ""))
            self.skills_refresh()
        elif name == "catalog":
            self.page_title.config(text=titles[name])
            self.catalog_reload()
        elif name == "buff":
            self.page_title.config(text=titles[name])
            self.buff_reload()
        elif name == "saves":
            self.page_title.config(text=titles[name])
            self.saves_reload()
        elif name == "teleport":
            self.page_title.config(text=titles[name])
            self.load_actors(force=True)
            if not ((self.actors or {}).get("actors")):
                self._scan_actors()
        else:
            self.page_title.config(text=titles.get(name, ""))

    # ---------- 页面 ----------
    def check_update(self):
        if getattr(self, "_update_checking", False):
            return
        self._update_checking = True
        try:
            self.update_btn.config(state="disabled", text="检测中...")
        except Exception:
            pass
        threading.Thread(target=self._check_update_thread, daemon=True).start()

    def _check_update_thread(self):
        import urllib.request
        latest = ""
        error = ""
        try:
            cache_bust = int(time.time() * 1000)
            req = urllib.request.Request(
                "https://api.github.com/repos/guchenaaa/pbz-trainer/commits/main?t=%d" % cache_bust,
                headers={"User-Agent": "PBZTrainer-UpdateCheck", "Accept": "application/vnd.github+json",
                         "Cache-Control": "no-cache", "Pragma": "no-cache"},
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.loads(r.read().decode("utf-8"))
                latest = str(data.get("sha") or "")
        except Exception as e:
            error = str(e)
        local = ""
        try:
            with open(os.path.join(APP_DIR, "build_info.json"), encoding="utf-8-sig") as f:
                local = str(json.load(f).get("commit") or "")
        except Exception:
            pass
        self._update_result = (latest, error, local)

    def _poll_update_result(self):
        result = getattr(self, "_update_result", None)
        if result is not None:
            self._update_result = None
            self._check_update_done(*result)

    def _check_update_done(self, latest, error, local):
        self._update_checking = False
        try:
            self.update_btn.config(state="normal", text="检测更新")
        except Exception:
            pass
        if error or not latest:
            messagebox.showwarning("检测更新", "检测失败：无法连接 GitHub 或接口异常。\n" + (error or "未获取到版本信息")[:200])
            return
        current = str(local or "").strip().lower()
        latest_s = str(latest).strip().lower()
        same = bool(current) and current != "unknown" and (
            latest_s == current or latest_s.startswith(current) or current.startswith(latest_s))
        short = lambda x: x[:10] if x else "未知"
        if same:
            messagebox.showinfo("检测更新", "当前已是最新版本。\n当前提交：%s\n最新提交：%s" % (short(current), short(latest_s)))
            return
        if not current or current == "unknown":
            messagebox.showinfo("检测更新", "未找到当前版本的构建信息。\n最新提交：%s\n下载页面：https://github.com/guchenaaa/pbz-trainer/releases/tag/latest" % short(latest_s))
            return
        if messagebox.askyesno("发现更新", "发现新版本！\n当前提交：%s\n最新提交：%s\n\n是否打开下载页面？" % (short(current), short(latest_s))):
            try:
                import webbrowser
                webbrowser.open("https://github.com/guchenaaa/pbz-trainer/releases/tag/latest")
            except Exception:
                pass

    def _deferred_startup_backup(self):
        try:
            self._ensure_page("saves")
            self._saves_auto_startup()
        except Exception:
            pass

    def _ensure_page(self, name):
        page = self.pages.get(name)
        if page is not None:
            return page
        builder = getattr(self, "_page_builders", {}).get(name)
        if builder is None:
            return None
        page = builder()
        self.pages[name] = page
        return page

    def _build_pages(self):
        self.pages = {}
        self._page_builders = {
            "attr": self._page_attr,
            "money": self._page_money,
            "item": self._page_item,
            "common": self._page_common,
            "teleport": self._page_teleport,
            "probe": self._page_probe,
            "settings": self._page_settings,
            "achievements": self._page_achievements,
            "quests": self._page_quests,
            "cheats": self._page_cheats,
            "appearance": self._page_appearance,
            "summon": self._page_summon,
            "weapons": self._page_weapons,
            "esp": self._page_esp,
            "character": self._page_character,
            "skills": self._page_skills,
            "catalog": self._page_catalog,
            "buff": self._page_buff,
            "saves": self._page_saves,
        }
        self._ensure_page("attr")

    def _page_attr(self):
        f = tk.Frame(self.content, bg=BG)
        tk.Label(f, text="进档后读取并锁定；离开本页继续生效，切换角色后需重新锁定。", bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(0, 6))
        grid = tk.Frame(f, bg=BG)
        grid.pack(fill="both", expand=True)
        for i, (key, label, hasmax) in enumerate(ATTRS):
            r, c = divmod(i, 3)
            grid.grid_columnconfigure(c, weight=1)
            card = tk.Frame(grid, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
            card.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
            tk.Label(card, text=label, bg=CARD, fg=MUTED, font=(FONT, 9)).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 2))
            ent = tk.Entry(card, width=14, justify="right", font=(FONT, 11), relief="solid", bd=1)
            ent.insert(0, "-1" if hasmax else "")
            ent.grid(row=1, column=0, padx=10, pady=4, sticky="we")
            chk = tk.Checkbutton(card, text="锁定", variable=self.attr_vars[key], command=self.write_config,
                                 bg=CARD, activebackground=CARD, fg=TEXT, font=(FONT, 9))
            chk.grid(row=1, column=1, padx=(2, 10), sticky="e")
            tk.Label(card, textvariable=self.attr_cur[key], bg=CARD, fg=MUTED, font=(FONT, 8)).grid(
                row=2, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 8))
            ent.bind("<Return>", lambda e: self.write_config())
            ent.bind("<FocusOut>", lambda e: self.write_config())
            self.attr_entries[key] = ent
            card.bind("<MouseWheel>", lambda e: None)
        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="全部解锁", command=self._unlock_all_attrs, bg="#f0f3f8", fg=TEXT, relief="flat", padx=12, pady=4).pack(side="left")
        tk.Label(bar, text="填 -1 = 锁到上限（仅对有上限的属性生效）；其他数字 = 固定到该值。", bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=10)
        return f

    def _unlock_all_attrs(self):
        for var in self.attr_vars.values():
            var.set(False)
        self.write_config()

    def _page_money(self):
        f = tk.Frame(self.content, bg=BG)
        card = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", padx=6, pady=6)
        tk.Label(card, text="意识尘埃（金币）", bg=CARD, fg=MUTED, font=(FONT, 10)).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        tk.Label(card, textvariable=self.money_var, bg=CARD, fg=ACCENT, font=(FONT, 22, "bold")).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 8))
        row = tk.Frame(card, bg=CARD)
        row.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 12))
        tk.Label(row, text="目标/增量", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(side="left")
        self.e_money = self._make_entry(row, "money", "10000")
        self.e_money.pack(side="left", padx=6)
        tk.Button(row, text="设为", command=lambda: self._money_op("set"), bg=ACCENT, fg="white", relief="flat", padx=12, pady=3).pack(side="left", padx=3)
        tk.Button(row, text="增加", command=lambda: self._money_op("add"), bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=3).pack(side="left", padx=3)
        tk.Button(row, text="减少", command=lambda: self._money_op("sub"), bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=3).pack(side="left", padx=3)
        return f

    def _money_op(self, mode):
        cur = self.telemetry.get("money")
        cur = cur if isinstance(cur, (int, float)) else 0
        try:
            val = int(float(self.entries["money"].get()))
        except (ValueError, tk.TclError):
            val = 0
        if mode == "set":
            target = val
        elif mode == "add":
            target = cur + val
        else:
            target = cur - val
        target = max(0, min(99999999, target))
        self.queue_item("money", target=target)

    def _page_item(self):
        self.item_add_status_var = tk.StringVar(value="")
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left")
        tk.Entry(top, textvariable=self.item_search_var, width=28, relief="solid", bd=1).pack(side="left", padx=6)
        tk.Label(top, text="分类", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(10, 0))
        ttk.Combobox(top, textvariable=self.item_filter_var, width=10, state="readonly",
                     values=["全部", "材料", "武器", "防具", "药品", "记忆之花"]).pack(side="left", padx=6)
        tk.Label(top, textvariable=self.item_count_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=8)
        tk.Button(top, text="刷新", command=self._request_inventory, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="全部物品补满", command=self._fill_all_items, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="全部材料补满", command=self._fill_materials, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)

        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none", relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        lb.bind("<<ListboxSelect>>", self._item_selected)
        self.item_listbox = lb

        right = tk.Frame(body, bg=CARD, width=300, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="物品详情", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.item_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9), wraplength=270, justify="left").pack(anchor="w", padx=12)
        tk.Label(right, text="数量", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(anchor="w", padx=12, pady=(14, 2))
        tk.Entry(right, textvariable=self.item_amount_var, width=14, justify="right", relief="solid", bd=1).pack(anchor="w", padx=12)
        btns = tk.Frame(right, bg=CARD)
        btns.pack(anchor="w", padx=12, pady=10)
        tk.Button(btns, text="设为", command=lambda: self._item_op("set"), bg=ACCENT, fg="white", relief="flat", padx=14, pady=4).pack(side="left")
        tk.Button(btns, text="增加", command=lambda: self._item_op("add"), bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=4).pack(side="left", padx=6)
        tk.Button(btns, text="移除", command=lambda: self._item_op("sub"), bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=4).pack(side="left")
        tk.Label(right, text="按 编号 添加未拥有物品", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(anchor="w", padx=12, pady=(6, 2))
        self.item_add_id_var = tk.StringVar(value="")
        self.item_add_num_var = tk.StringVar(value="1")
        addrow = tk.Frame(right, bg=CARD)
        addrow.pack(anchor="w", padx=12)
        tk.Entry(addrow, textvariable=self.item_add_id_var, width=16, relief="solid", bd=1).pack(side="left")
        tk.Entry(addrow, textvariable=self.item_add_num_var, width=6, justify="right", relief="solid", bd=1).pack(side="left", padx=(4, 4))
        tk.Button(addrow, text="添加", command=self._add_item_by_id, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="left")
        tk.Label(right, text="说明：已拥有物品使用游戏自身的加、减接口；按编号添加未拥有物品使用游戏物品校验与背包添加接口。", bg=CARD, fg=MUTED,
                 font=(FONT, 8), wraplength=270, justify="left").pack(anchor="w", padx=12, pady=(6, 0))
        tk.Label(right, textvariable=self.item_add_status_var, bg=CARD, fg=ACCENT,
                 font=(FONT, 8), wraplength=270, justify="left").pack(anchor="w", padx=12, pady=(4, 0))
        return f

    def _page_common(self):
        f = tk.Frame(self.content, bg=BG)
        nb = ttk.Notebook(f)
        nb.pack(fill="both", expand=True)
        self.common_nb = nb

        def tab(name):
            fr = tk.Frame(nb, bg=CARD)
            nb.add(fr, text=name)
            return fr

        # 战斗
        t = tab("战斗")
        tk.Label(t, text="自动弹反 / 闪避", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 6))
        tk.Checkbutton(t, text="开启自动弹反 / 闪避", variable=self.var_parry, command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=1, column=0, sticky="w", padx=16, pady=4)
        tk.Checkbutton(t, text="允许弹反（鼠标右键）", variable=self.var_deflect, command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=2, column=0, sticky="w", padx=16, pady=4)
        tk.Checkbutton(t, text="允许闪避（左 Shift 键）", variable=self.var_dodge, command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=2, column=1, sticky="w", padx=16, pady=4)
        tk.Label(t, text="提前量（毫秒）", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=3, column=0, sticky="w", padx=16, pady=6)
        self.e_lead = self._make_entry(t, "lead", "120")
        self.e_lead.grid(row=3, column=1, sticky="w", padx=16)
        tk.Label(t, textvariable=self.parry_stat_var, bg=CARD, fg=MUTED, font=(FONT, 9)).grid(row=4, column=0, columnspan=3, sticky="w", padx=16, pady=6)
        tk.Label(t, text="游戏慢动作会自动校正；只在游戏位于前台时按键。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=5, column=0, columnspan=3, sticky="w", padx=16)
        tk.Label(t, text="攻击倍率", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=6, column=0, sticky="w", padx=16, pady=(20, 4))
        self.e_damage = self._make_entry(t, "damage", "1.0")
        self.e_damage.grid(row=6, column=1, sticky="w", padx=16)
        tk.Label(t, text="受到伤害倍率", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=7, column=0, sticky="w", padx=16, pady=4)
        self.e_taken = self._make_entry(t, "taken", "1.0")
        self.e_taken.grid(row=7, column=1, sticky="w", padx=16)
        self.autoqte_status_var = tk.StringVar(value="自动快速反应：未启用")
        tk.Checkbutton(t, text="自动完成快速反应（实验功能）", variable=self.var_autoqte, command=self._toggle_autoqte, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=8, column=0, columnspan=3, sticky="w", padx=16, pady=(10, 2))
        tk.Label(t, textvariable=self.autoqte_status_var, bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=9, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 8))
        tk.Checkbutton(t, text="自动处决（战斗中自动按 E 键，实验功能）", variable=self.var_autoexec, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=10, column=0, columnspan=3, sticky="w", padx=16, pady=(4, 2))
        tk.Label(t, text="仅在战斗状态或首领激活、且游戏位于前台时按 E 键；不是直接调用处决函数。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=11, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 8))
        tk.Checkbutton(t, text="自动连招（战斗中连按轻击 / 鼠标左键，试验）", variable=self.var_autocombo, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=12, column=0, columnspan=3, sticky="w", padx=16, pady=(4, 2))
        tk.Label(t, text="默认键位：轻击=鼠标左键；只在战斗中且游戏位于前台时连按（约每 250 毫秒一次）。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=13, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 8))
        self.battle_auto_status_var = tk.StringVar(value="战斗自动：未启用")
        tk.Label(t, textvariable=self.battle_auto_status_var, bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=14, column=0, columnspan=3, sticky="w", padx=16, pady=(2, 4))
        tk.Button(t, text="检查当前快速反应对象", command=self._diag_autoqte, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10, pady=3).grid(row=15, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 8))

        # 物品
        t2 = tab("物品")
        tk.Checkbutton(t2, text="药瓶不消耗（持续补满药品）", variable=self.var_med, command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 8))
        tk.Checkbutton(t2, text="锁血 / 无限杀气 / 无限暗源 / 无限精纯杀气（角色属性页与热键 F1-F4）", bg=CARD, fg=MUTED, state="disabled").grid(row=1, column=0, columnspan=3, sticky="w", padx=16, pady=2)
        tk.Label(t2, text="增加药品额外使用次数", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=2, column=0, sticky="w", padx=16, pady=6)
        self.e_med_extra = self._make_entry(t2, "medExtra", "10")
        self.e_med_extra.grid(row=2, column=1, sticky="w", padx=16)
        tk.Button(t2, text="执行", command=self._add_medicine_extra, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=2, column=2, sticky="w", padx=6)
        tk.Label(t2, text="目标物品数量（材料补满用）", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=3, column=0, sticky="w", padx=16, pady=6)
        self.e_fill = self._make_entry(t2, "fill", "999999")
        self.e_fill.grid(row=3, column=1, sticky="w", padx=16)
        tk.Button(t2, text="补充全部材料", command=self._fill_materials, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=3, column=2, sticky="w", padx=6)
        tk.Label(t2, text="物品数量编辑在左侧“道具/武器/防具/记忆之花”页进行。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=4, column=0, columnspan=3, sticky="w", padx=16, pady=8)
        self.autopickup_status_var = tk.StringVar(value="自动拾取：未启用")
        tk.Checkbutton(t2, text="自动拾取掉落物（实验功能：设置掉落物的自动拾取标记）", variable=self.var_autopickup, command=self._toggle_autopickup, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=5, column=0, columnspan=3, sticky="w", padx=16, pady=(8, 2))
        tk.Label(t2, textvariable=self.autopickup_status_var, bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=6, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 8))
        tk.Button(t2, text="检查当前掉落物", command=self._diag_autopickup, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10, pady=3).grid(row=7, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 8))

        # 技能
        t3 = tab("技能")
        tk.Checkbutton(t3, text="无限暗源", variable=self.attr_vars["dark"], command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))
        tk.Checkbutton(t3, text="无限精纯杀气", variable=self.attr_vars["spirit"], command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=0, column=1, sticky="w", padx=16, pady=(14, 4))
        tk.Checkbutton(t3, text="无限杀气", variable=self.attr_vars["shachi"], command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=1, column=0, sticky="w", padx=16, pady=4)
        tk.Checkbutton(t3, text="锁血", variable=self.attr_vars["hp"], command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=1, column=1, sticky="w", padx=16, pady=4)
        tk.Label(t3, text="对应属性页输入框的值：-1 = 锁到上限，其他 = 固定值。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=2, column=0, columnspan=2, sticky="w", padx=16, pady=8)

        # 移动
        t4 = tab("移动")
        tk.Checkbutton(t4, text="开启飞行 / 穿墙（关闭角色碰撞）", variable=self.var_fly, command=self.write_config, bg=CARD, activebackground=CARD, font=(FONT, 10)).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 6))
        tk.Label(t4, text="移动速度倍率", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=1, column=0, sticky="w", padx=16, pady=6)
        self.e_move = self._make_entry(t4, "moveSpeed", "1.0")
        self.e_move.grid(row=1, column=1, sticky="w", padx=16)
        tk.Button(t4, text="保存当前位置", command=self._save_current_pos, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=2, column=0, sticky="w", padx=16, pady=10)
        tk.Button(t4, text="传送至保存位置", command=self._teleport_saved_pos, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=2, column=1, sticky="w", padx=16, pady=10)
        tk.Button(t4, text="撤销上次传送", command=self._undo_teleport, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=2, column=2, sticky="w", padx=16, pady=10)

        # 显示
        t5 = tab("显示")
        self.fov_status_var = tk.StringVar(value="未启用视野覆盖")
        tk.Label(t5, text="游戏速度倍率", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 6))
        self.e_speed = self._make_entry(t5, "gameSpeed", "1.0")
        self.e_speed.grid(row=0, column=1, sticky="w", padx=16)
        tk.Label(t5, text="游戏自身慢动作结束后会自动补回该倍率。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=1, column=0, columnspan=2, sticky="w", padx=16, pady=8)
        tk.Label(t5, text="视野范围（30-130，持续覆盖）", bg=CARD, fg=TEXT, font=(FONT, 9)).grid(row=2, column=0, sticky="w", padx=16, pady=(12, 4))
        self.e_fov = self._make_entry(t5, "fov", "75")
        self.e_fov.grid(row=2, column=1, sticky="w", padx=16)
        tk.Button(t5, text="应用视野", command=self._apply_fov, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=2, column=2, sticky="w", padx=6)
        tk.Button(t5, text="停止覆盖", command=self._stop_fov, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).grid(row=3, column=0, sticky="w", padx=16, pady=(6, 0))
        tk.Label(t5, textvariable=self.fov_status_var, bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=3, column=1, columnspan=2, sticky="w", padx=16, pady=(6, 0))
        tk.Label(t5, text="视野覆盖需要持续写入相机；关闭或管理器停止后约 8 秒自动恢复游戏动态视野。", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(row=4, column=0, columnspan=3, sticky="w", padx=16, pady=8)
        return f

    def _page_teleport(self):
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Button(top, text="扫描场景对象", command=self._scan_actors, bg=ACCENT, fg="white", relief="flat", padx=12, pady=4).pack(side="left")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(12, 4))
        tk.Entry(top, textvariable=self.actor_search_var, width=26, relief="solid", bd=1).pack(side="left")
        tk.Label(top, textvariable=self.teleport_info_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=10)

        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, bg=CARD, fg=TEXT, font=(FONT, 9), activestyle="none", relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        self.actor_listbox = lb

        right = tk.Frame(body, bg=CARD, width=300, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="传送", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Button(right, text="传送到选中对象", command=self._teleport_actor, bg=ACCENT, fg="white", relief="flat", padx=10, pady=4).pack(anchor="w", padx=12, pady=4)
        tk.Label(right, text="直接输入坐标（横 / 纵 / 高）", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(anchor="w", padx=12, pady=(12, 2))
        row = tk.Frame(right, bg=CARD)
        row.pack(anchor="w", padx=12)
        for var in (self.pos_x, self.pos_y, self.pos_z):
            ent = tk.Entry(row, textvariable=var, width=8, relief="solid", bd=1)
            ent.pack(side="left", padx=2)
        tk.Button(right, text="传送到坐标", command=self._teleport_coords, bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=3).pack(anchor="w", padx=12, pady=6)

        tk.Label(right, text="保存的位置", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(anchor="w", padx=12, pady=(10, 2))
        self.pos_rows = {}
        for i in range(1, 4):
            r = tk.Frame(right, bg=CARD)
            r.pack(fill="x", padx=12, pady=2)
            lbl = tk.StringVar(value="(空)")
            self.pos_rows[str(i)] = lbl
            tk.Label(r, text="%d." % i, bg=CARD, fg=MUTED, font=(FONT, 8)).pack(side="left")
            tk.Label(r, textvariable=lbl, bg=CARD, fg=TEXT, font=(FONT, 8), width=18, anchor="w").pack(side="left")
            tk.Button(r, text="存", command=lambda s=str(i): self._save_slot(s), relief="flat", bg="#f0f3f8", font=(FONT, 8)).pack(side="left")
            tk.Button(r, text="传", command=lambda s=str(i): self._teleport_slot(s), relief="flat", bg="#f0f3f8", font=(FONT, 8)).pack(side="left", padx=2)
        return f

    def _page_probe(self):
        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, textvariable=self.probe_title_var, bg=BG, fg=TEXT, font=(FONT, 11, "bold")).pack(side="left")
        tk.Label(top, text="关键词", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(14, 4))
        tk.Entry(top, textvariable=self.probe_keyword_var, width=28, relief="solid", bd=1).pack(side="left")
        tk.Button(top, text="筛选结果", command=self._refresh_probe_text, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="left", padx=6)
        tk.Button(top, text="扫描游戏对象", command=self._scan_discover, bg=ACCENT, fg="white", relief="flat", padx=10).pack(side="right")
        tk.Label(f, text="成就 / 任务 / 状态效果 / 外观 / 切换角色 / 召唤 / 首领挑战 / 透视需要在游戏内先完成对象扫描；"
                        "扫描完成后可在此按关键词查看，用于继续接入这些模块。", bg=BG, fg=MUTED, font=(FONT, 9),
                 wraplength=900, justify="left").pack(anchor="w", pady=(4, 4))
        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x")
        tk.Button(bar, text="打开发现数据", command=lambda: self._open_runtime_file("discover.txt"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=8).pack(side="left")
        tk.Button(bar, text="打开属性数据", command=lambda: self._open_runtime_file("attrs.txt"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=8).pack(side="left", padx=6)
        tk.Button(bar, text="打开角色数据", command=lambda: self._open_runtime_file("actors.json"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=8).pack(side="left")
        tk.Button(bar, text="打开模组日志", command=self._open_ue4ss_log,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=8).pack(side="left", padx=6)

        box = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        box.pack(fill="both", expand=True, pady=6)
        self.probe_text = tk.Text(box, bg=CARD, fg=TEXT, font=("Consolas", 9), relief="flat", wrap="none")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.probe_text.yview)
        self.probe_text.config(yscrollcommand=sb.set)
        self.probe_text.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        self.probe_text.insert("end", "尚未扫描。点击右上角“扫描游戏对象”。\n")
        self.probe_text.config(state="disabled")
        return f

    def _page_settings(self):
        f = tk.Frame(self.content, bg=BG)
        card = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", padx=6, pady=6)
        tk.Label(card, textvariable=self.runtime_label_var, bg=CARD, fg=TEXT, font=(FONT, 9), wraplength=800,
                 justify="left").pack(anchor="w", padx=14, pady=(12, 6))
        tk.Button(card, text="更换游戏模组运行目录", command=self.change_runtime, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10, pady=3).pack(anchor="w", padx=14, pady=(0, 10))
        tk.Button(card, text="全部恢复（关闭所有修改并还原倍率）", command=self.reset_all, bg="#fbe9e7", fg="#b33a2b",
                  relief="flat", padx=10, pady=3).pack(anchor="w", padx=14, pady=(0, 12))
        tk.Label(f, text="热键：Ctrl+F1 锁血 / Ctrl+F2 无限杀气 / Ctrl+F3 无限暗源 / Ctrl+F4 无限精纯杀气 / Ctrl+F5 自动弹反\n"
                         "退出管理器时会自动关闭所有修改。", bg=BG, fg=MUTED, font=(FONT, 9), justify="left").pack(anchor="w", padx=12, pady=8)
        return f

    # ---------- 页面数据 ----------
    def _new_item(self, delta, current):
        try:
            val = int(float(self.item_amount_var.get()))
        except (ValueError, tk.TclError):
            val = 0
        target = current + delta if current is not None else val
        return max(0, min(999999, target))

    def _selected_item(self):
        sel = self.item_listbox.curselection()
        if not sel:
            return None
        idx = sel[0]
        if 0 <= idx < len(self.item_current):
            return self.item_current[idx]
        return None

    def _item_selected(self, _event=None):
        it = self._selected_item()
        if not it:
            return
        self.item_detail_var.set('名称：%s\n当前数量：%s\n类型：%s / %s / 材料类型 %s' % (
            self._item_display_name(it), fmt_num(it.get("amount")),
            fmt_num(it.get("type")), fmt_num(it.get("detail")), fmt_num(it.get("material"))))
        self.item_amount_var.set(fmt_num(it.get("amount", 0)))

    def _item_op(self, mode):
        it = self._selected_item()
        if not it:
            messagebox.showinfo("提示", "先选择一个物品")
            return
        cur = it.get("amount")
        try:
            cur = int(float(cur))
        except (TypeError, ValueError):
            cur = 0
        try:
            val = int(float(self.item_amount_var.get()))
        except (ValueError, tk.TclError):
            val = cur
        if mode == "set":
            target = val
        elif mode == "add":
            target = cur + val
        else:
            target = cur - val
        target = max(0, min(999999, target))
        self.queue_item("item", id=it.get("id"), target=target)

    def _item_display_name(self, it):
        if not hasattr(self, "_inv_iid_names"):
            names = {}
            try:
                with open(os.path.join(self.data_dir, "inventory_zh.json"), encoding="utf-8") as f:
                    for row in json.load(f):
                        iid = row.get("iid")
                        key = row.get("key")
                        if iid and iid != "None" and key:
                            names[str(iid)] = str(key)
            except (OSError, ValueError, TypeError):
                pass
            self._inv_iid_names = names
        raw = it.get("name")
        iid = it.get("id")
        for key in (raw, iid):
            if isinstance(key, str) and key:
                zh = self.loc.get(key)
                if zh:
                    return zh
        if isinstance(iid, str) and iid in self._inv_iid_names:
            return self._inv_iid_names[iid]
        if isinstance(raw, str) and raw in self._inv_iid_names:
            return self._inv_iid_names[raw]
        if isinstance(raw, str) and raw and re.search(r"[\u4e00-\u9fff]", raw):
            return raw
        for key in (iid, raw):
            if isinstance(key, str) and key:
                zh = self._catalog_name_by_key(key)
                if zh:
                    return zh
        return "未命名物品"

    def _catalog_name_by_key(self, key):
        if not hasattr(self, "_catalog_name_cache"):
            names = {}
            try:
                rows = self._load_catalog()
                for rec in rows:
                    name = str(rec.get("name") or "")
                    if not name:
                        continue
                    item_id = str(rec.get("id") or "")
                    name_key = str(rec.get("name_key") or "")
                    if item_id:
                        names.setdefault(item_id, name)
                    if name_key:
                        names.setdefault(name_key, name)
            except Exception:
                pass
            self._catalog_name_cache = names
        return self._catalog_name_cache.get(str(key))

    def match_item(self, it, flt):
        name = self._item_display_name(it)
        if flt == "材料":
            m = it.get("material")
            return isinstance(m, (int, float)) and 1 <= m <= 7
        if flt == "记忆之花":
            return "记忆之花" in name
        if flt == "武器":
            return any(k in name for k in WEAPON_KW)
        if flt == "防具":
            return any(k in name for k in ARMOR_KW)
        if flt == "药品":
            return any(k in name for k in MED_KW)
        return True

    def refresh_item_list(self):
        if not hasattr(self, "item_listbox"):
            return
        data = self.inventory or {}
        items = data.get("items") or []
        q = self.item_search_var.get().strip().lower()
        flt = self.item_filter_var.get()
        out = []
        for it in items:
            name = self._item_display_name(it)
            if not self.match_item(it, flt):
                continue
            if q and q not in name.lower() and q not in str(it.get("name") or "").lower() \
                    and q not in str(it.get("id") or "").lower():
                continue
            out.append(it)
        out.sort(key=lambda x: self._item_display_name(x))
        self.item_current = out
        self.item_listbox.delete(0, tk.END)
        for it in out[:3000]:
            self.item_listbox.insert(tk.END, "%s    ×%s" % (self._item_display_name(it), fmt_num(it.get("amount"))))
        self.item_count_var.set("%d 项" % len(out))

    def _request_inventory(self):
        self.inventory_request += 1
        self.inventory_request_ts = time.time()
        self.write_config()

    def _fill_materials(self):
        items = (self.inventory or {}).get("items") or []
        try:
            target = int(float(self.entries["fill"].get()))
        except (ValueError, tk.TclError):
            target = 999999
        target = max(0, min(999999, target))
        n = 0
        for it in items:
            m = it.get("material")
            if isinstance(m, (int, float)) and 1 <= m <= 7:
                self.item_seq += 1
                self.item_ops.append({"seq": self.item_seq, "kind": "item", "id": it.get("id"), "target": target})
                n += 1
        if not n:
            messagebox.showinfo("提示", "背包里没有材料类型 1-7 的物品（先刷新背包）")
            return
        self.item_ops = self.item_ops[-200:]
        self.write_config()

    def _fill_all_items(self):
        items = (self.inventory or {}).get("items") or []
        try:
            target = int(float(self.entries["fill"].get()))
        except (ValueError, tk.TclError):
            target = 999999
        target = max(1, min(999999, target))
        candidates = []
        for it in items:
            if it.get("editable") is False:
                continue
            amount = it.get("amount")
            if not isinstance(amount, (int, float)):
                continue
            try:
                if int(amount) == target:
                    continue
            except (TypeError, ValueError):
                pass
            candidates.append(it)
        if not candidates:
            messagebox.showinfo("提示", "背包里没有可补满的物品（先刷新背包）")
            return
        if not messagebox.askyesno(
                "确认全部物品补满",
                "将把 %d 件已拥有的可编辑物品设为 %d。\n这会修改大量物品数量，继续？" % (len(candidates), target)):
            if hasattr(self, "item_add_status_var"):
                self.item_add_status_var.set("已取消全部物品补满")
            return
        n = 0
        for it in candidates:
            self.item_seq += 1
            self.item_ops.append({"seq": self.item_seq, "kind": "item", "id": it.get("id"), "target": target})
            n += 1
        self.item_ops = self.item_ops[-200:]
        self.write_config()
        if hasattr(self, "item_add_status_var"):
            self.item_add_status_var.set("已排队补满 %d 件物品到 %d" % (n, target))

    def _add_item_by_id(self):
        item_id = self.item_add_id_var.get().strip()
        if not item_id:
            self.item_add_status_var.set("先填写物品 编号")
            return
        try:
            target = int(float(self.item_add_num_var.get()))
        except (ValueError, tk.TclError):
            target = 1
        target = max(1, min(999999, target))
        self.item_add_status_var.set("正在添加 %s ×%d ..." % (item_id, target))
        quoted = json.dumps(item_id)
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp then return { ok = false, error = "no backpack" } end
local valid = PBZ.safe(function() return bp:IsValidItemID(FName(__ID__)) end)
if valid == false then return { ok = false, error = "invalid item id" } end
local ok, err = pcall(function() bp:AddPropsToBackPack(__TARGET__, FName(__ID__), false) end)
if not ok then return { ok = false, error = tostring(err) } end
return { ok = true }
'''.replace("__ID__", quoted).replace("__TARGET__", str(target))
        self._rpc_enqueue_eval(code, lambda res: self._item_add_done(item_id, target, res), 20.0)

    def _item_add_done(self, item_id, target, res):
        if not res.get("ok"):
            self.item_add_status_var.set("添加失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and not val.get("ok"):
            self.item_add_status_var.set("添加失败：" + str(val.get("error")))
            return
        self.item_add_status_var.set("已添加 %s ×%d，正在刷新背包..." % (item_id, target))
        self._request_inventory()

    def _add_medicine_extra(self):
        try:
            val = int(float(self.entries["medExtra"].get()))
        except (ValueError, tk.TclError):
            val = 0
        if val:
            self.queue_player("medicineExtra", value=val)

    # ---------- 配置 / 操作 ----------
    def queue_item(self, kind, id=None, target=0):
        self.item_seq += 1
        op = {"seq": self.item_seq, "kind": kind, "target": target}
        if kind == "item":
            op["id"] = id
        self.item_ops.append(op)
        self.item_ops = self.item_ops[-200:]
        self.write_config()

    def queue_player(self, kind, **kwargs):
        self.player_seq += 1
        op = {"seq": self.player_seq, "kind": kind}
        op.update(kwargs)
        self.player_ops.append(op)
        self.player_ops = self.player_ops[-100:]
        self.write_config()

    def num(self, entry, default, lo, hi):
        if entry is None:
            return default
        try:
            v = float(entry.get())
        except (ValueError, AttributeError, tk.TclError):
            v = default
        if v != v:
            v = default
        return max(lo, min(hi, v))

    def build_config(self):
        attrs = {}
        for key, var in self.attr_vars.items():
            ent = self.attr_entries.get(key)
            try:
                val = float(ent.get()) if ent is not None and ent.get().strip() != "" else -1.0
            except (ValueError, tk.TclError):
                val = -1.0
            attrs[key] = {"enabled": bool(var.get()), "value": val}
        return {
            "revision": self.revision + 1,
            "compatible": True,
            "modules": {"parry": bool(self.var_parry.get()), "items": True},
            "lock": {"enabled": False, "health": False, "shachi": False, "ultimate": False, "spirit": False,
                     "healthValue": -1, "shachiValue": -1, "ultimateValue": -1, "spiritValue": -1},
            "attrLocks": attrs,
            "inventoryRequest": self.inventory_request,
            "itemOps": self.item_ops[-200:],
            "sceneRequest": 0,
            "sceneOps": [],
            "cheats": {
                "gameSpeed": self.num(self.entries.get("gameSpeed"), 1.0, 0.1, 5),
                "moveSpeed": self.num(self.entries.get("moveSpeed"), 1.0, 0.5, 5),
                "damage": self.num(self.entries.get("damage"), 1.0, 0.1, 100),
                "taken": self.num(self.entries.get("taken"), 1.0, 0.0, 5),
                "medicine": bool(self.var_med.get()),
                "fly": bool(self.var_fly.get()),
            },
            "playerOps": self.player_ops[-100:],
            "parry": {"deflect": bool(self.var_deflect.get()), "dodge": bool(self.var_dodge.get()),
                      "leadMs": int(self.num(self.entries.get("lead"), 120, 0, 300)), "actions": {}},
            "discoverRequest": self.discover_request,
            "actorRequest": self.actor_request,
        }

    def write_config(self):
        cfg = self.build_config()
        if write_json_atomic(os.path.join(self.runtime, "config.json"), cfg):
            self.revision += 1

    def reset_all(self):
        for var in self.attr_vars.values():
            var.set(False)
        self.var_med.set(False)
        self.var_fly.set(False)
        self.var_parry.set(False)
        for name, default in (("gameSpeed", "1.0"), ("moveSpeed", "1.0"), ("damage", "1.0"), ("taken", "1.0")):
            ent = self.entries.get(name)
            if ent is None:
                continue
            ent.delete(0, tk.END)
            ent.insert(0, default)
        self.item_ops.clear()
        self.player_ops.clear()
        self.write_config()

    # ---------- 传送 ----------
    def _save_positions(self):
        try:
            with open(POSITIONS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.positions, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _load_positions(self):
        data = read_json(POSITIONS_PATH)
        return data if isinstance(data, dict) else {}

    def _current_pos(self):
        player = self.telemetry.get("player") or {}
        pos = player.get("position")
        if isinstance(pos, dict) and all(k in pos for k in ("x", "y", "z")):
            return pos
        return None

    def _save_current_pos(self):
        pos = self._current_pos()
        if not pos:
            messagebox.showinfo("提示", "还没有读到玩家位置（需进入游戏）")
            return
        self.positions["1"] = {"name": "手动保存", "x": pos["x"], "y": pos["y"], "z": pos["z"]}
        self._save_positions()
        self._refresh_pos_labels()

    def _teleport_saved_pos(self):
        slot = self.positions.get("1")
        if not slot:
            messagebox.showinfo("提示", "还没有保存位置")
            return
        self._teleport_player(slot["x"], slot["y"], slot["z"])

    def _undo_teleport(self):
        pos = self.telemetry.get("player", {}).get("position")
        last = self.positions.get("undo")
        if last:
            self._teleport_player(last["x"], last["y"], last["z"])
            self.positions["undo"] = pos
            self._save_positions()

    def _save_slot(self, slot):
        pos = self._current_pos()
        if not pos:
            messagebox.showinfo("提示", "还没有读到玩家位置")
            return
        self.positions[slot] = {"name": "位置 " + slot, "x": pos["x"], "y": pos["y"], "z": pos["z"]}
        self._save_positions()
        self._refresh_pos_labels()

    def _teleport_slot(self, slot):
        p = self.positions.get(slot)
        if not p:
            messagebox.showinfo("提示", "这个位置还没保存")
            return
        self._teleport_player(p["x"], p["y"], p["z"])

    def _refresh_pos_labels(self):
        for i in range(1, 4):
            p = self.positions.get(str(i))
            if hasattr(self, "pos_rows") and str(i) in self.pos_rows:
                self.pos_rows[str(i)].set("%s" % fmt_num(p.get("x")) if p else "(空)")

    def _teleport_actor(self):
        sel = self.actor_listbox.curselection()
        if not sel:
            return
        it = self.actor_current[sel[0]] if sel[0] < len(self.actor_current) else None
        if not it:
            return
        try:
            x, y, z = float(it["x"]), float(it["y"]), float(it["z"])
        except (KeyError, TypeError, ValueError):
            messagebox.showwarning("传送失败", "该对象没有有效坐标")
            return
        if not all(math.isfinite(v) for v in (x, y, z)):
            messagebox.showwarning("传送失败", "该对象没有有效坐标")
            return
        self._teleport_player(x, y, z)

    def _teleport_coords(self):
        try:
            x = float(self.pos_x.get()); y = float(self.pos_y.get()); z = float(self.pos_z.get())
        except ValueError:
            messagebox.showinfo("提示", "坐标必须是数字")
            return
        self._teleport_player(x, y, z)

    def _teleport_player(self, x, y, z):
        try:
            x, y, z = float(x), float(y), float(z)
        except (TypeError, ValueError):
            messagebox.showwarning("传送失败", "目标坐标无效")
            return
        if not all(math.isfinite(v) for v in (x, y, z)):
            messagebox.showwarning("传送失败", "目标坐标无效")
            return
        code = (
            "local UEHelpers = require('UEHelpers')\n"
            "local pc = UEHelpers.GetPlayerController()\n"
            "if not pc then return {ok=false, error='未找到玩家控制器'} end\n"
            "local pawn = pc.Pawn\n"
            "if not pawn then return {ok=false, error='未找到玩家角色'} end\n"
            "local before = pawn:K2_GetActorLocation()\n"
            "local to = {X=%.4f, Y=%.4f, Z=%.4f}\n"
            "local sweep = {}\n"
            "local ok, res = pcall(function() return pawn:K2_SetActorLocation(to, false, sweep, true) end)\n"
            "local after = pawn:K2_GetActorLocation()\n"
            "if not after then return {ok=false, error='传送后无法读取位置'} end\n"
            "local close = math.abs(after.X - to.X) + math.abs(after.Y - to.Y) + math.abs(after.Z - to.Z) < 200\n"
            "return {ok = ok and res == true and close, result = tostring(res), moved = close, before = {x = before.X, y = before.Y, z = before.Z}, after = {x = after.X, y = after.Y, z = after.Z}}\n"
        ) % (x, y, z)
        self.teleport_info_var.set("正在传送到目标位置...")
        self._rpc_enqueue_eval(code, self._teleport_player_done, 8.0)

    def _teleport_player_done(self, res):
        if not res.get("ok"):
            msg = res.get("error") or "传送通信失败"
            self.teleport_info_var.set("传送失败：%s" % msg)
            messagebox.showwarning("传送失败", msg)
            return
        val = res.get("value")
        if isinstance(val, dict) and val.get("ok"):
            after = val.get("after") or {}
            try:
                x, y, z = float(after.get("x", 0)), float(after.get("y", 0)), float(after.get("z", 0))
                self.teleport_info_var.set("传送成功 · %.0f / %.0f / %.0f" % (x, y, z))
            except (TypeError, ValueError):
                self.teleport_info_var.set("传送成功")
            return
        err = (val.get("error") if isinstance(val, dict) else None) or "目标位置无法到达"
        self.teleport_info_var.set("传送失败：%s" % err)
        messagebox.showwarning("传送失败", err)

    def _scan_actors(self):
        self.actor_request += 1
        self.actor_request_ts = time.time()
        self.write_config()
        self.teleport_info_var.set("已请求扫描，稍等...")
        self.root.after(1200, lambda: self.load_actors(force=True))

    def load_actors(self, force=False):
        path = os.path.join(self.runtime, "actors.json")
        try:
            mt = os.path.getmtime(path)
        except OSError:
            return
        if force or mt != self.actors_mtime:
            self.actors = read_json(path)
            self.actors_mtime = mt
            self.refresh_actor_list()
            try:
                self.refresh_summon_list()
            except Exception:
                pass

    def _actor_name_data(self):
        if not hasattr(self, "_actor_name_data_cache"):
            data = read_json(os.path.join(self.data_dir, "actor_names_zh.json"))
            self._actor_name_data_cache = data if isinstance(data, dict) else {}
        return self._actor_name_data_cache

    def _world_display(self, world):
        text = str(world or "").strip()
        if not text:
            return "未知世界"
        worlds = self._actor_name_data().get("worlds") or {}
        if text in worlds:
            return str(worlds[text])
        if not re.search(r"[A-Za-z]", text):
            return text
        return "游戏世界"

    def _actor_display_name(self, actor):
        desc = actor.get("desc")
        if isinstance(desc, str) and desc.strip():
            text = desc.strip().replace("TestDescd", "测试交互对象").replace("seq", "序列").replace("Test", "测试")
            if re.search(r"[\u4e00-\u9fff]", text) and not re.search(r"[A-Za-z]", text):
                return text
        cls = str(actor.get("class") or "")
        mapping = self._actor_name_data().get("classes") or {}
        cn = mapping.get(cls)
        if cn:
            return str(cn)
        if re.search(r"[\u4e00-\u9fff]", cls) and not re.search(r"[A-Za-z]", cls):
            return cls
        return "场景对象"

    def refresh_actor_list(self):
        if not hasattr(self, "actor_listbox"):
            return
        data = self.actors or {}
        actors = data.get("actors") or []
        q = self.actor_search_var.get().strip().lower()
        out = []
        for a in actors:
            name = self._actor_display_name(a)
            if q and q not in name.lower() and q not in str(a.get("class") or "").lower() and q not in str(a.get("desc") or "").lower():
                continue
            out.append(a)
        self.actor_current = out
        self.actor_listbox.delete(0, tk.END)
        for a in out[:1500]:
            name = self._actor_display_name(a)
            self.actor_listbox.insert(tk.END, "%s  %s米" % (name, fmt_num(a.get("distance"))))
        self.teleport_info_var.set("%d 个对象 · %s" % (len(out), self._world_display(data.get("world"))))

    # ---------- 探测 ----------
    def _scan_discover(self):
        self.discover_request += 1
        self.write_config()
        self._set_probe_text("已请求扫描游戏对象（游戏类与子系统），稍后点击“筛选结果 / 刷新”。\n")
        self.root.after(2500, self._refresh_probe_text)

    def _auto_probe(self):
        """首次启动时自动请求一次背包与对象扫描，省得手动点。"""
        sid = self.telemetry.get("sessionId") if isinstance(self.telemetry, dict) else None
        settings = load_settings()
        if not os.path.exists(os.path.join(self.runtime, "discover.txt")) or (sid and settings.get("discover_session") != sid):
            self.discover_request += 1
            if sid:
                settings["discover_session"] = sid
                settings["runtime_dir"] = self.runtime
                save_settings(settings)
        if self.inventory is None:
            self.inventory_request += 1
        self.write_config()

    def _apply_probe_keyword(self, keyword):
        self.probe_keyword_var.set(keyword)
        self.probe_title_var.set("高级模块探测" + ("：" + keyword if keyword else ""))
        self._refresh_probe_text()

    def _refresh_probe_text(self):
        path = os.path.join(self.runtime, "discover.txt")
        if not os.path.exists(path):
            self._set_probe_text("发现数据文件尚未生成。\n先重启游戏加载新版模块，再点击“扫描游戏对象”。\n")
            return
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
        except OSError:
            return
        kw = self.probe_keyword_var.get().strip()
        if kw:
            parts = [p.strip().lower() for p in kw.split("|") if p.strip()]
            lines = [l for l in lines if any(p in l.lower() for p in parts)]
        if len(lines) > 2500:
            lines = lines[:2500] + ["...（已截断，完整内容见发现数据文件）"]
        self._set_probe_text("\n".join(lines) if lines else "没有匹配内容。")

    def _set_probe_text(self, text):
        if not hasattr(self, "probe_text"):
            return
        self.probe_text.config(state="normal")
        self.probe_text.delete("1.0", "end")
        self.probe_text.insert("end", text)
        self.probe_text.config(state="disabled")

    def _open_runtime_file(self, name):
        path = os.path.join(self.runtime, name)
        if os.path.exists(path):
            try:
                os.startfile(path)
            except OSError:
                pass
        else:
            messagebox.showinfo("提示", "文件还不存在：\n" + path)

    def _open_ue4ss_log(self):
        path = os.path.normpath(os.path.join(self.runtime, "..", "..", "..", "UE4SS.log"))
        if os.path.exists(path):
            try:
                os.startfile(path)
            except OSError:
                pass
        else:
            messagebox.showinfo("提示", "没找到日志：\n" + path)

    # ---------- 目录 ----------
    def change_runtime(self):
        chosen = filedialog.askdirectory(parent=self.root, title="选择游戏模组的运行文件夹")
        if chosen:
            self.runtime = os.path.abspath(chosen)
            os.makedirs(self.runtime, exist_ok=True)
            save_settings({"runtime_dir": self.runtime})
            self.runtime_label_var.set("运行目录：" + self.runtime)
            self.telemetry_path = None
            self.telemetry_mtime = None
            self.inventory = None
            self.inventory_mtime = None
            self.write_config()

    # ---------- 自动弹反 ----------
    def parry_poll(self):
        try:
            path = os.path.join(self.runtime, "parry-cmd.txt")
            with open(path, "r", encoding="ascii", errors="ignore") as f:
                lines = f.read().splitlines()
            for line in lines:
                parts = line.split()
                if len(parts) < 7 or parts[0] != "PBZPARRY" or parts[-1] != "end":
                    continue
                sess = parts[1]
                try:
                    seq = int(parts[2]); kind = parts[3]; press_ms = int(parts[4]); hit_ms = int(parts[5])
                except ValueError:
                    continue
                if sess != self.parry_session:
                    self.parry_session = sess
                    self.parry_last_seq = 0
                if seq <= self.parry_last_seq:
                    continue
                self.parry_last_seq = seq
                self.schedule_parry(kind, press_ms, hit_ms)
        except OSError:
            pass
        self.root.after(10, self.parry_poll)

    def schedule_parry(self, kind, press_ms, hit_ms):
        press_ms = max(0, min(3000, press_ms))

        def do_press():
            if not game_foreground():
                return
            if kind == "deflect":
                send_mouse(True)
                self.root.after(35, lambda: send_mouse(False))
            elif kind == "hold":
                send_mouse(True)
                rel = max(40, hit_ms - press_ms + 60)
                self.root.after(rel, lambda: send_mouse(False))
            elif kind == "dodge":
                send_key(0x10, True)
                self.root.after(35, lambda: send_key(0x10, False))

        self.root.after(press_ms, do_press)

    # ---------- 热键 ----------
    def hotkey_poll(self):
        try:
            user32 = ctypes.windll.user32
            ctrl = bool(user32.GetAsyncKeyState(0x11) & 0x8000)
            if ctrl:
                mapping = ((0x70, "hp"), (0x71, "shachi"), (0x72, "dark"), (0x73, "spirit"))
                for vk, key in mapping:
                    if user32.GetAsyncKeyState(vk) & 0x0001:
                        var = self.attr_vars.get(key)
                        if var is not None:
                            var.set(not var.get())
                            self.write_config()
                if user32.GetAsyncKeyState(0x74) & 0x0001:
                    self.var_parry.set(not self.var_parry.get())
                    self.write_config()
                if user32.GetAsyncKeyState(0x75) & 0x0001:
                    self.var_autoexec.set(not self.var_autoexec.get())
                if user32.GetAsyncKeyState(0x76) & 0x0001:
                    self.var_autocombo.set(not self.var_autocombo.get())
                if user32.GetAsyncKeyState(0x77) & 0x0001:
                    self.var_autopickup.set(not self.var_autopickup.get())
                    self._toggle_autopickup()
                if user32.GetAsyncKeyState(0x78) & 0x0001:
                    self.var_autoqte.set(not self.var_autoqte.get())
                    self._toggle_autoqte()
        except Exception:
            pass
        self.root.after(50, self.hotkey_poll)

    # ---------- 数据轮询 ----------
    def refresh(self):
        self._rpc_process()
        self._poll_update_result()
        self._refresh_telemetry()
        self._refresh_status()
        self._fov_write_control()
        self._autopickup_write_control()
        self._autoqte_write_control()
        self._autoexecute_tick()
        self._autocombo_tick()
        self._update_battle_auto_status()
        self.load_inventory(force=False)
        self.load_actors(force=False)
        self._ensure_page_data()
        self.root.after(250, self.refresh)

    def _ensure_page_data(self):
        now = time.time()
        if self.current_page == "item":
            inv = self.inventory or {}
            if not inv.get("items") and now - getattr(self, "inventory_request_ts", 0.0) > 3.0:
                self._request_inventory()
        elif self.current_page == "teleport":
            data = self.actors or {}
            if not data.get("actors") and now - getattr(self, "actor_request_ts", 0.0) > 3.0:
                self.actor_request += 1
                self.actor_request_ts = now
                self.write_config()

    def _autoexecute_tick(self):
        try:
            if not self.var_autoexec.get():
                return
            if not game_foreground():
                return
            mt = getattr(self, "telemetry_mtime", 0.0) or 0.0
            if mt and time.time() - mt > 2.0:
                return
            t = self.telemetry or {}
            combat = t.get("combat") or {}
            boss = t.get("boss") or {}
            if not (combat.get("inCombat") or boss.get("active")):
                return
            self.autoexec_sent = getattr(self, "autoexec_sent", 0) + 1
            send_key(0x45, True)
            self.root.after(35, lambda: send_key(0x45, False))
        except Exception:
            pass

    def _autocombo_tick(self):
        try:
            if not self.var_autocombo.get():
                return
            if not game_foreground():
                return
            mt = getattr(self, "telemetry_mtime", 0.0) or 0.0
            if mt and time.time() - mt > 2.0:
                return
            t = self.telemetry or {}
            combat = t.get("combat") or {}
            boss = t.get("boss") or {}
            if not (combat.get("inCombat") or boss.get("active")):
                return
            self.autocombo_sent = getattr(self, "autocombo_sent", 0) + 1
            send_left_mouse(True)
            self.root.after(35, lambda: send_left_mouse(False))
        except Exception:
            pass

    def _update_battle_auto_status(self):
        if not hasattr(self, "battle_auto_status_var"):
            return
        try:
            bits = []
            if self.var_autoexec.get():
                bits.append("处决：开（已按 E 键 %d 次）" % getattr(self, "autoexec_sent", 0))
            if self.var_autocombo.get():
                bits.append("连招：开（已点击 %d 次）" % getattr(self, "autocombo_sent", 0))
            if not bits:
                self.battle_auto_status_var.set("战斗自动：未启用")
                return
            t = self.telemetry or {}
            combat = t.get("combat") or {}
            boss = t.get("boss") or {}
            active = bool(combat.get("inCombat") or boss.get("active"))
            mt = getattr(self, "telemetry_mtime", 0.0) or 0.0
            fresh = bool(mt) and time.time() - mt <= 2.0
            state = "战斗中" if (active and fresh) else ("脱战/待命" if fresh else "状态数据过期/待命")
            if not game_foreground():
                state += "；游戏非前台"
            self.battle_auto_status_var.set("战斗自动：%s；%s" % ("、".join(bits), state))
        except Exception:
            pass

    def _diag_autoqte(self):
        code = r'''
local out = {}
for _, name in ipairs({"PBZQTEObject", "PBZQTEObject_Hold", "PBZQTEObject_Pressed"}) do
  local arr = PBZ.safe(function() return FindAllOf(name) end) or {}
  out[#out + 1] = { name = name, count = #arr }
end
return out
'''
        self.autoqte_status_var.set("自动快速反应：检查中...")
        self._rpc_enqueue_eval(code, self._diag_autoqte_done, 12.0)

    def _diag_autoqte_done(self, res):
        if not res.get("ok"):
            self.autoqte_status_var.set("自动快速反应：检查失败：" + str(res.get("error")))
            return
        val = res.get("value") or []
        total = 0
        parts = []
        if isinstance(val, list):
            for row in val:
                if isinstance(row, dict):
                    n = int(row.get("count") or 0)
                    total += n
                    parts.append("%s=%d" % (row.get("name"), n))
        self.autoqte_status_var.set("自动快速反应：当前对象 %d 个（%s）%s" % (
            total, "，".join(parts) or "无", "；自动循环已开启" if getattr(self, "autoqte_active", False) else "；自动循环未开启"))

    def _diag_autopickup(self):
        code = r'''
local arr = PBZ.safe(function() return FindAllOf("PBZPickupActor") end) or {}
local out = { total = #arr, pickable = 0, auto = 0, items = {} }
for _, a in ipairs(arr) do
  if PBZ.isValid(a) then
    if PBZ.safe(function() return a.bIsPickable end) == true then out.pickable = out.pickable + 1 end
    if PBZ.safe(function() return a.bAutoPickup end) == true then out.auto = out.auto + 1 end
    if #out.items < 5 then
      local id = PBZ.safe(function() return a.ItemId:ToString() end)
      if id then out.items[#out.items + 1] = id end
    end
  end
end
return out
'''
        self.autopickup_status_var.set("自动拾取：检查中...")
        self._rpc_enqueue_eval(code, self._diag_autopickup_done, 12.0)

    def _diag_autopickup_done(self, res):
        if not res.get("ok"):
            self.autopickup_status_var.set("自动拾取：检查失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if not isinstance(val, dict):
            self.autopickup_status_var.set("自动拾取：检查返回格式不支持")
            return
        items = val.get("items") or []
        self.autopickup_status_var.set("自动拾取：当前掉落 %s 个（可拾取 %s，已标记自动 %s）%s" % (
            val.get("total"), val.get("pickable"), val.get("auto"),
            ("；样本：" + ", ".join(str(x) for x in items)) if items else ""))

    def _refresh_telemetry(self):
        files = glob.glob(os.path.join(self.runtime, "telemetry-*.jsonl"))
        if not files:
            self.telemetry = {}
            return
        path = max(files, key=os.path.getmtime)
        mt = os.path.getmtime(path)
        if path != self.telemetry_path or mt != self.telemetry_mtime:
            rec = tail_json_line(path)
            if isinstance(rec, dict):
                self.telemetry = rec
            self.telemetry_path = path
            self.telemetry_mtime = mt

    def _refresh_status(self):
        t = self.telemetry or {}
        lifecycle = t.get("lifecycle")
        suite = str(t.get("suiteVersion") or "")
        if not t:
            self.status_var.set("未连接游戏（等待游戏模组写入状态数据）")
        elif lifecycle == "playing":
            self.status_var.set("游戏已连接 · 世界 %s · 模块版本 %s" % (
                self._world_display(t.get("player", {}).get("world")), suite or "?"))
        elif lifecycle == "noPlayer":
            self.status_var.set("已连接 · 主菜单或加载中 · 模块版本 %s" % (suite or "?"))
        else:
            self.status_var.set("已连接 · 状态 %s" % lifecycle)

        if suite and not suite.startswith("2.4"):
            self.version_warn.set("游戏内模块版本 %s 不是 2.4，请重启游戏" % suite)
        else:
            self.version_warn.set("")

        money = t.get("money")
        self.money_var.set(fmt_num(money) if isinstance(money, (int, float)) else "--")

        attrs = t.get("attrs") if isinstance(t.get("attrs"), dict) else {}
        for key, _label, _hasmax in ATTRS + EXTRA_ATTRS:
            a = attrs.get(key)
            if isinstance(a, dict) and isinstance(a.get("current"), (int, float)):
                if isinstance(a.get("max"), (int, float)):
                    self.attr_cur[key].set("当前 %s / %s" % (fmt_num(a["current"]), fmt_num(a["max"])))
                else:
                    self.attr_cur[key].set("当前 %s" % fmt_num(a["current"]))
            elif key == "hp" and isinstance(t.get("health"), dict) and t["health"].get("valid"):
                h = t["health"]
                self.attr_cur[key].set("当前 %s / %s" % (fmt_num(h.get("current")), fmt_num(h.get("max"))))
            else:
                self.attr_cur[key].set("当前 --")

        p = t.get("parry") or {}
        self.parry_stat_var.set("格挡 %s / 闪避 %s / 受击 %s" % (
            fmt_num(p.get("deflects", 0)), fmt_num(p.get("dodges", 0)), fmt_num(p.get("hitsTaken", 0))))

        pos = t.get("player", {}).get("position") if isinstance(t.get("player"), dict) else None
        if isinstance(pos, dict):
            if not self.pos_x.get():
                self.pos_x.set(fmt_num(pos.get("x")))
                self.pos_y.set(fmt_num(pos.get("y")))
                self.pos_z.set(fmt_num(pos.get("z")))

    def load_inventory(self, force=False):
        path = os.path.join(self.runtime, "inventory.json")
        try:
            mt = os.path.getmtime(path)
        except OSError:
            return
        if force or mt != self.inventory_mtime:
            data = read_json(path)
            if isinstance(data, dict):
                self.inventory = data
                self.inventory_mtime = mt
                self.refresh_item_list()

    # ---------- 关闭 ----------
    def _autoqte_write_control(self, active=None):
        if active is None:
            if not getattr(self, "autoqte_active", False):
                return
            active = True
        try:
            path = os.path.join(self.runtime, "autoqte.txt")
            with open(path, "w", encoding="ascii") as f:
                if active:
                    f.write("1 %d\n" % int(time.time()))
                else:
                    f.write("0 0\n")
        except OSError:
            pass

    def _toggle_autoqte(self):
        enabled = bool(self.var_autoqte.get())
        self.autoqte_active = enabled
        if not enabled:
            self._autoqte_write_control(False)
            self.autoqte_status_var.set("自动快速反应：已关闭")
            return
        self._autoqte_write_control()
        self.autoqte_status_var.set("自动快速反应：正在启动...")
        self._rpc_enqueue_eval(AUTOQTE_LOOP_CODE, self._autoqte_loop_started, 15.0)

    def _autoqte_loop_started(self, res):
        if not getattr(self, "autoqte_active", False):
            return
        if not res.get("ok"):
            self.var_autoqte.set(False)
            self.autoqte_active = False
            self._autoqte_write_control(False)
            self.autoqte_status_var.set("自动快速反应启动失败：" + str(res.get("error")))
            return
        if res.get("value") == "already":
            self.autoqte_status_var.set("自动快速反应：运行中（出现快速反应时自动完成）")
        else:
            self.autoqte_status_var.set("自动快速反应：已启动（出现快速反应时自动完成）")

    def _autopickup_write_control(self, active=None):
        if active is None:
            if not getattr(self, "autopickup_active", False):
                return
            active = True
        try:
            path = os.path.join(self.runtime, "autopickup.txt")
            with open(path, "w", encoding="ascii") as f:
                if active:
                    f.write("1 %d\n" % int(time.time()))
                else:
                    f.write("0 0\n")
        except OSError:
            pass

    def _toggle_autopickup(self):
        enabled = bool(self.var_autopickup.get())
        self.autopickup_active = enabled
        if not enabled:
            self._autopickup_write_control(False)
            self.autopickup_status_var.set("自动拾取：已关闭")
            return
        self._autopickup_write_control()
        self.autopickup_status_var.set("自动拾取：正在启动...")
        self._rpc_enqueue_eval(AUTOPICKUP_LOOP_CODE, self._autopickup_loop_started, 15.0)

    def _autopickup_loop_started(self, res):
        if not getattr(self, "autopickup_active", False):
            return
        if not res.get("ok"):
            self.var_autopickup.set(False)
            self.autopickup_active = False
            self._autopickup_write_control(False)
            self.autopickup_status_var.set("自动拾取启动失败：" + str(res.get("error")))
            return
        if res.get("value") == "already":
            self.autopickup_status_var.set("自动拾取：运行中（等待掉落物）")
        else:
            self.autopickup_status_var.set("自动拾取：已启动（等待掉落物）")

    def _fov_write_control(self, active=None, target=None):
        if active is None:
            if not getattr(self, "fov_override_active", False):
                return
            active = True
            target = getattr(self, "fov_target", None)
        try:
            path = os.path.join(self.runtime, "fov_override.txt")
            with open(path, "w", encoding="ascii") as f:
                if active and target:
                    f.write("%.3f %d\n" % (target, int(time.time())))
                else:
                    f.write("0 0\n")
        except OSError:
            pass

    def _apply_fov(self):
        try:
            target = float(self.e_fov.get())
        except (AttributeError, ValueError):
            self.fov_status_var.set("视野需要数字")
            return
        target = max(30.0, min(130.0, target))
        self.fov_target = target
        self.fov_override_active = True
        self._fov_write_control(True, target)
        self.fov_status_var.set("正在启动视野覆盖（%.0f）..." % target)
        self._rpc_enqueue_eval(FOV_LOOP_CODE, self._fov_loop_started, 15.0)

    def _fov_loop_started(self, res):
        if not res.get("ok"):
            self.fov_override_active = False
            self._fov_write_control(False, None)
            self.fov_status_var.set("视野覆盖启动失败：" + str(res.get("error")))
            return
        target = getattr(self, "fov_target", None)
        label = "%.0f" % target if target else "?"
        if res.get("value") == "already":
            self.fov_status_var.set("视野覆盖运行中（%s）" % label)
        else:
            self.fov_status_var.set("视野覆盖已启动（%s）" % label)

    def _stop_fov(self):
        self.fov_override_active = False
        self.fov_target = None
        self._fov_write_control(False, None)
        if hasattr(self, "fov_status_var"):
            self.fov_status_var.set("视野覆盖已停止")

    def on_close(self):
        try:
            self.autoqte_active = False
            self._autoqte_write_control(False)
        except Exception:
            pass
        try:
            self.autopickup_active = False
            self._autopickup_write_control(False)
        except Exception:
            pass
        try:
            self._stop_fov()
        except Exception:
            pass
        try:
            self._esp_stop()
        except Exception:
            pass
        try:
            send_key(0x45, False)
            send_left_mouse(False)
        except Exception:
            pass
        for var in self.attr_vars.values():
            var.set(False)
        self.var_med.set(False)
        self.var_fly.set(False)
        self.var_parry.set(False)
        for name, default in (("gameSpeed", "1.0"), ("moveSpeed", "1.0"), ("damage", "1.0"), ("taken", "1.0")):
            ent = self.entries.get(name)
            if ent is None:
                continue
            try:
                ent.delete(0, tk.END)
                ent.insert(0, default)
            except tk.TclError:
                pass
        self.item_ops.clear()
        self.player_ops.clear()
        self.write_config()
        self.root.destroy()


def acquire_single_instance():
    if os.name != "nt":
        return True, None
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, "Local\\PBZTrainerManager")
        if handle and kernel32.GetLastError() == 183:
            return False, handle
        return True, handle
    except Exception:
        return True, None



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", help="游戏模组运行目录")
    args = parser.parse_args()

    root = tk.Tk()
    try:
        icon = os.path.join(BUNDLE_DIR, "assets", "app.ico")
        if os.path.isfile(icon):
            root.iconbitmap(icon)
    except Exception:
        pass
    root.withdraw()
    ok, mutex = acquire_single_instance()
    if not ok:
        messagebox.showinfo("提示", "管理器已在运行，请不要重复启动。", parent=root)
        root.destroy()
        return 0
    runtime = pick_runtime_dir(args.runtime, root)
    if not runtime:
        messagebox.showwarning("未找到", "未自动找到游戏模组运行目录，请手动选择。")
        runtime = filedialog.askdirectory(parent=root, title="选择游戏模组的运行文件夹")
    if not runtime:
        root.destroy()
        return 1
    root.deiconify()
    app = App(root, runtime)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
