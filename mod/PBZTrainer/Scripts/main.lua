-- PBZSuite: the in-game half of the PBZ mod suite. See docs/adr/0001-architecture.md.
-- Telemetry snapshots to runtime/telemetry-<session>.jsonl and config.json polling (T4a); telemetry is read-only.
-- T8 value lock: holds Health / Shachi / UltimateCharge / SpiritShadow at their max or at a fixed value chosen in
-- the manager ("数值修改" page), while the manager turns it on.
-- Boss telemetry: the HUD's boss health bar (WB_BossHPBar_C) with the boss's name and health, for the condition
-- player's boss triggers.
-- T5a items: on request writes runtime/inventory.json (money and every inventory entry) and applies amount edits
-- for money and upgrade/progression materials through the game's own functions.
-- T5b auto deflect / dodge: watches incoming attack frames on the player's DeflectComponent and, a moment before each
-- hit, asks the manager (runtime/parry-cmd.txt) to press the real deflect or dodge key (IsDodge frames get a dodge).
-- Injected Enhanced Input and direct ability activation were tried first and do nothing in this game (evidence/t5b).
-- 2.0.0 player tools: game speed, move speed, damage dealt / taken, unlimited medicine, fly, teleport, XP / level.
-- 2.0.0 scene repair: lists nearby mechanisms and can dissolve / hide / restore one, for saves stuck behind one-time
-- scene mechanisms (changes are not saved by the game).
-- Writing is refused unless the manager has set compatible=true for this game build.

local UEHelpers = require("UEHelpers")

local SUITE_VERSION = "2.4.0"
local SCHEMA_VERSION = 1
local GAME_BUILD = "26367565"
local SAMPLE_MS = 200
local CONFIG_POLL_MS = 400
local ROTATE_BYTES = 8 * 1024 * 1024
local SCRIPT_DIR = string.match(debug.getinfo(1, "S").source, "^@?(.*)[\\/][^\\/]+$") or "."
local RUNTIME_DIR = SCRIPT_DIR .. "/../runtime"
local CONFIG_FILE = RUNTIME_DIR .. "/config.json"
local INVENTORY_FILE = RUNTIME_DIR .. "/inventory.json"
local PARRY_CMD_FILE = RUNTIME_DIR .. "/parry-cmd.txt"

local function log(fmt, ...) print("[PBZTrainer] " .. string.format(fmt, ...) .. "\n") end

local function safe(fn, ...)
    local ok, res = pcall(fn, ...)
    if ok then return res end
    return nil
end

local function isValid(obj) return obj ~= nil and safe(function() return obj:IsValid() end) == true end

-- ---------- JSON ----------
local NULL = setmetatable({}, { __tostring = function() return "null" end })

local function encodeString(s)
    return '"' .. s:gsub('[%c"\\]', function(c)
        if c == '"' then return '\\"' elseif c == "\\" then return "\\\\"
        elseif c == "\n" then return "\\n" elseif c == "\r" then return "\\r" elseif c == "\t" then return "\\t" end
        return string.format("\\u%04x", c:byte())
    end) .. '"'
end

local encode
encode = function(v)
    local t = type(v)
    if v == nil or v == NULL then return "null"
    elseif t == "boolean" then return v and "true" or "false"
    elseif t == "number" then
        if v ~= v or v == math.huge or v == -math.huge then return "null" end
        if math.type(v) == "integer" then return tostring(v) end
        return (string.format("%.4f", v):gsub("0+$", ""):gsub("%.$", ""))
    elseif t == "string" then return encodeString(v)
    elseif t == "table" then
        -- Empty tables are only used for lists (errors), so they encode as [].
        if #v > 0 or next(v) == nil then
            local parts = {}
            for i = 1, #v do parts[i] = encode(v[i]) end
            return "[" .. table.concat(parts, ",") .. "]"
        end
        local keys = {}
        for k in pairs(v) do table.insert(keys, k) end
        table.sort(keys)
        local parts = {}
        for _, k in ipairs(keys) do table.insert(parts, encodeString(tostring(k)) .. ":" .. encode(v[k])) end
        return "{" .. table.concat(parts, ",") .. "}"
    end
    return "null"
end

-- Minimal decoder for config.json written by the manager. Returns nil, err on malformed input.
local function decode(text)
    local pos = 1
    local function skip() pos = text:find("[^ \t\r\n]", pos) or (#text + 1) end
    local value
    local function err(msg) error(string.format("json %s at %d", msg, pos), 0) end
    local function str()
        local out, i = {}, pos + 1
        while true do
            local c = text:sub(i, i)
            if c == "" then err("unterminated string") end
            if c == '"' then pos = i + 1 return table.concat(out) end
            if c == "\\" then
                local n = text:sub(i + 1, i + 1)
                local map = { ['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b", f = "\f", n = "\n", r = "\r", t = "\t" }
                if map[n] then table.insert(out, map[n]) i = i + 2
                elseif n == "u" then
                    table.insert(out, utf8.char(tonumber(text:sub(i + 2, i + 5), 16) or 63)) i = i + 6
                else err("bad escape") end
            else table.insert(out, c) i = i + 1 end
        end
    end
    value = function()
        skip()
        local c = text:sub(pos, pos)
        if c == "{" then
            local obj = {}
            pos = pos + 1 skip()
            if text:sub(pos, pos) == "}" then pos = pos + 1 return obj end
            while true do
                skip()
                if text:sub(pos, pos) ~= '"' then err("expected key") end
                local k = str() skip()
                if text:sub(pos, pos) ~= ":" then err("expected colon") end
                pos = pos + 1
                obj[k] = value() skip()
                local d = text:sub(pos, pos) pos = pos + 1
                if d == "}" then return obj elseif d ~= "," then err("expected comma") end
            end
        elseif c == "[" then
            local arr = {}
            pos = pos + 1 skip()
            if text:sub(pos, pos) == "]" then pos = pos + 1 return arr end
            while true do
                table.insert(arr, value()) skip()
                local d = text:sub(pos, pos) pos = pos + 1
                if d == "]" then return arr elseif d ~= "," then err("expected comma") end
            end
        elseif c == '"' then return str()
        elseif text:sub(pos, pos + 3) == "true" then pos = pos + 4 return true
        elseif text:sub(pos, pos + 4) == "false" then pos = pos + 5 return false
        elseif text:sub(pos, pos + 3) == "null" then pos = pos + 4 return NULL
        else
            local num = text:match("^-?%d+%.?%d*[eE]?[-+]?%d*", pos)
            if not num or num == "" then err("unexpected token") end
            pos = pos + #num
            return tonumber(num)
        end
    end
    local ok, res = pcall(function() local v = value() skip() if pos <= #text then err("trailing data") end return v end)
    if ok then return res end
    return nil, res
end

-- ---------- config ----------
-- Everything starts off; the manager turns modules on. `compatible` is set by the manager after it checks
-- the game build and EXE hash; write-capable modules must refuse to run without it.
-- value: -1 = refill to max, otherwise hold this number (capped at the max).
local LOCK_OFF = { enabled = false, health = false, shachi = false, ultimate = false, spirit = false,
    value = { health = -1, shachi = -1, ultimate = -1, spirit = -1 } }
local config = { revision = 0, compatible = false, modules = { parry = false, items = false }, lock = LOCK_OFF,
    attrLocks = {}, discoverRequest = 0, actorRequest = 0,
    inventoryRequest = 0, itemOps = {}, sceneRequest = 0, sceneOps = {},
    cheats = { gameSpeed = 1, move = 1, damage = 1, taken = 1, medicine = false, fly = false }, playerOps = {},
    parry = { deflect = true, dodge = true, leadMs = 120, actions = {} } }
local lastConfigText = nil

local function pollConfig()
    local f = io.open(CONFIG_FILE, "rb")
    if not f then return end
    local text = f:read("a")
    f:close()
    if text == lastConfigText then return end
    lastConfigText = text
    local parsed, err = decode(text)
    if type(parsed) ~= "table" or type(parsed.revision) ~= "number" then
        log("config rejected: %s", tostring(err or "missing revision"))
        return
    end
    local modules = type(parsed.modules) == "table" and parsed.modules or {}
    config = {
        revision = parsed.revision,
        compatible = parsed.compatible == true,
        modules = { parry = modules.parry == true, items = modules.items == true },
        lock = LOCK_OFF,
        attrLocks = {},
        discoverRequest = type(parsed.discoverRequest) == "number" and parsed.discoverRequest or 0,
        actorRequest = type(parsed.actorRequest) == "number" and parsed.actorRequest or 0,
        inventoryRequest = type(parsed.inventoryRequest) == "number" and parsed.inventoryRequest or 0,
        itemOps = {},
        sceneRequest = type(parsed.sceneRequest) == "number" and parsed.sceneRequest or 0,
        sceneOps = {},
        cheats = { gameSpeed = 1, move = 1, damage = 1, taken = 1, medicine = false, fly = false },
        playerOps = {},
        parry = { deflect = true, dodge = true, leadMs = 120, actions = {} },
    }
    if type(parsed.parry) == "table" then
        local pr = parsed.parry
        local actions = {}
        if type(pr.actions) == "table" then
            for k, v in pairs(pr.actions) do
                if v == "deflect" or v == "hold" or v == "dodge" or v == "none" then actions[tostring(k)] = v end
            end
        end
        config.parry = { deflect = pr.deflect ~= false, dodge = pr.dodge ~= false,
            leadMs = type(pr.leadMs) == "number" and math.max(0, math.min(300, pr.leadMs)) or 120, actions = actions }
    end
    -- Item edits: { seq, kind = "item" | "money", id, target }. Applied once each, in seq order.
    if type(parsed.itemOps) == "table" then
        for _, op in ipairs(parsed.itemOps) do
            if type(op) == "table" and type(op.seq) == "number" and type(op.target) == "number" then
                table.insert(config.itemOps, { seq = op.seq, kind = op.kind, id = op.id, target = op.target })
            end
        end
        table.sort(config.itemOps, function(a, b) return a.seq < b.seq end)
    end
    -- Player tools: neutral values mean off. Ranges are clamped here as well as in the manager.
    if type(parsed.cheats) == "table" then
        local c = parsed.cheats
        local function clamp(v, lo, hi, d) if type(v) ~= "number" then return d end return math.max(lo, math.min(hi, v)) end
        config.cheats = { gameSpeed = clamp(c.gameSpeed, 0.1, 5, 1), move = clamp(c.moveSpeed, 0.5, 5, 1),
            damage = clamp(c.damage, 0.1, 100, 1), taken = clamp(c.taken, 0, 5, 1),
            medicine = c.medicine == true, fly = c.fly == true }
    end
    -- Player ops: { seq, kind = "teleport" | "nudge" | "xp" | "level", x, y, z, value }. Applied once each, in seq order.
    if type(parsed.playerOps) == "table" then
        for _, op in ipairs(parsed.playerOps) do
            if type(op) == "table" and type(op.seq) == "number" and type(op.kind) == "string" then
                table.insert(config.playerOps, { seq = op.seq, kind = op.kind, x = op.x, y = op.y, z = op.z, value = op.value })
            end
        end
        table.sort(config.playerOps, function(a, b) return a.seq < b.seq end)
    end
    -- Scene repair: { seq, kind, path }. Applied once each, in seq order.
    if type(parsed.sceneOps) == "table" then
        for _, op in ipairs(parsed.sceneOps) do
            if type(op) == "table" and type(op.seq) == "number" and type(op.path) == "string" and type(op.kind) == "string" then
                table.insert(config.sceneOps, { seq = op.seq, kind = op.kind, path = op.path })
            end
        end
        table.sort(config.sceneOps, function(a, b) return a.seq < b.seq end)
    end
    if type(parsed.lock) == "table" then
        local l = parsed.lock
        local function num(v) if type(v) == "number" then return v end return -1 end
        config.lock = { enabled = l.enabled == true, health = l.health == true, shachi = l.shachi == true,
            ultimate = l.ultimate == true, spirit = l.spirit == true,
            value = { health = num(l.healthValue), shachi = num(l.shachiValue), ultimate = num(l.ultimateValue), spirit = num(l.spiritValue) } }
    end
    -- Extended attribute locks: { key = { enabled = bool, value = number } }, -1 means lock to max.
    if type(parsed.attrLocks) == "table" then
        for k, v in pairs(parsed.attrLocks) do
            if type(k) == "string" and type(v) == "table" then
                config.attrLocks[k] = { enabled = v.enabled == true,
                    value = type(v.value) == "number" and v.value or -1 }
            end
        end
    end
    local l = config.lock
    local function item(k) return l[k] and (l.value[k] < 0 and "max" or tostring(l.value[k])) or "off" end
    log("config revision %d applied (compatible=%s, lock=%s hp=%s shachi=%s ult=%s spirit=%s)", config.revision,
        tostring(config.compatible), tostring(l.enabled), item("health"), item("shachi"), item("ultimate"), item("spirit"))
end

-- ---------- telemetry output ----------
math.randomseed(os.time())
local sessionId = string.format("%08x%04x", os.time(), math.random(0, 0xffff))
local sequence = 0
local out, outBytes, outPart = nil, 0, 0
local lastOpenFailure = -math.huge

local function openOutput()
    if os.clock() - lastOpenFailure < 5 then return false end
    local path = string.format("%s/telemetry-%s-%d.jsonl", RUNTIME_DIR, sessionId, outPart)
    out = io.open(path, "ab")
    if not out then
        lastOpenFailure = os.clock()
        log("cannot open %s", path)
        return false
    end
    outBytes = out:seek("end") or 0
    log("telemetry -> %s", path)
    return true
end

local function writeLine(record)
    if not out and not openOutput() then return end
    local line = encode(record) .. "\n"
    local ok = out:write(line)
    if not ok then
        out:close() out = nil
        lastOpenFailure = os.clock()
        return
    end
    out:flush()
    outBytes = outBytes + #line
    if outBytes >= ROTATE_BYTES then
        out:close() out = nil
        outPart = outPart + 1
    end
end

-- ---------- sampling ----------
local backpack = nil
local lastPawnAddr = nil
local lockActive = false -- set each tick by the lock module below; reported in telemetry
local parryActive = false -- set each tick by the auto deflect module below; reported in telemetry
local parry = { pawnAddr = nil, comp = nil, handled = {}, pending = {}, lastPress = -1,
    deflects = 0, dodges = 0, hitsTaken = 0, cleanHits = 0 }
local playerGeneration = 0
local tagNames = {}

local function tagCount(asc, tag)
    tagNames[tag] = tagNames[tag] or FName(tag)
    local n = safe(function() return asc:GetGameplayTagCount({ TagName = tagNames[tag] }) end)
    if type(n) == "number" then return n end
    return nil
end

local function readHealth(pawn)
    local cur = safe(function() return pawn.AttributeSetBase.Health.CurrentValue end)
    local max = safe(function() return pawn.AttributeSetBase.Health_Max.CurrentValue end)
    if type(cur) == "number" and type(max) == "number" and max > 0 then
        return { current = cur, max = max, valid = true }
    end
    return { current = NULL, max = NULL, valid = false }
end

-- Shachi / UltimateCharge / SpiritShadow with their max, for the manager's value page. Same shape as health.
local function readAttrPair(pawn, attr, maxAttr)
    local cur = safe(function() return pawn.AttributeSetBase[attr].CurrentValue end)
    local max = safe(function() return pawn.AttributeSetBase[maxAttr].CurrentValue end)
    if type(cur) == "number" and type(max) == "number" then
        return { current = cur, max = max, valid = true }
    end
    return { current = NULL, max = NULL, valid = false }
end

local function readCombat(pawn)
    local asc = safe(function() return pawn.AbilitySystemComponent end)
    if not isValid(asc) then return { inCombat = NULL, dead = NULL, valid = false } end
    local inCombat = tagCount(asc, "CharacterState.InCombat")
    local dead = tagCount(asc, "CharacterState.Dead")
    if inCombat == nil or dead == nil then return { inCombat = NULL, dead = NULL, valid = false } end
    return { inCombat = inCombat, dead = dead, valid = true }
end

-- Rule 3b: an empty slot (None) counts 0; an id missing from MedicineInfos makes the flask state unknown.
local function readSlot(bp, slotProp)
    local id = safe(function() return bp[slotProp]:ToString() end)
    if type(id) ~= "string" then return { id = NULL, count = NULL, valid = false } end
    if id == "None" or id == "" then return { id = "None", count = 0, valid = true } end
    local count
    safe(function()
        bp.MedicineInfos:ForEach(function(key, value)
            if key:get():ToString() == id then
                count = value:get().CurrentTime
                return true
            end
        end)
    end)
    if type(count) ~= "number" then return { id = id, count = NULL, valid = false } end
    return { id = id, count = count, valid = true }
end

local function readFlask()
    if not isValid(backpack) then backpack = safe(function() return FindFirstOf("PBZBackPackSubsystem") end) end
    if not isValid(backpack) then
        backpack = nil
        return { top = NULL, bottom = NULL, total = NULL, valid = false }
    end
    local top = readSlot(backpack, "TopMedicineID")
    local bottom = readSlot(backpack, "BottomMedicineID")
    local valid = top.valid and bottom.valid
    return { top = top, bottom = bottom, total = valid and (top.count + bottom.count) or NULL, valid = valid }
end

-- ---------- boss (HUD health bar) ----------
-- Probe 2026-11-04 (evidence/boss/round3): the boss bar is a WB_BossHPBar_C widget inside the HUD layout's widget
-- tree; its Character is the boss and BossName its display name. UPBZHUDLayout.RegisterBossHandles stays empty, so
-- it is not used. A visible bar with a valid Character = a boss fight.
local bossBar, barLookupAt = nil, -10
local lastBossKey, lastBossActive = nil, false

local function findBar()
    if isValid(bossBar) then return bossBar end
    -- One FindFirstOf at most every 2 s, never a FindAllOf (see crash notes in HANDOFF).
    if os.clock() - barLookupAt < 2 then return nil end
    barLookupAt = os.clock()
    local w = safe(function() return FindFirstOf("WB_BossHPBar_C") end)
    local name = w and safe(function() return w:GetFullName() end) or ""
    if isValid(w) and not string.find(name, "Default__", 1, true) then bossBar = w end
    return isValid(bossBar) and bossBar or nil
end

local function readBoss()
    local bar = findBar()
    if not bar then return { active = false, count = 0, valid = false } end
    local visible = safe(function() return bar:IsVisible() end) == true
    local ch = safe(function() return bar.Character end)
    if not visible or not isValid(ch) then
        if lastBossActive then log("boss bar hidden") end
        lastBossActive, lastBossKey = false, nil
        return { active = false, count = 0, valid = true }
    end
    local cur = safe(function() return ch.AttributeSetBase.Health.CurrentValue end)
    local max = safe(function() return ch.AttributeSetBase.Health_Max.CurrentValue end)
    local key = safe(function() return ch:GetAddress() end)
    local name = safe(function() return bar.BossName:GetText():ToString() end)
    if not name or name == "" then name = safe(function() return ch:GetClass():GetFName():ToString() end) end
    if key ~= lastBossKey then
        lastBossKey = key
        log("boss bar: %s (%s) hp %s/%s", tostring(name), safe(function() return ch:GetClass():GetFName():ToString() end) or "?",
            tostring(cur), tostring(max))
    end
    lastBossActive = true
    return { active = true, count = 1, id = tostring(key), name = name or NULL,
        current = type(cur) == "number" and cur or NULL, max = type(max) == "number" and max or NULL,
        valid = type(cur) == "number" and type(max) == "number" and max > 0 }
end

-- Filled by playerTick (player tools section) and sent with every telemetry record.
local playerState = { valid = false, results = {} }

-- ---------- extended attributes ----------
local ATTR_SPECS = {
    hp = { attr = "Health", max = "Health_Max", hasMax = true, onrep = "OnRep_Health" },
    hpMax = { attr = "Health_Max" },
    attack = { attr = "Attack" },
    shachi = { attr = "Shachi", max = "Shachi_Max", hasMax = true },
    shachiMax = { attr = "Shachi_Max" },
    armorBreak = { attr = nil },
    shachiRecovery = { attr = nil },
    dark = { attr = "UltimateCharge", max = "UltimateCharge_Max", hasMax = true },
    darkMax = { attr = "UltimateCharge_Max" },
    walk = { attr = "WalkSpeed" },
    jog = { attr = "JogSpeed" },
    sprint = { attr = "SprintSpeed" },
    crouch = { attr = "CrouchSpeed" },
    spirit = { attr = "SpiritShadow", max = "SpiritShadow_Max", hasMax = true },
}
local ATTR_KEYS = {}
for k in pairs(ATTR_SPECS) do ATTR_KEYS[k] = true end

local resolvedAttrs = nil
local function collectPropertyNames(cls)
    local names = {}
    local c = cls
    local guard = 0
    while c ~= nil and guard < 32 do
        guard = guard + 1
        local ok = pcall(function()
            c:ForEachProperty(function(prop)
                local n = safe(function() return prop:GetFName():ToString() end)
                if n and n ~= "" and n ~= "None" then names[n] = true end
            end)
        end)
        if not ok then break end
        c = safe(function() return c:GetSuperStruct() end)
        if c == nil then break end
        if safe(function() return c:IsValid() end) ~= true then break end
    end
    return names
end

local function resolveAttrs()
    if resolvedAttrs then return resolvedAttrs end
    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    local set = isValid(pawn) and safe(function() return pawn.AttributeSetBase end) or nil
    if not isValid(set) then return nil end
    local cls = safe(function() return set:GetClass() end)
    local names = collectPropertyNames(cls)
    local list = {}
    for n in pairs(names) do list[#list + 1] = n end
    table.sort(list)
    local R = {}
    for k, spec in pairs(ATTR_SPECS) do R[k] = spec.attr end
    for _, n in ipairs(list) do
        local ln = n:lower()
        if not R.shachiRecovery and ln:find("shachi", 1, true)
            and (ln:find("recover", 1, true) or ln:find("regen", 1, true)
                or ln:find("restore", 1, true) or ln:find("gain", 1, true)) then
            R.shachiRecovery = n
        end
    end
    resolvedAttrs = R
    local out = {}
    for _, n in ipairs(list) do
        local cur = safe(function() return set[n].CurrentValue end)
        local base = safe(function() return set[n].BaseValue end)
        if cur ~= nil or base ~= nil then
            out[#out + 1] = string.format("%s | Base=%s | Current=%s", n, tostring(base), tostring(cur))
        end
    end
    local f = io.open(RUNTIME_DIR .. "/attrs.txt", "wb")
    if f then f:write(table.concat(out, "\n") .. "\n") f:close() end
    log("attrs: armorBreak=%s shachiRecovery=%s", tostring(R.armorBreak), tostring(R.shachiRecovery))
    return R
end

local function readLogicalAttrs(pawn)
    local set = isValid(pawn) and safe(function() return pawn.AttributeSetBase end) or nil
    if not isValid(set) then return NULL end
    local R = resolveAttrs()
    if not R then return NULL end
    local out = {}
    for k, spec in pairs(ATTR_SPECS) do
        local name = R[k]
        if name then
            local cur = safe(function() return set[name].CurrentValue end)
            if cur == nil then cur = safe(function() return set[name] end) end
            if type(cur) == "number" then
                local mx = spec.hasMax and spec.max and safe(function() return set[spec.max].CurrentValue end) or nil
                out[k] = { current = cur, max = type(mx) == "number" and mx or NULL }
            end
        end
    end
    return out
end

local function sample()
    local record = {
        schemaVersion = SCHEMA_VERSION,
        suiteVersion = SUITE_VERSION,
        sessionId = sessionId,
        gameBuild = GAME_BUILD,
        configRevision = config.revision,
        modules = { telemetry = true, parry = parryActive, items = config.modules.items, lock = lockActive },
        parry = { deflects = parry.deflects, dodges = parry.dodges, hitsTaken = parry.hitsTaken, clean = parry.cleanHits },
        errors = {},
    }
    sequence = sequence + 1
    record.sequence = sequence
    record.monotonicMs = math.floor(os.clock() * 1000)
    record.wallTime = os.time()

    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    if not isValid(pawn) then
        record.lifecycle = "noPlayer"
        record.playerGeneration = playerGeneration
        record.health = { current = NULL, max = NULL, valid = false }
        record.combat = { inCombat = NULL, dead = NULL, valid = false }
        record.flask = { top = NULL, bottom = NULL, total = NULL, valid = false }
        return record
    end
    local addr = safe(function() return pawn:GetAddress() end)
    if addr ~= lastPawnAddr then
        lastPawnAddr = addr
        playerGeneration = playerGeneration + 1
    end
    record.lifecycle = "playing"
    record.playerGeneration = playerGeneration
    record.health = readHealth(pawn)
    local bok, boss = pcall(readBoss)
    record.boss = bok and boss or { active = false, count = 0, valid = false }
    record.values = {
        shachi = readAttrPair(pawn, "Shachi", "Shachi_Max"),
        ultimate = readAttrPair(pawn, "UltimateCharge", "UltimateCharge_Max"),
        spirit = readAttrPair(pawn, "SpiritShadow", "SpiritShadow_Max"),
    }
    record.money = safe(function() return pawn.ConsciousnessDust end) or NULL
    record.attrs = readLogicalAttrs(pawn)
    record.combat = readCombat(pawn)
    record.flask = readFlask()
    record.player = playerState
    local cam = safe(function() return pc.PlayerCameraManager end)
    if isValid(cam) then
        local cl = safe(function() return cam:GetCameraLocation() end)
        local cr = safe(function() return cam:GetCameraRotation() end)
        local fw = safe(function() return cam:GetFOVAngle() end)
        if cl then
            record.camera = {
                location = { x = cl.X, y = cl.Y, z = cl.Z },
                rotation = cr and { pitch = cr.Pitch, yaw = cr.Yaw, roll = cr.Roll } or NULL,
                fov = type(fw) == "number" and fw or NULL,
            }
        end
    end
    return record
end

-- ---------- lock (T8) ----------
-- Probe result (docs/worklog/2026-11-04-t8-lock-probe-claude.md): writing BaseValue and CurrentValue sticks for all
-- four; Health also needs OnRep_Health(old) so GAS broadcasts the change and the health bar refreshes.
local LOCK_ITEMS = {
    { key = "health", attr = "Health", max = "Health_Max", onrep = "OnRep_Health" },
    { key = "shachi", attr = "Shachi", max = "Shachi_Max" },
    { key = "ultimate", attr = "UltimateCharge", max = "UltimateCharge_Max" },
    { key = "spirit", attr = "SpiritShadow", max = "SpiritShadow_Max" },
}
-- After a new Pawn appears its first samples carry base values (850 / 977.5); wait before writing.
local LOCK_SETTLE_MS = 1000
local lockPawnAddr, lockSettleMs, lockErrors = nil, 0, 0

local function lockWanted()
    local l = config.lock
    return config.compatible and l.enabled and (l.health or l.shachi or l.ultimate or l.spirit)
end

local function readValue(set, name)
    local a = safe(function() return set[name] end)
    if a == nil then return nil, nil end
    return safe(function() return a.BaseValue end), safe(function() return a.CurrentValue end)
end

local function lockTick()
    if not lockWanted() then return end
    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    if not isValid(pawn) then lockPawnAddr = nil return end
    local addr = safe(function() return pawn:GetAddress() end)
    if addr ~= lockPawnAddr then
        lockPawnAddr = addr
        lockSettleMs = 0
    end
    if lockSettleMs < LOCK_SETTLE_MS then
        lockSettleMs = lockSettleMs + SAMPLE_MS
        return
    end
    local set = safe(function() return pawn.AttributeSetBase end)
    if not isValid(set) then return end
    local asc = safe(function() return pawn.AbilitySystemComponent end)
    for _, it in ipairs(LOCK_ITEMS) do
        if config.lock[it.key] then
            local oldBase, cur = readValue(set, it.attr)
            local _, max = readValue(set, it.max)
            local target = config.lock.value[it.key]
            if max and (target < 0 or target > max) then target = max end
            -- Full mode only tops up; fixed mode also pulls a higher value back down.
            local differs = cur and max and max > 0 and (cur < target - 0.001 or (config.lock.value[it.key] >= 0 and cur > target + 0.001))
            if differs then
                -- Never pull a dead or dying character back: death flow must run as the game intends.
                local dead = it.key == "health" and (cur <= 0 or (tagCount(asc, "CharacterState.Dead") or 0) > 0)
                if not dead then
                    local ok, err = pcall(function()
                        local a = set[it.attr]
                        a.BaseValue = target
                        a.CurrentValue = target
                        if it.onrep then set[it.onrep](set, { BaseValue = oldBase or cur, CurrentValue = cur }) end
                    end)
                    if not ok and lockErrors < 20 then
                        lockErrors = lockErrors + 1
                        log("lock %s error: %s", it.key, tostring(err))
                    end
                end
            end
        end
    end
end

-- ---------- extended attribute locks ----------
local alPawnAddr, alSettleMs, alErrors = nil, 0, 0

local function attrLockWanted()
    if not config.compatible then return false end
    for k, v in pairs(config.attrLocks) do
        if ATTR_KEYS[k] and v.enabled then return true end
    end
    return false
end

local function attrLockTick()
    if not attrLockWanted() then return end
    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    if not isValid(pawn) then alPawnAddr = nil return end
    local addr = safe(function() return pawn:GetAddress() end)
    if addr ~= alPawnAddr then alPawnAddr = addr alSettleMs = 0 end
    if alSettleMs < LOCK_SETTLE_MS then alSettleMs = alSettleMs + SAMPLE_MS return end
    local set = safe(function() return pawn.AttributeSetBase end)
    if not isValid(set) then return end
    local R = resolveAttrs()
    if not R then return end
    local asc = safe(function() return pawn.AbilitySystemComponent end)
    for key, st in pairs(config.attrLocks) do
        local spec = ATTR_SPECS[key]
        local name = spec and R[key]
        if st.enabled and name then
            local a = safe(function() return set[name] end)
            local cur = a and safe(function() return a.CurrentValue end)
            local base = a and safe(function() return a.BaseValue end)
            local mx = spec.hasMax and spec.max and safe(function() return set[spec.max].CurrentValue end) or nil
            if type(cur) == "number" then
                local target = st.value
                if target < 0 then target = mx end
                if type(target) == "number" and target >= 0 then
                    if spec.hasMax and type(mx) == "number" then target = math.min(target, mx) end
                    local dead = key == "hp" and (cur <= 0 or (tagCount(asc, "CharacterState.Dead") or 0) > 0)
                    if not dead and math.abs(cur - target) > 0.001 then
                        local ok, err = pcall(function()
                            a.BaseValue = target
                            a.CurrentValue = target
                            if spec.onrep then
                                set[spec.onrep](set, { BaseValue = base or cur, CurrentValue = cur })
                            end
                        end)
                        if not ok and alErrors < 20 then
                            alErrors = alErrors + 1
                            log("attr lock %s error: %s", key, tostring(err))
                        end
                    end
                end
            end
        end
    end
end

-- ---------- items (T5a) ----------
-- Survey 2026-11-04 (evidence/t5a): ItemDataStruct.MaterialType 1-7 are upgrade / snap-soul / progression materials.
-- Only those and money are editable; story items, treasures, pages, flowers and the rest are listed read-only.
local ITEM_MAX, MONEY_MAX = 999999, 99999999
local lastInventoryRequest, lastOpSeq, inventorySeq = nil, nil, 0
local opResults = {}

local function text(v)
    if v == nil then return nil end
    local s = safe(function() return v:ToString() end)
    if type(s) == "string" and s ~= "" then return s end
    return nil
end

local function itemEntry(id, info)
    local d = safe(function() return info.ItemDataStruct end)
    local material = safe(function() return d.MaterialType end)
    local name = safe(function() return text(d.ItemName.ValueCache) end) or safe(function() return text(d.ItemName.Key) end)
    return {
        id = id,
        name = name or NULL,
        amount = safe(function() return info.CurrentAmount end) or NULL,
        hasMax = safe(function() return info.HasMaxAmount end) or NULL,
        type = safe(function() return d.ItemType end) or NULL,
        detail = safe(function() return d.ItemDetailType end) or NULL,
        material = material or NULL,
        editable = type(safe(function() return info.CurrentAmount end)) == "number",
    }
end

-- Calls fn(idString, keyFName, info) for each inventory entry; stops when fn returns true.
local function eachItem(bp, fn)
    bp.Inventories:ForEach(function(key, value)
        local k = key:get()
        local id = safe(function() return k:ToString() end)
        if id then return fn(id, k, value:get()) end
    end)
end

local function playerPawn()
    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    if isValid(pawn) then return pawn end
    return nil
end

local function money(pawn) return safe(function() return pawn.ConsciousnessDust end) end

local function writeInventory(reason)
    local pawn = playerPawn()
    local bp = safe(function() return FindFirstOf("PBZBackPackSubsystem") end)
    local items = {}
    if isValid(bp) then
        local ok, err = pcall(eachItem, bp, function(id, _, info) table.insert(items, itemEntry(id, info)) end)
        if not ok then log("inventory read error: %s", tostring(err)) end
    end
    inventorySeq = inventorySeq + 1
    local record = {
        seq = inventorySeq, sessionId = sessionId, reason = reason, wallTime = os.time(),
        valid = pawn ~= nil and isValid(bp), money = pawn and money(pawn) or NULL,
        items = items, results = opResults,
    }
    local tmp = INVENTORY_FILE .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then log("cannot write %s", tmp) return end
    f:write(encode(record))
    f:close()
    os.remove(INVENTORY_FILE)
    local ok, err = os.rename(tmp, INVENTORY_FILE)
    if not ok then log("inventory rename error: %s", tostring(err)) end
end

local function applyOp(op)
    local result = { seq = op.seq, kind = op.kind, id = op.id, target = op.target, ok = false }
    local pawn = playerPawn()
    if not pawn then result.error = "no player" return result end
    if op.kind == "money" then
        local target = math.max(0, math.min(MONEY_MAX, math.floor(op.target)))
        local before = money(pawn)
        if type(before) ~= "number" then result.error = "money unreadable" return result end
        local diff = target - before
        if diff ~= 0 then
            local ok, err = pcall(function() pawn:ChangeDustNum(diff > 0, math.abs(diff)) end)
            if not ok then result.error = tostring(err) end
        end
        result.before, result.after = before, money(pawn)
        result.ok = result.after == target
        return result
    end
    local bp = safe(function() return FindFirstOf("PBZBackPackSubsystem") end)
    if not isValid(bp) then result.error = "no backpack" return result end
    local found
    pcall(eachItem, bp, function(id, key, info)
        if id == op.id then found = { key = key, info = info } return true end
    end)
    if not found then result.error = "unknown item" return result end
    local entry = itemEntry(op.id, found.info)
    if not entry.editable then result.error = "not editable" return result end
    local target = math.max(0, math.min(ITEM_MAX, math.floor(op.target)))
    local before = entry.amount
    if type(before) ~= "number" then result.error = "amount unreadable" return result end
    local diff = target - before
    if diff ~= 0 then
        local ok, err = pcall(function()
            if diff > 0 then bp:AddPropsToBackPack(diff, found.key, false)
            else bp:RemovePropsFromBackPack(-diff, found.key, true) end
        end)
        if not ok then result.error = tostring(err) end
    end
    result.before = before
    result.after = safe(function() return found.info.CurrentAmount end)
    result.ok = result.after == target
    return result
end

local function itemsTick()
    -- Item edit ops only set the baseline on first config (old edits are not replayed);
    -- inventory requests made before the mod finished loading still run.
    if lastInventoryRequest == nil then
        lastInventoryRequest = 0
        local top = 0
        for _, op in ipairs(config.itemOps) do top = math.max(top, op.seq) end
        lastOpSeq = top
    end
    local changed = false
    for _, op in ipairs(config.itemOps) do
        if op.seq > lastOpSeq then
            lastOpSeq = op.seq
            local result
            if not config.compatible then
                result = { seq = op.seq, kind = op.kind, id = op.id, target = op.target, ok = false, error = "incompatible game build" }
            else
                local ok, r = pcall(applyOp, op)
                result = ok and r or { seq = op.seq, ok = false, error = tostring(r) }
            end
            log("item op %d %s %s -> %s: %s %s", op.seq, tostring(op.kind), tostring(op.id), tostring(op.target),
                result.ok and "ok" or "failed", tostring(result.error or ""))
            table.insert(opResults, result)
            while #opResults > 50 do table.remove(opResults, 1) end
            changed = true
        end
    end
    if changed then
        writeInventory("edit")
    elseif config.inventoryRequest ~= lastInventoryRequest then
        lastInventoryRequest = config.inventoryRequest
        writeInventory("request")
    end
end

-- ---------- scene repair (2.0.0) ----------
-- For saves stuck behind one-time scene mechanisms (2026-11-11: the 冷图密道 illusion painting in 戏梦山庄 had closed
-- again and could not be triggered a second time). On request lists nearby mechanisms to runtime/scene.json; ops
-- { seq, kind = "dissolve" | "remove" | "restore", path } act on one actor by its object path.
-- Changes live only in the running scene (the game does not save them); reloading the area restores everything.
local SCENE_FILE = RUNTIME_DIR .. "/scene.json"
local SCENE_RADIUS = 2000 -- cm
local SCENE_MAX = 200
local SCENE_DISSOLVE_TICKS = 15 -- collision goes off this many 200 ms ticks after the dissolve starts
local SCENE_KEYWORDS = { "Door", "Gate", "Block", "Wall", "Switch", "Guahua", "PingZhang", "Barrier", "Interact", "Chest", "Mechanism", "Jiguan" }
local lastSceneRequest, lastSceneSeq, sceneSeq, sceneTicks = nil, nil, 0, 0
local sceneResults, scenePending = {}, {}
local sceneOriginal = {} -- path -> { hidden, collision, mesh } before the first change this session
local sceneDissolved = {} -- paths whose dissolve effect has played (it cannot be played backwards)

local function actorPath(a)
    local full = safe(function() return a:GetFullName() end)
    return full and string.match(full, "^%S+%s+(.+)$") or nil
end

local function actorLoc(a)
    local l = safe(function() return a:K2_GetActorLocation() end)
    if not l then return nil end
    return { x = l.X, y = l.Y, z = l.Z }
end

local function sceneEntry(a, cls, d)
    local flow = safe(function() return a.BP_PBZFlowComponent end)
    local root = isValid(flow) and safe(function() return flow.RootFlow end) or nil
    local rootName = isValid(root) and safe(function() return root:GetFName():ToString() end) or nil
    return {
        path = actorPath(a) or NULL, class = cls, distance = math.floor(d),
        desc = text(safe(function() return a.ActorDesc end)) or NULL,
        flow = rootName or NULL,
        hidden = safe(function() return a.bHidden end) == true,
        collision = safe(function() return a:GetActorEnableCollision() end) ~= false,
        saved = isValid(safe(function() return a.PBZActorSave end)),
    }
end

local function sceneRelevant(a, cls)
    if isValid(safe(function() return a.PBZActorSave end)) or isValid(safe(function() return a.BP_PBZFlowComponent end)) then return true end
    for _, k in ipairs(SCENE_KEYWORDS) do if string.find(cls, k, 1, true) then return true end end
    return false
end

local function writeScene(reason)
    local pawn = playerPawn()
    local me = pawn and actorLoc(pawn)
    local actors = {}
    if me then
        -- One FindAllOf per request (never in a loop: that crashed UE4SS during P2).
        for _, a in ipairs(FindAllOf("Actor") or {}) do
            local l = a ~= pawn and actorLoc(a) or nil
            if l then
                local d = math.sqrt((l.x - me.x) ^ 2 + (l.y - me.y) ^ 2 + (l.z - me.z) ^ 2)
                if d <= SCENE_RADIUS then
                    local cls = safe(function() return a:GetClass():GetFName():ToString() end) or "?"
                    if sceneRelevant(a, cls) then table.insert(actors, sceneEntry(a, cls, d)) end
                end
            end
        end
        table.sort(actors, function(x, y) return x.distance < y.distance end)
        while #actors > SCENE_MAX do table.remove(actors) end
    end
    local world = safe(function() return UEHelpers.GetWorld():GetFName():ToString() end)
    sceneSeq = sceneSeq + 1
    local record = { seq = sceneSeq, sessionId = sessionId, reason = reason, wallTime = os.time(), valid = me ~= nil,
        world = world or NULL, actors = actors, results = sceneResults }
    local tmp = SCENE_FILE .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then log("cannot write %s", tmp) return end
    f:write(encode(record))
    f:close()
    os.remove(SCENE_FILE)
    local ok, err = os.rename(tmp, SCENE_FILE)
    if not ok then log("scene rename error: %s", tostring(err)) end
end

local function passThrough(a)
    safe(function() a:SetActorEnableCollision(false) end)
    safe(function() a.StaticMesh:SetCollisionEnabled(0) end)
end

local function applySceneOp(op)
    local result = { seq = op.seq, kind = op.kind, path = op.path, ok = false }
    local a = type(op.path) == "string" and safe(function() return StaticFindObject(op.path) end) or nil
    if not isValid(a) then result.error = "not found" return result end
    if op.kind ~= "restore" and not sceneOriginal[op.path] then
        sceneOriginal[op.path] = { hidden = safe(function() return a.bHidden end) == true,
            collision = safe(function() return a:GetActorEnableCollision() end) ~= false,
            mesh = safe(function() return a.StaticMesh:GetCollisionEnabled() end) }
    end
    if op.kind == "dissolve" then
        -- The illusion painting's own effect; anything without it is simply hidden.
        local ok = pcall(function() a["Begain Dissolve"](a) end)
        result.dissolved = ok
        if ok then
            sceneDissolved[op.path] = true
            table.insert(scenePending, { path = op.path, actor = a, due = sceneTicks + SCENE_DISSOLVE_TICKS })
        else
            safe(function() a:SetActorHiddenInGame(true) end)
            passThrough(a)
        end
    elseif op.kind == "remove" then
        safe(function() a:SetActorHiddenInGame(true) end)
        passThrough(a)
    elseif op.kind == "restore" then
        for i = #scenePending, 1, -1 do
            if scenePending[i].path == op.path then table.remove(scenePending, i) end
        end
        if sceneDissolved[op.path] then
            -- The dissolve has faded the material; making it solid again would leave an invisible wall.
            result.error = "dissolved"
            return result
        end
        local o = sceneOriginal[op.path]
        if o then
            safe(function() a:SetActorHiddenInGame(o.hidden) end)
            safe(function() a:SetActorEnableCollision(o.collision) end)
            if type(o.mesh) == "number" then safe(function() a.StaticMesh:SetCollisionEnabled(o.mesh) end) end
            sceneOriginal[op.path] = nil
        end
    else
        result.error = "unknown kind"
        return result
    end
    result.hidden = safe(function() return a.bHidden end) == true
    result.collision = safe(function() return a:GetActorEnableCollision() end) ~= false
    result.ok = true
    return result
end

local function sceneTick()
    sceneTicks = sceneTicks + 1
    -- The first config seen only sets the baselines, as for items.
    if lastSceneRequest == nil then
        lastSceneRequest = config.sceneRequest
        local top = 0
        for _, op in ipairs(config.sceneOps) do top = math.max(top, op.seq) end
        lastSceneSeq = top
        return
    end
    local changed = false
    for i = #scenePending, 1, -1 do
        local p = scenePending[i]
        if sceneTicks >= p.due then
            table.remove(scenePending, i)
            if isValid(p.actor) then passThrough(p.actor) end
            log("scene dissolve finished, collision off")
            changed = true
        end
    end
    for _, op in ipairs(config.sceneOps) do
        if op.seq > lastSceneSeq then
            lastSceneSeq = op.seq
            local result
            if not config.compatible then
                result = { seq = op.seq, kind = op.kind, path = op.path, ok = false, error = "incompatible game build" }
            else
                local ok, r = pcall(applySceneOp, op)
                result = ok and r or { seq = op.seq, kind = op.kind, path = op.path, ok = false, error = tostring(r) }
            end
            log("scene op %d %s %s: %s %s", op.seq, tostring(op.kind), tostring(op.path), result.ok and "ok" or "failed",
                tostring(result.error or ""))
            table.insert(sceneResults, result)
            while #sceneResults > 30 do table.remove(sceneResults, 1) end
            changed = true
        end
    end
    if changed then
        writeScene("edit")
    elseif config.sceneRequest ~= lastSceneRequest then
        lastSceneRequest = config.sceneRequest
        writeScene("request")
    end
end

-- ---------- auto deflect / dodge (T5b) ----------
-- Probe 2026-11-04 (evidence/t5b): frames appear about 0.28 s before the hit (IsDodge ones about 0.48 s); a frame
-- whose HitGameTime is not a real time (projectiles) is answered as soon as it appears.
-- 1.0.2: each frame is scheduled the moment it appears: the manager gets "press in X ms, hit in Y ms" (real time,
-- corrected for slow motion) and times the key itself, so frames of a combo no longer delay each other.
local PARRY_TICK_MS = 16 -- the parry loop runs every frame-ish; attack frames live only about 0.3 s
local statics
local parryCmdSeq = 0
local parryCmdLines = {} -- last few commands; the file always holds all of them so none is lost between reads
local PARRY_CMD_KEEP = 12
local HIT_MIN_RATIO = 0.01 -- a health drop below 1 % of max (chip damage, bleed ticks) is not a failed deflect

local function parryWanted() return config.compatible and config.modules.parry end

local function gameTime(world)
    if not isValid(statics) then statics = UEHelpers.GetGameplayStatics() end
    return safe(function() return statics:GetTimeSeconds(world) end)
end

-- Real seconds per game second: slow motion (perfect dodge, executions) lowers global time dilation.
local function realPerGame(world)
    local d = safe(function() return statics:GetGlobalTimeDilation(world) end)
    if type(d) ~= "number" or d < 0.05 then return 1 end
    return 1 / d
end

-- Lines "PBZPARRY <session> <seq> <deflect|hold|dodge> <pressInMs> <hitInMs> end"; the manager handles each new seq once.
-- The trailing "end" lets the manager ignore a half-written line.
local function sendPress(kind, pressInMs, hitInMs)
    return pcall(function()
        parryCmdSeq = parryCmdSeq + 1
        table.insert(parryCmdLines, string.format("PBZPARRY %s %d %s %d %d end", sessionId, parryCmdSeq, kind,
            math.floor(pressInMs + 0.5), math.floor(hitInMs + 0.5)))
        while #parryCmdLines > PARRY_CMD_KEEP do table.remove(parryCmdLines, 1) end
        local f = assert(io.open(PARRY_CMD_FILE, "wb"))
        f:write(table.concat(parryCmdLines, "\n") .. "\n")
        f:close()
    end)
end

local function tagName(tag) return safe(function() return tag.TagName:ToString() end) or "?" end

-- EDeflectBulletType, read from the attacking action: 0 CantDeflect, 1 Normal, 2 BlueEye, 3 RedEye, 4 PowerAttack,
-- 5 HoldDeflect. The manager can set the answer per type; these are the defaults.
local TYPE_NAMES = { [0] = "CantDeflect", [1] = "Normal", [2] = "BlueEye", [3] = "RedEye", [4] = "PowerAttack", [5] = "HoldDeflect" }
local DEFAULT_ACTIONS = { ["0"] = "dodge", ["1"] = "deflect", ["2"] = "deflect", ["3"] = "dodge", ["4"] = "deflect", ["5"] = "hold" }

-- "deflect" (tap), "hold" (keep the deflect key down until the hit), "dodge" or "none".
local function actionFor(btype, isDodge)
    local key = btype and tostring(btype) or nil
    local a = key and (config.parry.actions[key] or DEFAULT_ACTIONS[key]) or (isDodge and "dodge" or "deflect")
    if isDodge and a ~= "none" then a = "dodge" end -- the game itself marks this frame as dodge-only
    if (a == "deflect" or a == "hold") and not config.parry.deflect then a = "none" end
    if a == "dodge" and not config.parry.dodge then a = "none" end
    return a
end

local function parryTick()
    parryActive = false
    if not parryWanted() then
        parry.pending, parry.handled = {}, {}
        return
    end
    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    if not isValid(pawn) then parry.pawnAddr = nil return end
    local addr = safe(function() return pawn:GetAddress() end)
    if addr ~= parry.pawnAddr or not isValid(parry.comp) then
        parry.pawnAddr = addr
        parry.comp = safe(function() return pawn["Deflect Component"] end)
        parry.handled, parry.pending = {}, {}
    end
    if not isValid(parry.comp) then return end
    parryActive = true
    local world = safe(function() return pawn:GetWorld() end)
    local now = gameTime(world)
    if type(now) ~= "number" then return end
    local lead = config.parry.leadMs / 1000
    local scale = realPerGame(world)

    -- Outcome of earlier presses: a real health drop shortly after the expected hit means the hit landed.
    local hp = safe(function() return pawn.AttributeSetBase.Health.CurrentValue end)
    local maxHp = safe(function() return pawn.AttributeSetBase.Health_Max.CurrentValue end)
    local minDrop = type(maxHp) == "number" and math.max(5, maxHp * HIT_MIN_RATIO) or 5
    for i = #parry.pending, 1, -1 do
        local p = parry.pending[i]
        if now >= p.checkAt then
            local drop = (type(hp) == "number" and type(p.hp) == "number") and (p.hp - hp) or 0
            local landed = drop >= minDrop
            local outcome
            if p.healthLocked then
                outcome = "unknown (health lock on)"
            elseif landed then
                parry.hitsTaken = parry.hitsTaken + 1
                outcome = "HIT"
            else
                parry.cleanHits = parry.cleanHits + 1
                outcome = "ok"
            end
            log("parry #%d %s h=%d %s seen=%dms press=%dms before hit: %s (-%.0f)", p.seq or 0, p.kind, p.handle, p.strength,
                p.seenMs, p.leadMs, outcome, math.max(0, drop))
            table.remove(parry.pending, i)
        end
    end

    local live = {}
    local new = {}
    safe(function()
        parry.comp.ReceiveFrames:ForEach(function(key, value)
            local h = key:get()
            live[h] = true
            if parry.handled[h] then return end
            parry.handled[h] = true
            local f = value:get()
            local hit = safe(function() return f.HitGameTime end)
            local unknownTime = type(hit) ~= "number" or hit < now - 5 or hit > now + 5
            local src = safe(function() return f.SourceAction:Get() end)
            local btype = isValid(src) and safe(function() return src.DeflectBulletType end) or nil
            table.insert(new, { handle = h, dodge = safe(function() return f.IsDodge end) == true,
                hit = unknownTime and now or hit, unknown = unknownTime, btype = type(btype) == "number" and btype or nil,
                strength = (tagName(safe(function() return f.DeflectStrength end)):gsub("^Deflect%.Strength%.", "")) })
        end)
    end)
    for h in pairs(parry.handled) do if not live[h] then parry.handled[h] = nil end end

    table.sort(new, function(a, b) return a.hit < b.hit end)
    for _, d in ipairs(new) do
        local kind = actionFor(d.btype, d.dodge)
        local typeName = d.btype and (TYPE_NAMES[d.btype] or tostring(d.btype)) or "?"
        local toHit = math.max(0, d.hit - now)              -- game seconds until the hit
        if kind == "none" then
            log("parry h=%d type=%s %s dodgeFlag=%s in=%dms: not handled (set to none)", d.handle, typeName, d.strength,
                tostring(d.dodge), math.floor(toHit * scale * 1000))
        else
            local pressIn = math.max(0, toHit - lead) * scale   -- real seconds until the key goes down
            local hitIn = toHit * scale
            local ok, err = sendPress(kind, pressIn * 1000, hitIn * 1000)
            if ok then
                if kind == "dodge" then parry.dodges = parry.dodges + 1 else parry.deflects = parry.deflects + 1 end
                table.insert(parry.pending, { handle = d.handle, seq = parryCmdSeq, kind = kind, hp = hp,
                    healthLocked = config.compatible and config.lock.enabled and config.lock.health,
                    strength = (d.unknown and "projectile/" or "") .. typeName .. "/" .. d.strength,
                    seenMs = math.floor(hitIn * 1000), leadMs = math.floor((hitIn - pressIn) * 1000), checkAt = d.hit + 0.25 })
            else
                log("parry press error: %s", tostring(err))
            end
        end
    end
end

-- ---------- player tools (2.0.0) ----------
-- Continuous settings from config.cheats (all neutral by default): game speed, move speed, damage dealt / taken
-- multipliers, unlimited medicine, fly (no collision). One-shot ops from config.playerOps: teleport to x/y/z, nudge
-- (up / down / forward), set XP or Level. Position and op results go out with the telemetry (record.player).
-- Attribute names from the P2 survey (evidence/p2): Attack, ShachiAttack, JogSpeed, SprintSpeed, WalkSpeed,
-- CrouchSpeed, TakenReductionMultiplier_*, XP, Level. Medicine: MedicineInfos[id].CurrentTime / MaxTime + MedicineExtraUsage.
local SCALE_GROUPS = {
    damage = { "Attack", "ShachiAttack" },
    move = { "JogSpeed", "SprintSpeed", "WalkSpeed", "CrouchSpeed" },
    taken = { "TakenReductionMultiplier_Physical", "TakenReductionMultiplier_PhysicalBlunt", "TakenReductionMultiplier_PhysicalSharp",
        "TakenReductionMultiplier_Elemental", "TakenReductionMultiplier_Fire", "TakenReductionMultiplier_Ice",
        "TakenReductionMultiplier_Lightning", "TakenReductionMultiplier_Aqua", "TakenReductionMultiplier_Blood",
        "TakenReductionMultiplier_Chaos", "TakenReductionMultiplier_Toxin" },
}
local MOVE_WALKING, MOVE_FALLING, MOVE_FLYING = 1, 3, 5
local scaled = {} -- attr -> { orig = unscaled base, written = base we wrote }
local playerPawnAddr = nil
local flyOn, appliedSpeed = false, 1
local playerOpSeq = nil
local playerErrors = 0

local function cheatsWanted() return config.compatible end

local function perr(fmt, ...)
    if playerErrors < 30 then
        playerErrors = playerErrors + 1
        log(fmt, ...)
    end
end

-- Keeps attr at (its unscaled base) * mult. A base the game changed itself (level up, gear) becomes the new unscaled one.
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
        if st and math.abs(base - st.written) < 0.001 then target = st.orig else scaled[attr] = nil return end
    end
    if math.abs(base - target) > 0.001 then
        local ok, err = pcall(function()
            a.BaseValue = target
            -- CurrentValue = base with the game's own modifiers; keep their effect proportional.
            a.CurrentValue = base ~= 0 and cur * target / base or target
        end)
        if not ok then perr("scale %s error: %s", attr, tostring(err)) return end
    end
    if math.abs(mult - 1) < 0.0001 then scaled[attr] = nil else scaled[attr] = { orig = orig, written = target } end
end

local function refillMedicine(bp)
    local extra = safe(function() return bp.MedicineExtraUsage end) or 0
    for _, slot in ipairs({ "TopMedicineID", "BottomMedicineID" }) do
        local id = safe(function() return bp[slot]:ToString() end)
        if id and id ~= "None" and id ~= "" then
            safe(function()
                bp.MedicineInfos:ForEach(function(key, value)
                    if key:get():ToString() == id then
                        local info = value:get()
                        local max = (info.MaxTime or 0) + extra
                        if max > 0 and info.CurrentTime < max then
                            info.CurrentTime = max
                            info.DisplayTime = max
                        end
                        return true
                    end
                end)
            end)
        end
    end
end

local function setFly(pawn, on)
    local move = safe(function() return pawn.CharacterMovement end)
    if not isValid(move) then return end
    if on then
        if safe(function() return move.MovementMode end) ~= MOVE_FLYING then
            safe(function() move:SetMovementMode(MOVE_FLYING, 0) end)
        end
        if safe(function() return pawn:GetActorEnableCollision() end) ~= false then
            safe(function() pawn:SetActorEnableCollision(false) end)
        end
    else
        safe(function() pawn:SetActorEnableCollision(true) end)
        safe(function() move:SetMovementMode(MOVE_FALLING, 0) end) -- lands and returns to walking by itself
    end
end

local function applyGameSpeed(world, wanted)
    if not isValid(statics) then statics = UEHelpers.GetGameplayStatics() end
    local current = safe(function() return statics:GetGlobalTimeDilation(world) end)
    if type(current) ~= "number" then return end
    if wanted ~= appliedSpeed then
        safe(function() statics:SetGlobalTimeDilation(world, wanted) end)
        appliedSpeed = wanted
    elseif wanted ~= 1 and math.abs(current - 1) < 0.0001 then
        -- The game resets dilation to 1 after its own slow motion; put ours back. Its slow motion itself is left alone.
        safe(function() statics:SetGlobalTimeDilation(world, wanted) end)
    end
end

local function vec(x, y, z) return { X = x, Y = y, Z = z } end

local function applyPlayerOp(pawn, op)
    local result = { seq = op.seq, kind = op.kind, ok = false }
    if op.kind == "teleport" or op.kind == "nudge" then
        local l = safe(function() return pawn:K2_GetActorLocation() end)
        if not l then result.error = "no position" return result end
        local to
        if op.kind == "teleport" then
            if type(op.x) ~= "number" or type(op.y) ~= "number" or type(op.z) ~= "number" then result.error = "bad position" return result end
            to = vec(op.x, op.y, op.z)
        else
            local f = safe(function() return pawn:GetActorForwardVector() end)
            local fwd, up = op.x or 0, op.z or 0
            to = vec(l.X + (f and f.X or 0) * fwd, l.Y + (f and f.Y or 0) * fwd, l.Z + up)
        end
        result.from = { x = l.X, y = l.Y, z = l.Z }
        local rot = safe(function() return pawn:K2_GetActorRotation() end) or { Pitch = 0, Yaw = 0, Roll = 0 }
        local ok, err = pcall(function()
            local sweep = {}
            return pawn:K2_SetActorLocation(to, false, sweep, true)
        end)
        local after = safe(function() return pawn:K2_GetActorLocation() end)
        local close = after ~= nil and math.abs(after.X - to.X) + math.abs(after.Y - to.Y) + math.abs(after.Z - to.Z) < 200
        if not ok or not close then
            local ok2, err2 = pcall(function() return pawn:K2_TeleportTo(to, rot) end)
            local after2 = safe(function() return pawn:K2_GetActorLocation() end)
            local close2 = after2 ~= nil and math.abs(after2.X - to.X) + math.abs(after2.Y - to.Y) + math.abs(after2.Z - to.Z) < 200
            if ok2 and close2 then
                ok, err, after, close = ok2, err2, after2, close2
            elseif not ok then
                err = err or err2
            end
        end
        result.ok = ok and close
        if not ok then result.error = tostring(err) elseif not result.ok then result.error = "blocked" end
        return result
    elseif op.kind == "medicineExtra" then
        local bp = safe(function() return FindFirstOf("PBZBackPackSubsystem") end)
        if not isValid(bp) or type(op.value) ~= "number" then result.error = "no backpack" return result end
        local before = safe(function() return bp.MedicineExtraUsage end)
        local ok, err = pcall(function() bp.MedicineExtraUsage = (before or 0) + op.value end)
        result.before = before or NULL
        result.after = safe(function() return bp.MedicineExtraUsage end)
        result.ok = ok and result.after ~= nil
        if not ok then result.error = tostring(err) end
        return result
    elseif op.kind == "xp" or op.kind == "level" then
        local set = safe(function() return pawn.AttributeSetBase end)
        local attr = op.kind == "xp" and "XP" or "Level"
        if not isValid(set) or type(op.value) ~= "number" then result.error = "no attributes" return result end
        local v = math.max(op.kind == "level" and 1 or 0, math.floor(op.value))
        result.before = select(2, readValue(set, attr))
        local ok, err = pcall(function()
            set[attr].BaseValue = v
            set[attr].CurrentValue = v
        end)
        result.after = select(2, readValue(set, attr))
        result.ok = ok and result.after == v
        if not ok then result.error = tostring(err) end
        return result
    end
    result.error = "unknown kind"
    return result
end

-- Runs every 200 ms after the config poll. Builds playerState for the telemetry record.
local function playerTick()
    local pawn = playerPawn()
    if not pawn then playerState.valid = false return end
    local addr = safe(function() return pawn:GetAddress() end)
    if addr ~= playerPawnAddr then
        -- New character (load, death): its attributes start unscaled, its movement normal.
        playerPawnAddr, scaled, flyOn = addr, {}, false
    end
    local world = safe(function() return pawn:GetWorld() end)
    local c = config.cheats
    local on = cheatsWanted()
    applyGameSpeed(world, on and c.gameSpeed or 1)
    local set = safe(function() return pawn.AttributeSetBase end)
    if isValid(set) then
        for group, attrs in pairs(SCALE_GROUPS) do
            local mult = on and c[group] or 1
            for _, attr in ipairs(attrs) do scaleAttr(set, attr, mult) end
        end
    end
    if on and c.medicine then
        if not isValid(backpack) then backpack = safe(function() return FindFirstOf("PBZBackPackSubsystem") end) end
        if isValid(backpack) then refillMedicine(backpack) end
    end
    local wantFly = on and c.fly
    if wantFly then setFly(pawn, true) elseif flyOn then setFly(pawn, false) end
    flyOn = wantFly

    -- One-shot ops; the first config seen only sets the baseline.
    if playerOpSeq == nil then
        playerOpSeq = 0
        for _, op in ipairs(config.playerOps) do playerOpSeq = math.max(playerOpSeq, op.seq) end
    else
        for _, op in ipairs(config.playerOps) do
            if op.seq > playerOpSeq then
                playerOpSeq = op.seq
                local result
                if not on then
                    result = { seq = op.seq, kind = op.kind, ok = false, error = "incompatible game build" }
                else
                    local ok, r = pcall(applyPlayerOp, pawn, op)
                    result = ok and r or { seq = op.seq, kind = op.kind, ok = false, error = tostring(r) }
                end
                log("player op %d %s: %s %s", op.seq, tostring(op.kind), result.ok and "ok" or "failed", tostring(result.error or ""))
                table.insert(playerState.results, result)
                while #playerState.results > 10 do table.remove(playerState.results, 1) end
            end
        end
    end

    local l = safe(function() return pawn:K2_GetActorLocation() end)
    local xp, level
    if isValid(set) then
        xp = select(2, readValue(set, "XP"))
        level = select(2, readValue(set, "Level"))
    end
    playerState.valid = l ~= nil
    playerState.world = safe(function() return world:GetFName():ToString() end) or NULL
    playerState.position = l and { x = l.X, y = l.Y, z = l.Z } or NULL
    playerState.xp = xp or NULL
    playerState.level = level or NULL
    playerState.gameSpeed = safe(function() return statics:GetGlobalTimeDilation(world) end) or NULL
    playerState.fly = flyOn == true
end

-- ---------- actor scan (teleport / entity lists) ----------
local ACTOR_FILE = RUNTIME_DIR .. "/actors.json"
local actorSeq = 0

local function writeActors(reason)
    local pawn = playerPawn()
    local me = pawn and actorLoc(pawn)
    local list = {}
    if me then
        for _, a in ipairs(FindAllOf("Actor") or {}) do
            local l = actorLoc(a)
            if l then
                local cls = safe(function() return a:GetClass():GetFName():ToString() end) or "?"
                local d = math.sqrt((l.x - me.x) ^ 2 + (l.y - me.y) ^ 2 + (l.z - me.z) ^ 2)
                list[#list + 1] = {
                    path = actorPath(a) or NULL, class = cls,
                    desc = text(safe(function() return a.ActorDesc end)) or NULL,
                    x = l.x, y = l.y, z = l.z, distance = math.floor(d),
                    hp = safe(function() return a.AttributeSetBase.Health.CurrentValue end) or NULL,
                    hp_max = safe(function() return a.AttributeSetBase.Health_Max.CurrentValue end) or NULL,
                }
            end
        end
        table.sort(list, function(a, b) return a.distance < b.distance end)
        while #list > 1500 do table.remove(list) end
    end
    actorSeq = actorSeq + 1
    local world = safe(function() return UEHelpers.GetWorld():GetFName():ToString() end)
    local record = { seq = actorSeq, sessionId = sessionId, reason = reason, wallTime = os.time(),
        valid = me ~= nil, world = world or NULL, actors = list }
    local tmp = ACTOR_FILE .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then log("cannot write %s", tmp) return end
    f:write(encode(record))
    f:close()
    os.remove(ACTOR_FILE)
    os.rename(tmp, ACTOR_FILE)
    log("actors scan: %d actors (%s)", #list, tostring(world))
end

-- ---------- discovery dump (class / property / function names) ----------
local DISC_FILE = RUNTIME_DIR .. "/discover.txt"
local forEachProp

local function writeDiscover()
    local out = {}
    local function w(fmt, ...) out[#out + 1] = string.format(fmt, ...) end
    w("=== attrs ===")
    local pc = UEHelpers.GetPlayerController()
    local pawn = isValid(pc) and safe(function() return pc.Pawn end) or nil
    local set = isValid(pawn) and safe(function() return pawn.AttributeSetBase end) or nil
    if isValid(set) then
        local names = collectPropertyNames(safe(function() return set:GetClass() end))
        local attrList = {}
        for n in pairs(names) do attrList[#attrList + 1] = n end
        table.sort(attrList)
        for _, n in ipairs(attrList) do
            local cur = safe(function() return set[n].CurrentValue end)
            if cur ~= nil then w("attr %s = %s", n, tostring(cur)) end
        end
    end
    w("")
    w("=== PBZ classes ===")
    local classes = {}
    local subs = {}
    ForEachUObject(function(obj, chunk, idx)
        if safe(function() return obj:IsClass() end) == true then
            local name = safe(function() return obj:GetFName():ToString() end) or ""
            if name:find("PBZ", 1, true) then classes[name] = obj end
        else
            local cname = safe(function() return obj:GetClass():GetFName():ToString() end) or ""
            if cname:find("Subsystem", 1, true) then
                local full = safe(function() return obj:GetFullName() end)
                if full and (full:find("PBZ", 1, true) or full:find("/Game", 1, true)) then
                    subs[full] = cname
                end
            end
        end
    end)
    local classNames = {}
    for n in pairs(classes) do classNames[#classNames + 1] = n end
    table.sort(classNames)
    for _, n in ipairs(classNames) do
        local cls = classes[n]
        w("")
        w("[class] %s", n)
        forEachProp(cls, function(pn) w("  prop %s", pn) end)
        pcall(function()
            cls:ForEachFunction(function(fn)
                local fname = safe(function() return fn:GetFName():ToString() end)
                if fname and fname ~= "" and fname ~= "None" then w("  func %s", fname) end
            end)
        end)
    end
    w("")
    w("=== subsystem instances ===")
    local subnames = {}
    for full in pairs(subs) do subnames[#subnames + 1] = full end
    table.sort(subnames)
    for _, full in ipairs(subnames) do w("%s  [%s]", full, subs[full]) end
    local tmp = DISC_FILE .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then log("cannot write discover") return end
    f:write(table.concat(out, "\n") .. "\n")
    f:close()
    os.remove(DISC_FILE)
    os.rename(tmp, DISC_FILE)
    log("discover: %d classes, %d subsystems -> %s", #classNames, #subnames, DISC_FILE)
end

-- forEachProp is defined here because discovery needs it; UStruct::ForEachProperty covers each class in the chain.
forEachProp = function(cls, fn)
    local c = cls
    local guard = 0
    while c ~= nil and guard < 32 do
        guard = guard + 1
        local ok = pcall(function()
            c:ForEachProperty(function(p)
                local n = safe(function() return p:GetFName():ToString() end)
                if n and n ~= "" and n ~= "None" then fn(n) end
            end)
        end)
        if not ok then break end
        c = safe(function() return c:GetSuperStruct() end)
        if c == nil then break end
        if safe(function() return c:IsValid() end) ~= true then break end
    end
end

-- ---------- generic RPC (for wiring advanced modules without another restart) ----------
local RPC_FILE = RUNTIME_DIR .. "/rpc.json"
local RPC_RESULT_FILE = RUNTIME_DIR .. "/rpc_result.json"
local rpcHandles = {}
local rpcHandleSeq = 0
local lastRpcSeq = 0
local lastRpcText = nil

local function rpcAddHandle(obj)
    rpcHandleSeq = rpcHandleSeq + 1
    rpcHandles[rpcHandleSeq] = obj
    return rpcHandleSeq
end

local function rpcUnwrap(x)
    local g = safe(function() return x:get() end)
    if g ~= nil then return g end
    return x
end

local function rpcPlain(v, depth)
    depth = depth or 0
    if v == nil then return NULL end
    local t = type(v)
    if t == "number" or t == "string" or t == "boolean" then return v end
    if depth > 4 then return tostring(v) end
    if t == "table" then
        if v == NULL then return NULL end
        local out = {}
        local n = #v
        if n > 0 then
            local lim = math.min(n, 1000)
            for i = 1, lim do out[#out + 1] = rpcPlain(v[i], depth + 1) end
            return { array = out, count = n }
        end
        for k, val in pairs(v) do
            out[#out + 1] = { key = tostring(k), value = rpcPlain(val, depth + 1) }
            if #out >= 1000 then break end
        end
        return { map = out }
    end
    -- Unreal object
    local full = safe(function() return v:GetFullName() end)
    if type(full) == "string" then return { object = rpcAddHandle(v), full = full } end
    -- TArray (1-based in UE4SS Lua)
    local n = safe(function() return v:GetArrayNum() end)
    if type(n) == "number" then
        local out = {}
        local lim = math.min(n, 1000)
        for i = 1, lim do
            out[#out + 1] = rpcPlain(rpcUnwrap(safe(function() return v[i] end)), depth + 1)
        end
        return { array = out, count = n }
    end
    -- TMap / TSet
    local mapOut = {}
    local mapOk = pcall(function()
        v:ForEach(function(k, val)
            mapOut[#mapOut + 1] = { key = rpcPlain(rpcUnwrap(k), depth + 1),
                value = rpcPlain(rpcUnwrap(val), depth + 1) }
            if #mapOut >= 1000 then return true end
        end)
    end)
    if mapOk then return { map = mapOut } end
    -- FName / FText
    local s = safe(function() return v:ToString() end)
    if type(s) == "string" then return s end
    -- Struct / unknown userdata: keep a handle so fields can be inspected later
    local okH, h = pcall(rpcAddHandle, v)
    if okH then return { struct = h, text = tostring(v) } end
    return tostring(v)
end

local function rpcResolve(spec)
    if type(spec) ~= "table" then return nil end
    local kind = spec.kind
    if kind == "handle" then return rpcHandles[spec.id]
    elseif kind == "pc" then return UEHelpers.GetPlayerController()
    elseif kind == "pawn" then
        local pc = UEHelpers.GetPlayerController()
        return isValid(pc) and safe(function() return pc.Pawn end) or nil
    elseif kind == "class" then return FindFirstOf(spec.name)
    elseif kind == "path" then return StaticFindObject(spec.path)
    elseif kind == "world" then return UEHelpers.GetWorld()
    elseif kind == "gameinstance" then return UEHelpers.GetGameInstance()
    elseif kind == "gamemode" then return UEHelpers.GetGameModeBase()
    elseif kind == "gamestate" then return UEHelpers.GetGameStateBase()
    elseif kind == "engine" then return UEHelpers.GetEngine()
    elseif kind == "prop" then
        local cur = rpcResolve(spec.base)
        if not isValid(cur) then return nil end
        for seg in string.gmatch(spec.path, "[^%.]+") do
            cur = safe(function() return cur[seg] end)
            if cur == nil then return nil end
        end
        return cur
    end
    return nil
end

local function rpcArg(a)
    if type(a) ~= "table" then return a end
    local t = a.t
    local v = a.v
    if t == "number" or t == "int" or t == "float" then return tonumber(v) or 0
    elseif t == "bool" then return v == true
    elseif t == "str" then return tostring(v)
    elseif t == "name" then return FName(tostring(v))
    elseif t == "handle" or t == "object" then
        if type(v) == "table" then return rpcResolve(v) end
        return rpcResolve({ kind = "handle", id = v })
    elseif t == "path" then return StaticFindObject(tostring(v))
    elseif t == "class" then
        local p = StaticFindObject(tostring(v))
        if isValid(p) and safe(function() return p:IsClass() end) == true then return p end
        local inst = FindFirstOf(tostring(v))
        if isValid(inst) then return safe(function() return inst:GetClass() end) end
        return nil
    elseif t == "struct" then return v
    elseif t == "nil" then return nil
    end
    return v
end

local function rpcDescribeClass(name)
    local inst = FindFirstOf(name)
    local cls = isValid(inst) and safe(function() return inst:GetClass() end) or nil
    if cls == nil then
        local o = StaticFindObject("/Script/ProjectPBZ." .. name)
        if isValid(o) and safe(function() return o:IsClass() end) == true then cls = o end
    end
    if cls == nil then return { error = "class not found" } end
    local out = { class = name, properties = {}, functions = {} }
    forEachProp(cls, function(pn) out.properties[#out.properties + 1] = pn end)
    pcall(function()
        cls:ForEachFunction(function(fn)
            local fname = safe(function() return fn:GetFName():ToString() end)
            local params = {}
            pcall(function()
                fn:ForEachProperty(function(pr)
                    local pn = safe(function() return pr:GetFName():ToString() end)
                    local pt = safe(function() return pr:GetClass():GetFName():ToString() end)
                    params[#params + 1] = { name = pn, type = pt }
                end)
            end)
            out.functions[#out.functions + 1] = { name = fname, params = params }
        end)
    end)
    return out
end

local function rpcListObjects(name, limit)
    local arr = FindAllOf(name) or {}
    local out = {}
    for i, o in ipairs(arr) do
        if i > (limit or 200) then break end
        local full = safe(function() return o:GetFullName() end) or ""
        if not full:find("Default__", 1, true) then
            out[#out + 1] = { object = rpcAddHandle(o), full = full }
        end
    end
    return { count = #arr, objects = out }
end

local function rpcInspect(spec, path)
    local obj = rpcResolve(spec)
    if not isValid(obj) then return { error = "object not found" } end
    local cur = obj
    if path and path ~= "" then
        for seg in string.gmatch(path, "[^%.]+") do
            cur = safe(function() return cur[seg] end)
            if cur == nil then return { error = "property not found: " .. path } end
        end
    end
    return { value = rpcPlain(cur, 0) }
end

local function rpcInspectAll(spec, limit)
    local obj = rpcResolve(spec)
    if not isValid(obj) then return { error = "object not found" } end
    local cls = safe(function() return obj:GetClass() end)
    if not isValid(cls) then return { error = "no class" } end
    local names = collectPropertyNames(cls)
    local list = {}
    for n in pairs(names) do list[#list + 1] = n end
    table.sort(list)
    local out = {}
    for i, n in ipairs(list) do
        if i > (limit or 120) then break end
        local v = safe(function() return obj[n] end)
        local okPlain, plain = pcall(rpcPlain, v, 1)
        out[n] = okPlain and plain or ("<" .. type(v) .. ">")
    end
    return { properties = out }
end

local function rpcCall(spec, funcName, args)
    local obj = rpcResolve(spec)
    if not isValid(obj) then return { error = "object not found" } end
    local fn = safe(function() return obj[funcName] end)
    if fn == nil then return { error = "function not found: " .. tostring(funcName) } end
    local luaArgs = {}
    for i, a in ipairs(args or {}) do luaArgs[i] = rpcArg(a) end
    local results = { pcall(function() return fn(obj, table.unpack(luaArgs)) end) }
    if not results[1] then return { error = tostring(results[2]) } end
    local out = {}
    for i = 2, #results do out[#out + 1] = rpcPlain(results[i], 0) end
    return { returns = out }
end

local function rpcEval(code)
    if type(code) ~= "string" then return { error = "no code" } end
    local fn, err = load(code, "pbz_rpc_eval")
    if not fn then return { error = "compile: " .. tostring(err) } end
    local ok, res = pcall(fn)
    if not ok then return { error = tostring(res) } end
    return { value = rpcPlain(res, 0) }
end

-- Helpers exposed to eval scripts (global PBZ table).
_G.PBZ = {
    safe = safe, isValid = isValid, plain = rpcPlain, resolve = rpcResolve, arg = rpcArg,
    addHandle = rpcAddHandle, handles = rpcHandles, encode = encode, decode = decode,
    runtime = RUNTIME_DIR, log = log, playerPawn = playerPawn,
}

local function executeRpc(req)
    local op = req.op
    if op == "describe_class" then return rpcDescribeClass(tostring(req.class or ""))
    elseif op == "list_objects" then return rpcListObjects(tostring(req.class or ""), tonumber(req.limit) or 200)
    elseif op == "inspect" then return rpcInspect(req.object, req.path)
    elseif op == "inspect_all" then return rpcInspectAll(req.object, tonumber(req.limit) or 120)
    elseif op == "call" then return rpcCall(req.object, tostring(req.func or ""), req.args)
    elseif op == "eval" then return rpcEval(req.code)
    end
    return { error = "unknown op" }
end

local function pollRpc()
    local f = io.open(RPC_FILE, "rb")
    if not f then return end
    local text = f:read("a")
    f:close()
    if text == lastRpcText then return end
    lastRpcText = text
    local req = decode(text)
    if type(req) ~= "table" or type(req.seq) ~= "number" then return end
    if req.seq <= lastRpcSeq then return end
    lastRpcSeq = req.seq
    local ok, res = pcall(executeRpc, req)
    local rec = { seq = req.seq, op = req.op, ok = ok }
    if ok then rec.result = res else rec.error = tostring(res) end
    local tmp = RPC_RESULT_FILE .. ".tmp"
    local wf = io.open(tmp, "wb")
    if wf then
        wf:write(encode(rec))
        wf:close()
        os.remove(RPC_RESULT_FILE)
        os.rename(tmp, RPC_RESULT_FILE)
    end
    log("rpc %s #%d: %s", tostring(req.op), req.seq, ok and "ok" or tostring(res))
end

local lastDiscoverRequest, lastActorRequest = nil, nil

-- ---------- loop ----------
local sinceConfig = CONFIG_POLL_MS
LoopInGameThreadWithDelay(SAMPLE_MS, function()
    sinceConfig = sinceConfig + SAMPLE_MS
    local rok, rerr = pcall(pollRpc)
    if not rok then log("rpc error: %s", tostring(rerr)) end
    if sinceConfig >= CONFIG_POLL_MS then
        sinceConfig = 0
        local ok, err = pcall(pollConfig)
        if not ok then log("config error: %s", tostring(err)) end
    end
    local lok, lerr = pcall(lockTick)
    if not lok and lockErrors < 20 then
        lockErrors = lockErrors + 1
        log("lock error: %s", tostring(lerr))
    end
    local alok, alerr = pcall(attrLockTick)
    if not alok and alErrors < 20 then
        alErrors = alErrors + 1
        log("attr lock error: %s", tostring(alerr))
    end
    lockActive = lockWanted() == true
    if config.revision > 0 then
        local iok, ierr = pcall(itemsTick)
        if not iok then log("items error: %s", tostring(ierr)) end
        local sok, serr = pcall(sceneTick)
        if not sok then log("scene error: %s", tostring(serr)) end
        local pok, perr2 = pcall(playerTick)
        if not pok then log("player error: %s", tostring(perr2)) end
        if lastDiscoverRequest == nil then lastDiscoverRequest = 0 end
        if config.discoverRequest ~= lastDiscoverRequest then
            lastDiscoverRequest = config.discoverRequest
            local dok, derr = pcall(writeDiscover)
            if not dok then log("discover error: %s", tostring(derr)) end
        end
        if lastActorRequest == nil then lastActorRequest = 0 end
        if config.actorRequest ~= lastActorRequest then
            lastActorRequest = config.actorRequest
            local aok, aerr = pcall(writeActors, "request")
            if not aok then log("actor scan error: %s", tostring(aerr)) end
        end
    end
    local ok, record = pcall(sample)
    if not ok then
        record = { schemaVersion = SCHEMA_VERSION, sessionId = sessionId, sequence = sequence,
            monotonicMs = math.floor(os.clock() * 1000), lifecycle = "unknown", errors = { tostring(record) } }
    end
    local wok, werr = pcall(writeLine, record)
    if not wok then log("write error: %s", tostring(werr)) end
end)

-- Separate fast loop: attack frames live only about 0.3 s, so 200 ms sampling is too coarse.
LoopInGameThreadWithDelay(PARRY_TICK_MS, function()
    local ok, err = pcall(parryTick)
    if not ok then log("parry error: %s", tostring(err)) end
end)

log("v%s loaded, session %s", SUITE_VERSION, sessionId)
