-- PBZTrainer: 影之刃零 (Phantom Blade Zero) UE4SS Lua 修改模块
-- 安装: 复制整个 PBZTrainer 文件夹到 <游戏>\...\ue4ss\Mods\PBZTrainer\
-- 外部管理器 manager.py 通过 runtime/config.ini 下发开关, 本脚本写 runtime/status.txt 回传状态
-- 字段路径来自公开实测 (Steam build 26266538/26367565): pc.Pawn.AttributeSetBase.<Attr>.CurrentValue

local UEHelpers = require("UEHelpers")

local SCRIPT_DIR = string.match(debug.getinfo(1, "S").source, "^@?(.*)[\\/][^\\/]+$") or "."
local RUNTIME_DIR = SCRIPT_DIR .. "/../runtime"
local CONFIG_FILE = RUNTIME_DIR .. "/config.ini"
local STATUS_FILE = RUNTIME_DIR .. "/status.txt"

local TICK_MS = 100
local STATUS_EVERY = 2          -- 每 200ms 写一次状态
local SETTLE_MS = 1000          -- 新 Pawn 出现后等 1s 再写, 避开基础值/装备值切换

local function log(fmt, ...)
    print("[PBZTrainer] " .. string.format(fmt, ...) .. "\n")
end

local function safe(fn, ...)
    local ok, res = pcall(fn, ...)
    if ok then return res end
    return nil
end

local function isValid(o)
    return o ~= nil and safe(function() return o:IsValid() end) == true
end

local function clamp(v, lo, hi)
    if v < lo then return lo end
    if v > hi then return hi end
    return v
end

-- ---------- 配置 ----------
local cfg = {
    hp_lock = false, hp_value = -1,
    shachi_lock = false, shachi_value = -1,
    ultimate_lock = false, ultimate_value = -1,
    spirit_lock = false, spirit_value = -1,
    medicine_refill = false,
    attack_scale = 1.0,
    move_scale = 1.0,
    game_speed = 1.0,
}

local function readConfig()
    local f = io.open(CONFIG_FILE, "r")
    if not f then return end
    for line in f:lines() do
        local k, v = line:match("^%s*([%a_]+)%s*=%s*(%-?[%d%.]+)%s*$")
        if k then
            local n = tonumber(v)
            if k == "hp_lock" then cfg.hp_lock = (v == "1")
            elseif k == "hp_value" and n then cfg.hp_value = n
            elseif k == "shachi_lock" then cfg.shachi_lock = (v == "1")
            elseif k == "shachi_value" and n then cfg.shachi_value = n
            elseif k == "ultimate_lock" then cfg.ultimate_lock = (v == "1")
            elseif k == "ultimate_value" and n then cfg.ultimate_value = n
            elseif k == "spirit_lock" then cfg.spirit_lock = (v == "1")
            elseif k == "spirit_value" and n then cfg.spirit_value = n
            elseif k == "medicine_refill" then cfg.medicine_refill = (v == "1")
            elseif k == "attack_scale" and n then cfg.attack_scale = clamp(n, 0.1, 20)
            elseif k == "move_scale" and n then cfg.move_scale = clamp(n, 0.5, 5)
            elseif k == "game_speed" and n then cfg.game_speed = clamp(n, 0.1, 5)
            end
        end
    end
    f:close()
end

-- ---------- 状态回传 ----------
local function writeStatus(s)
    local lines = {}
    for k, v in pairs(s) do
        if type(v) == "number" then
            lines[#lines + 1] = string.format("%s=%.3f", k, v)
        end
    end
    table.sort(lines)
    local tmp = STATUS_FILE .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then return end
    f:write(table.concat(lines, "\n") .. "\n")
    f:close()
    os.remove(STATUS_FILE)
    os.rename(tmp, STATUS_FILE)
end

-- ---------- 取值 ----------
local function getPawn()
    local pc = UEHelpers.GetPlayerController()
    if not isValid(pc) then return nil end
    local pawn = safe(function() return pc.Pawn end)
    if not isValid(pawn) then return nil end
    return pawn
end

local deadTag = nil
local function isDead(pawn)
    deadTag = deadTag or FName("CharacterState.Dead")
    local asc = safe(function() return pawn.AbilitySystemComponent end)
    if not isValid(asc) then return false end
    local n = safe(function() return asc:GetGameplayTagCount({ TagName = deadTag }) end)
    return type(n) == "number" and n > 0
end

-- ---------- 四维锁定 ----------
local LOCK_ATTRS = {
    { key = "hp", attr = "Health", max = "Health_Max", onrep = "OnRep_Health" },
    { key = "shachi", attr = "Shachi", max = "Shachi_Max" },
    { key = "ultimate", attr = "UltimateCharge", max = "UltimateCharge_Max" },
    { key = "spirit", attr = "SpiritShadow", max = "SpiritShadow_Max" },
}

local function lockOne(pawn, it)
    if not cfg[it.key .. "_lock"] then return end
    local set = safe(function() return pawn.AttributeSetBase end)
    if not isValid(set) then return end
    local mx = safe(function() return set[it.max].CurrentValue end)
    if type(mx) ~= "number" or mx <= 0 then return end
    local a = safe(function() return set[it.attr] end)
    if a == nil then return end
    local cur = safe(function() return a.CurrentValue end)
    local oldBase = safe(function() return a.BaseValue end)
    if type(cur) ~= "number" then return end

    local want = cfg[it.key .. "_value"]
    local fixed = (want ~= nil and want >= 0)
    local target = fixed and math.min(want, mx) or mx
    local differs = cur < target - 0.001 or (fixed and cur > target + 0.001)
    if not differs then return end
    if it.key == "hp" and (cur <= 0 or isDead(pawn)) then return end

    pcall(function()
        a.BaseValue = target
        a.CurrentValue = target
        if it.onrep then
            set[it.onrep](set, { BaseValue = oldBase or cur, CurrentValue = cur })
        end
    end)
end

-- ---------- 药品回满 ----------
local backpack = nil
local function refillMedicine()
    if not isValid(backpack) then
        backpack = safe(function() return FindFirstOf("PBZBackPackSubsystem") end)
    end
    if not isValid(backpack) then
        backpack = nil
        return
    end
    local extra = safe(function() return backpack.MedicineExtraUsage end) or 0
    for _, slot in ipairs({ "TopMedicineID", "BottomMedicineID" }) do
        local id = safe(function() return backpack[slot]:ToString() end)
        if type(id) == "string" and id ~= "" and id ~= "None" then
            safe(function()
                backpack.MedicineInfos:ForEach(function(key, value)
                    if key:get():ToString() == id then
                        local info = value:get()
                        local mx = (info.MaxTime or 0) + extra
                        if mx > 0 and info.CurrentTime < mx then
                            info.CurrentTime = mx
                            info.DisplayTime = mx
                        end
                        return true
                    end
                end)
            end)
        end
    end
end

-- ---------- 攻击/移动倍率 ----------
local SCALE_GROUPS = {
    attack = { "Attack", "ShachiAttack" },
    move = { "JogSpeed", "SprintSpeed", "WalkSpeed", "CrouchSpeed" },
}
local scaled = {}
local currentPawnAddr = nil
local settleElapsed = 0

-- 以未被我们改过的 BaseValue 为基准缩放, 游戏自身升级/换装改的基础值自动成为新基准
local function scaleAttr(set, attr, mult)
    local a = safe(function() return set[attr] end)
    if a == nil then return end
    local base = safe(function() return a.BaseValue end)
    local cur = safe(function() return a.CurrentValue end)
    if type(base) ~= "number" or type(cur) ~= "number" then return end
    local st = scaled[attr]
    local orig = (st and math.abs(base - st.written) < 0.001) and st.orig or base
    local target = orig * mult
    if math.abs(mult - 1) < 0.0001 then
        if st and math.abs(base - st.written) < 0.001 then
            target = st.orig
        else
            scaled[attr] = nil
            return
        end
    end
    if math.abs(base - target) > 0.001 then
        local ok = pcall(function()
            a.BaseValue = target
            a.CurrentValue = base ~= 0 and cur * target / base or target
        end)
        if not ok then return end
    end
    if math.abs(mult - 1) < 0.0001 then
        scaled[attr] = nil
    else
        scaled[attr] = { orig = orig, written = target }
    end
end

-- ---------- 游戏速度 ----------
local statics = nil
local appliedSpeed = 1
local function applyGameSpeed(world)
    if not isValid(statics) then
        statics = safe(function() return UEHelpers.GetGameplayStatics() end)
    end
    if not isValid(statics) then return end
    local cur = safe(function() return statics:GetGlobalTimeDilation(world) end)
    if type(cur) ~= "number" then return end
    local want = cfg.game_speed
    if want ~= appliedSpeed then
        safe(function() statics:SetGlobalTimeDilation(world, want) end)
        appliedSpeed = want
    elseif want ~= 1 and math.abs(cur - 1) < 0.0001 then
        -- 游戏自己的慢动作结束后会重置为 1, 把我们的倍率补回去
        safe(function() statics:SetGlobalTimeDilation(world, want) end)
    end
end

-- ---------- 主循环 ----------
local tickCount = 0

local function tick()
    readConfig()
    tickCount = tickCount + 1

    local status = { valid = 0 }
    local pawn = getPawn()
    if isValid(pawn) then
        local addr = safe(function() return pawn:GetAddress() end)
        if addr ~= currentPawnAddr then
            currentPawnAddr = addr
            settleElapsed = 0
            scaled = {}
            appliedSpeed = 1
            backpack = nil
        end
        if settleElapsed < SETTLE_MS then
            settleElapsed = settleElapsed + TICK_MS
        end

        local set = safe(function() return pawn.AttributeSetBase end)
        if settleElapsed >= SETTLE_MS then
            for _, it in ipairs(LOCK_ATTRS) do
                lockOne(pawn, it)
            end
            if isValid(set) then
                for group, attrs in pairs(SCALE_GROUPS) do
                    local mult = cfg[group .. "_scale"]
                    for _, attr in ipairs(attrs) do
                        scaleAttr(set, attr, mult)
                    end
                end
            end
            if cfg.medicine_refill then refillMedicine() end
        end

        local world = safe(function() return pawn:GetWorld() end)
        if world ~= nil then applyGameSpeed(world) end

        status.valid = 1
        local function cur(attr)
            return safe(function() return pawn.AttributeSetBase[attr].CurrentValue end)
        end
        status.hp = cur("Health") or 0
        status.hp_max = cur("Health_Max") or 0
        status.shachi = cur("Shachi") or 0
        status.shachi_max = cur("Shachi_Max") or 0
        status.ultimate = cur("UltimateCharge") or 0
        status.ultimate_max = cur("UltimateCharge_Max") or 0
        status.spirit = cur("SpiritShadow") or 0
        status.spirit_max = cur("SpiritShadow_Max") or 0
    end

    if tickCount % STATUS_EVERY == 0 then
        writeStatus(status)
    end
end

LoopInGameThreadWithDelay(TICK_MS, function()
    local ok, err = pcall(tick)
    if not ok then log("tick error: %s", tostring(err)) end
end)

log("loaded, runtime=%s", RUNTIME_DIR)
