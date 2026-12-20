# -*- coding: utf-8 -*-
"""ESP 叠加层：读取 telemetry 相机 + actors.json，把敌人/NPC/任务/物品投影到游戏画面上。"""
import ctypes
import json
import math
import os
import time
import tkinter as tk
from ctypes import wintypes

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
ACCENT = "#2f7df6"
TEXT = "#1f2733"
MUTED = "#7a8595"
FONT = "Microsoft YaHei UI"

ESP_BG = "#010203"  # palette color-keyed to transparent
COLORS = {
    "enemy": ("#ff4d4f", "#ffd6d6"),
    "npc": ("#3ddc84", "#d4ffe3"),
    "quest": ("#ffd23f", "#fff4c7"),
    "item": ("#c86bff", "#f2dcff"),
}
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
GWL_EXSTYLE = -20
SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020 | 0x0040

ESP_LOOP_CODE = r'''
if PBZ.esp3Started then return "already" end
PBZ.esp3Started = true
local UEHelpers = require("UEHelpers")
local BASE = PBZ.runtime
local CONTROL = BASE .. "/esp3_control.txt"
local RESCAN = BASE .. "/esp3_rescan.txt"
local OUT = BASE .. "/esp3.json"
local cache = {}
local scanList = nil
local scanIdx = 0
local newCache = {}
local ticks = 0
local running = false
local lastScanAt = 0
local scanPx, scanPy, scanPz = nil, nil, nil

local function readFile(path)
  local f = io.open(path, "rb")
  if not f then return nil end
  local s = f:read("a")
  f:close()
  return s
end

local function descOf(a)
  local d = PBZ.safe(function() return a.ActorDesc end)
  if d == nil then return "" end
  local s = PBZ.safe(function() return d:ToString() end)
  if type(s) == "string" and s ~= "" then return s end
  local vc = PBZ.safe(function() return d.ValueCache:ToString() end)
  if type(vc) == "string" then return vc end
  return ""
end

local function relevant(cls)
  if cls == "BP_Renewal_Hun_C" then return false end
  if cls:find("Monster", 1, true) or cls:find("NPC", 1, true) then return true end
  if cls:find("Flow", 1, true) or cls:find("Quest", 1, true) or cls:find("Interact", 1, true) then return true end
  if cls:find("Pickup", 1, true) or cls:find("Item", 1, true) or cls:find("Bell", 1, true)
     or cls:find("Chest", 1, true) or cls:find("Flower", 1, true) then return true end
  return false
end

local function beginScan()
  scanPx, scanPy, scanPz = nil, nil, nil
  local pc = UEHelpers.GetPlayerController()
  local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
  local pl = pawn and PBZ.safe(function() return pawn:K2_GetActorLocation() end) or nil
  if pl then scanPx, scanPy, scanPz = pl.X, pl.Y, pl.Z end
  scanList = FindAllOf("Actor") or {}
  scanIdx = 0
  newCache = {}
  lastScanAt = os.time()
end

local function finishScan()
  if scanList and scanIdx >= #scanList then
    cache = newCache
    scanList = nil
    newCache = {}
  end
end

local function tick()
  ticks = ticks + 1
  if ticks % 5 == 0 then
    local ctl = readFile(CONTROL)
    local on = false
    if ctl then
      local stamp = tonumber(ctl:match("^1%s+(%d+)"))
      if stamp and math.abs(os.time() - stamp) <= 8 then on = true end
    end
    running = on
    if not on then
      scanList = nil
      return
    end
    if readFile(RESCAN) then
      os.remove(RESCAN)
      beginScan()
    end
  end
  if not running then
    scanList = nil
    return
  end
  if not scanList and (os.time() - lastScanAt) >= 4 then
    beginScan()
  end
  if scanList then
    local processed = 0
    while scanIdx < #scanList and processed < 120 do
      scanIdx = scanIdx + 1
      processed = processed + 1
      local a = scanList[scanIdx]
      if a and PBZ.isValid(a) then
        local cls = PBZ.safe(function() return a:GetClass():GetFName():ToString() end) or ""
        if relevant(cls) then
          local l = PBZ.safe(function() return a:K2_GetActorLocation() end)
          local keep = true
          if not (cls:find("Monster", 1, true) or cls:find("NPC", 1, true)) then
            if scanPx and l then
              local ddx = l.X - scanPx
              local ddy = l.Y - scanPy
              local ddz = l.Z - scanPz
              if ddx * ddx + ddy * ddy + ddz * ddz > 20000 * 20000 then keep = false end
            else
              keep = false
            end
          end
          if keep then
            newCache[#newCache + 1] = { actor = a, cls = cls, desc = descOf(a) }
          end
        end
      end
    end
    finishScan()
  end
  local pc = UEHelpers.GetPlayerController()
  local out = { actors = {}, camera = nil, player = nil }
  local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
  if pawn and PBZ.isValid(pawn) then
    local pl = PBZ.safe(function() return pawn:K2_GetActorLocation() end)
    if pl then out.player = { x = pl.X, y = pl.Y, z = pl.Z } end
  end
  local cam = pc and PBZ.safe(function() return pc.PlayerCameraManager end) or nil
  if cam and PBZ.isValid(cam) then
    local cl = PBZ.safe(function() return cam:GetCameraLocation() end)
    local cr = PBZ.safe(function() return cam:GetCameraRotation() end)
    local fw = PBZ.safe(function() return cam:GetFOVAngle() end)
    if cl and cr then
      out.camera = {
        location = { x = cl.X, y = cl.Y, z = cl.Z },
        rotation = { pitch = cr.Pitch, yaw = cr.Yaw, roll = cr.Roll },
        fov = type(fw) == "number" and fw or 75,
      }
    end
  end
  local list = out.actors
  for _, e in ipairs(cache) do
    local a = e.actor
    if a and PBZ.isValid(a) then
      local l = PBZ.safe(function() return a:K2_GetActorLocation() end)
      if l then
        local hp = PBZ.safe(function() return a.AttributeSetBase.Health.CurrentValue end)
        local hpm = PBZ.safe(function() return a.AttributeSetBase.Health_Max.CurrentValue end)
        list[#list + 1] = { class = e.cls, desc = e.desc, x = l.X, y = l.Y, z = l.Z,
          hp = type(hp) == "number" and hp or nil,
          hp_max = type(hpm) == "number" and hpm or nil }
        if #list >= 400 then break end
      end
    end
  end
  local tmp = OUT .. ".tmp"
  local f = io.open(tmp, "wb")
  if f then
    f:write(PBZ.encode(out))
    f:close()
    os.remove(OUT)
    os.rename(tmp, OUT)
  end
end

PBZ.esp3Handle = LoopInGameThreadWithDelay(16, function()
  local ok, err = pcall(tick)
  if not ok then PBZ.log("esp loop error: %s", tostring(err)) end
end)
return "loop started"
'''


def find_game_window():
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lp):
        if user32.IsWindowVisible(hwnd):
            b = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, b, 256)
            title = b.value
            if "Phantom Blade Zero" in title and "Fatal" not in title:
                found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def focus_game_window():
    hwnd = find_game_window()
    if not hwnd:
        return
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)


def make_click_through(win):
    win.update_idletasks()
    user32 = ctypes.windll.user32
    hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_FLAGS)
    return hwnd


class EspMixin:
    def _page_esp(self):
        self.esp_enabled_var = tk.BooleanVar(value=False)
        self.esp_show_enemy = tk.BooleanVar(value=True)
        self.esp_show_npc = tk.BooleanVar(value=True)
        self.esp_show_quest = tk.BooleanVar(value=True)
        self.esp_show_item = tk.BooleanVar(value=True)
        self.esp_show_radar = tk.BooleanVar(value=True)
        self.esp_range_var = tk.StringVar(value="150")
        self.esp_status_var = tk.StringVar(value="未开启：勾选“启用 ESP 叠加层”后显示")
        self.esp_win = None
        self.esp_canvas = None
        self.esp_last_scan = 0.0
        self.esp_data = None
        self.esp_data_mtime = 0.0
        self.esp_last_heartbeat = 0.0

        f = tk.Frame(self.content, bg=BG)
        tk.Label(f, text="ESP 叠加层", bg=BG, fg=TEXT, font=(FONT, 13, "bold")).pack(anchor="w")
        tk.Label(f, text="读取当前感知到的相机与场景 Actor，把目标投影为屏幕标记；只读数据，不改游戏状态。",
                 bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(2, 8))
        card = tk.Frame(f, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x")
        tk.Checkbutton(card, text="启用 ESP 叠加层（游戏内按游戏全屏覆盖，鼠标穿透）",
                       variable=self.esp_enabled_var, command=self._esp_toggle,
                       bg=CARD, activebackground=CARD, font=(FONT, 10)).pack(anchor="w", padx=14, pady=(12, 6))
        row = tk.Frame(card, bg=CARD)
        row.pack(anchor="w", padx=14, pady=4)
        for label, var in (("敌人", self.esp_show_enemy), ("NPC", self.esp_show_npc),
                           ("任务/机关", self.esp_show_quest), ("物品/铃铛", self.esp_show_item),
                           ("小地图（雷达）", self.esp_show_radar)):
            tk.Checkbutton(row, text=label, variable=var, command=self._esp_redraw,
                           bg=CARD, activebackground=CARD, font=(FONT, 9)).pack(side="left", padx=(0, 12))
        row2 = tk.Frame(card, bg=CARD)
        row2.pack(anchor="w", padx=14, pady=(4, 12))
        tk.Label(row2, text="最大距离（米）", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(side="left")
        tk.Entry(row2, textvariable=self.esp_range_var, width=8, justify="right", relief="solid", bd=1).pack(side="left", padx=6)
        tk.Button(row2, text="立即扫描目标", command=self._esp_scan_now, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="left", padx=6)
        tk.Label(f, textvariable=self.esp_status_var, bg=BG, fg=MUTED, font=(FONT, 9),
                 wraplength=900, justify="left").pack(anchor="w", pady=8)
        tk.Label(f, text="说明：ESP 开启时通过 RPC 启动一个 16ms 的游戏内循环：缓存相关 Actor 引用，约每 4 秒重扫一次场景，位置/相机写入 esp3.json；\n"
                         "管理器以 16ms 读取并重绘。只更新已发现的 Actor；“立即扫描目标”让循环重新扫描场景。Monster→敌人，BP_NPC*→NPC，Flow/Quest→任务，Bell/Item/Pickup→物品。",
                 bg=BG, fg=MUTED, font=(FONT, 8), justify="left").pack(anchor="w")
        self.root.after(150, self._esp_tick)
        return f

    def _esp_toggle(self):
        if self.esp_enabled_var.get():
            self._esp_start()
        else:
            self._esp_stop()

    def _esp_rect(self):
        hwnd = find_game_window()
        user32 = ctypes.windll.user32
        if hwnd:
            r = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                w = r.right - r.left
                h = r.bottom - r.top
                if w > 200 and h > 200:
                    return r.left, r.top, w, h
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _esp_write_control(self, enabled):
        try:
            with open(os.path.join(self.runtime, "esp3_control.txt"), "w", encoding="ascii") as f:
                if enabled:
                    f.write("1 %d\n" % int(time.time()))
                else:
                    f.write("0 0\n")
        except OSError:
            pass

    def _esp_request_scan(self):
        try:
            with open(os.path.join(self.runtime, "esp3_rescan.txt"), "w", encoding="ascii") as f:
                f.write("1\n")
        except OSError:
            pass
        self._esp_write_control(True)

    def _esp_loop_started(self, res):
        if not res.get("ok"):
            self.esp_status_var.set("ESP 数据循环启动失败：" + str(res.get("error")))
        elif str(res.get("value")) == "already":
            self.esp_status_var.set("ESP 数据循环已在运行")
        else:
            self.esp_status_var.set("ESP 数据循环已启动")

    def _esp_load_data(self):
        self._esp_new_data = False
        path = os.path.join(self.runtime, "esp3.json")
        try:
            mt = os.path.getmtime(path)
        except OSError:
            return None
        if mt != getattr(self, "esp_data_mtime", 0.0):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                return getattr(self, "esp_data", None)
            if isinstance(data, dict):
                self.esp_data = data
                self.esp_data_mtime = mt
                self._esp_new_data = True
        return getattr(self, "esp_data", None)

    def _esp_start(self):
        if self.esp_win is not None:
            return
        left, top, w, h = self._esp_rect()
        self.esp_rect = (left, top, w, h)
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.geometry("%dx%d+%d+%d" % (w, h, left, top))
        win.configure(bg=ESP_BG)
        try:
            win.attributes("-topmost", True)
            win.attributes("-transparentcolor", ESP_BG)
        except tk.TclError:
            pass
        canvas = tk.Canvas(win, bg=ESP_BG, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        self.esp_win = win
        self.esp_canvas = canvas
        make_click_through(win)
        win.deiconify()
        win.update_idletasks()
        try:
            win.lift()
        except tk.TclError:
            pass
        self.esp_data = None
        self.esp_data_mtime = 0.0
        self.esp_last_heartbeat = time.time()
        self._esp_request_scan()
        self.esp_status_var.set("ESP 已开启，正在启动数据循环...")
        self._rpc_enqueue_eval(ESP_LOOP_CODE, self._esp_loop_started, 20.0)
        self.root.after(350, focus_game_window)

    def _esp_stop(self):
        self.esp_enabled_var.set(False)
        self._esp_write_control(False)
        if self.esp_win is not None:
            try:
                self.esp_win.destroy()
            except tk.TclError:
                pass
        self.esp_win = None
        self.esp_canvas = None
        self.esp_status_var.set("ESP 已关闭")

    def _esp_redraw(self):
        if self.esp_win is not None:
            self._esp_draw()

    def _esp_scan_now(self):
        if self.esp_win is None:
            self.esp_status_var.set("先勾选“启用 ESP 叠加层”，再扫描目标")
            return
        self._esp_request_scan()
        self.esp_status_var.set("已请求重新扫描场景 Actor...")

    def _esp_tick(self):
        try:
            if self.esp_win is not None and self.esp_win.winfo_exists():
                now = time.time()
                if now - self.esp_last_heartbeat >= 1.0:
                    self.esp_last_heartbeat = now
                    self._esp_write_control(True)
                data = self._esp_load_data()
                if data is not None and getattr(self, "_esp_new_data", False):
                    self._esp_draw()
            elif self.esp_win is not None:
                self.esp_win = None
                self.esp_canvas = None
        except Exception:
            pass
        try:
            if self.root.winfo_exists():
                self.root.after(16, self._esp_tick)
        except tk.TclError:
            pass

    def _esp_project(self, actor, cam, w, h):
        try:
            loc = cam["location"]
            rot = cam.get("rotation") or {}
            fov = float(cam.get("fov") or 75)
            yaw = math.radians(float(rot.get("yaw") or 0))
            pitch = math.radians(float(rot.get("pitch") or 0))
            fx = math.cos(pitch) * math.cos(yaw)
            fy = math.cos(pitch) * math.sin(yaw)
            fz = math.sin(pitch)
            rx, ry, rz = -math.sin(yaw), math.cos(yaw), 0.0
            ux = -math.sin(pitch) * math.cos(yaw)
            uy = -math.sin(pitch) * math.sin(yaw)
            uz = math.cos(pitch)
            dx = float(actor["x"]) - float(loc["x"])
            dy = float(actor["y"]) - float(loc["y"])
            dz = float(actor["z"]) - float(loc["z"])
            xc = dx * fx + dy * fy + dz * fz
            if xc <= 10.0:
                return None
            yc = dx * rx + dy * ry + dz * rz
            zc = dx * ux + dy * uy + dz * uz
            focal = (w / 2.0) / math.tan(math.radians(fov) / 2.0)
            sx = w / 2.0 + yc / xc * focal
            sy = h / 2.0 - zc / xc * focal
            return sx, sy, xc, focal
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            return None

    def _esp_draw(self):
        canvas = self.esp_canvas
        if canvas is None:
            return
        data = getattr(self, "esp_data", None) or {}
        cam = data.get("camera")
        if not isinstance(cam, dict) or not cam.get("location"):
            self.esp_status_var.set("ESP 已开启：等待 esp.json 数据...")
            return
        try:
            canvas.delete("all")
        except tk.TclError:
            return
        try:
            max_dist = float(self.esp_range_var.get()) * 100.0
        except (ValueError, AttributeError):
            max_dist = 15000.0
        _, _, w, h = self.esp_rect
        actors = data.get("actors") or []
        player = data.get("player") if isinstance(data.get("player"), dict) else None
        drawn = 0
        counts = {"enemy": 0, "npc": 0, "quest": 0, "item": 0}
        for a in actors:
            if drawn >= 300:
                break
            cls = str(a.get("class") or "")
            desc = a.get("desc") or ""
            if cls == "BP_Renewal_Hun_C":
                continue
            if ("Monster" in cls and not cls.startswith("BP_NPC") and "NPCMonster" not in cls):
                cat = "enemy"
            elif cls.startswith("BP_NPC") or "NPCMonster" in cls:
                cat = "npc"
            elif ("Flow" in cls or "Quest" in cls or "Interact" in cls):
                cat = "quest"
                if not desc:
                    continue
            elif any(k in cls for k in ("Pickup", "Item", "Bell", "Chest", "Flower")):
                cat = "item"
            else:
                continue
            var = {"enemy": self.esp_show_enemy, "npc": self.esp_show_npc,
                   "quest": self.esp_show_quest, "item": self.esp_show_item}.get(cat)
            if var is not None and not var.get():
                continue
            try:
                if player:
                    ddx = float(a["x"]) - float(player["x"])
                    ddy = float(a["y"]) - float(player["y"])
                    ddz = float(a["z"]) - float(player["z"])
                    dist = math.sqrt(ddx * ddx + ddy * ddy + ddz * ddz)
                else:
                    dist = float(a.get("distance") or 0)
            except (KeyError, TypeError, ValueError):
                continue
            if dist > max_dist:
                continue
            pr = self._esp_project(a, cam, w, h)
            if pr is None:
                continue
            sx, sy, xc, focal = pr
            if sx < -200 or sx > w + 200 or sy < -200 or sy > h + 200:
                continue
            color, label_color = COLORS[cat]
            short = cls.replace("BP_", "")
            if short.endswith("_C"):
                short = short[:-2]
            codex_names = getattr(self, "_esp_codex_names", None)
            if codex_names is None:
                codex_names = {}
                for it in getattr(self, "codex_data", []) or []:
                    k = it.get("key")
                    n = it.get("name")
                    if k and n:
                        codex_names[k] = n
                self._esp_codex_names = codex_names
            base_cls = cls[:-2] if cls.endswith("_C") else cls
            display_name = codex_names.get(base_cls) or short
            if cat == "enemy":
                box_h = max(18.0, min(180.0, 190.0 * focal / max(xc, 100.0)))
                box_w = box_h * 0.55
                canvas.create_rectangle(sx - box_w / 2, sy - box_h / 2, sx + box_w / 2, sy + box_h / 2,
                                        outline=color, width=2)
                hp = a.get("hp")
                hp_max = a.get("hp_max")
                if isinstance(hp, (int, float)) and isinstance(hp_max, (int, float)) and hp_max > 0:
                    bar_w = max(24.0, box_w)
                    y = sy - box_h / 2 - 8
                    canvas.create_rectangle(sx - bar_w / 2, y, sx + bar_w / 2, y + 4, outline=color)
                    frac = max(0.0, min(1.0, float(hp) / float(hp_max)))
                    canvas.create_rectangle(sx - bar_w / 2, y, sx - bar_w / 2 + bar_w * frac, y + 4,
                                            fill=color, outline=color)
                text = "%s  %.0fm" % (display_name, dist / 100.0)
                canvas.create_text(sx, sy - box_h / 2 - 16, text=text, fill=label_color,
                                   font=(FONT, 8), anchor="s")
            else:
                r = 5
                canvas.create_oval(sx - r, sy - r, sx + r, sy + r, outline=color, width=2)
                label = desc if desc else short
                if len(label) > 28:
                    label = label[:27] + "…"
                text = "%s  %.0fm" % (label, dist / 100.0)
                canvas.create_text(sx, sy - 10, text=text, fill=label_color, font=(FONT, 8), anchor="s")
            drawn += 1
            counts[cat] += 1
        if self.esp_show_radar.get():
            self._esp_draw_radar(canvas, w, h, cam, player, actors)
        self.esp_status_var.set("ESP 显示 %d 个目标（敌 %d / NPC %d / 任务 %d / 物品 %d）" % (
            drawn, counts["enemy"], counts["npc"], counts["quest"], counts["item"]))

    def _esp_draw_radar(self, canvas, w, h, cam, player, actors):
        if not isinstance(player, dict):
            return
        try:
            px, py = float(player["x"]), float(player["y"])
            yaw = math.radians(float((cam.get("rotation") or {}).get("yaw") or 0))
        except (KeyError, TypeError, ValueError):
            return
        cx, cy, radius = w - 180, 190, 130
        scale = radius / 10000.0  # 100m radius
        canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                           outline="#8fc7ff", width=2)
        canvas.create_line(cx - radius, cy, cx + radius, cy, fill="#45627f")
        canvas.create_line(cx, cy - radius, cx, cy + radius, fill="#45627f")
        canvas.create_text(cx, cy - radius - 16, text="小地图 100m", fill="#b9dcff", font=(FONT, 8))
        canvas.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill="#ffffff", outline="#ffffff")
        sin_y, cos_y = math.sin(yaw), math.cos(yaw)
        for a in actors:
            cls = str(a.get("class") or "")
            if cls == "BP_Renewal_Hun_C":
                continue
            if "Monster" in cls and not cls.startswith("BP_NPC") and "NPCMonster" not in cls:
                cat = "enemy"
            elif cls.startswith("BP_NPC") or "NPCMonster" in cls:
                cat = "npc"
            elif "Flow" in cls or "Quest" in cls or "Interact" in cls:
                cat = "quest"
            elif any(k in cls for k in ("Pickup", "Item", "Bell", "Chest", "Flower")):
                cat = "item"
            else:
                continue
            try:
                dx = float(a["x"]) - px
                dy = float(a["y"]) - py
            except (KeyError, TypeError, ValueError):
                continue
            fwd = dx * cos_y + dy * sin_y
            right = -dx * sin_y + dy * cos_y
            if fwd * fwd + right * right > 10000.0 * 10000.0:
                continue
            sx = cx + right * scale
            sy = cy - fwd * scale
            color = COLORS[cat][0]
            canvas.create_oval(sx - 3, sy - 3, sx + 3, sy + 3, fill=color, outline=color)
