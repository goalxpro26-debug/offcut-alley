-- Offcut Alley: pure game model. No GUI, no Defold APIs - the GUI
-- and the autoplay bot both drive through this module.
--
-- A timber stall on a Colombian street. Neighbors bring wordless
-- pictogram order cards showing the board lengths they need. Tap a
-- board on the rack, tap a needed piece, check the bench preview
-- (measure twice), then SAW IT. The remainder goes on the shared
-- offcut rack for the next neighbor if it is at least MIN_OFFCUT
-- long, else it is waste. Win: every piece of every order cut.
-- Lose: the longest remaining piece fits no board on the rack.
--
-- Score: +100 per piece, +25 exact fit, +40 per shared-offcut
-- cut, -2 per cm of waste. Stars from the Python mirror
-- thresholds in levels.lua. Missions rotate waste_max /
-- offcut_min / exact_min / uncut_min / rack_min.
--
-- The bot (mirrored in tools/gen_levels.py - keep them in sync):
-- exact subset DP over per-board cut chains. Every play sequence
-- partitions the pieces into one chain per stock board (first cut
-- from stock, later cuts from its offcut remainder), and cutting
-- a chain in descending piece order never scraps mid-chain, so
-- the outcome depends only on the partition + board assignment.
-- DP over (board index, piece mask) with a Pareto frontier of
-- tally vectors; objective is lexicographic (mission_met, score).
local levels = require("main.levels")

local M = {}

M.BOT_STEP = 0.22 -- seconds of wall time between bot cuts
M.MIN_OFFCUT = levels.MIN_OFFCUT or 30

local function copy_rack(rack)
  local out = {}
  for i, b in ipairs(rack) do
    out[i] = { len = b.len, offcut = b.offcut }
  end
  return out
end

local function copy_done(orders)
  local out = {}
  for i, o in ipairs(orders) do
    out[i] = {}
    for j, p in ipairs(o.pieces) do out[i][j] = p.done end
  end
  return out
end

function M.new(def, wave)
  local s = {
    def = def,
    wave = wave or 0,
    rack = {},
    orders = {},
    sel_board = nil,
    sel_piece = nil, -- { order = i, piece = j }
    cuts = 0,
    waste = 0,
    exact = 0,
    offcut_cuts = 0,
    pieces_done = 0,
    pieces_total = 0,
    over = false,
    won = false,
    reason = nil,
    stars = 0,
    mission_ok = false,
    events = {},
    undo_stack = {},
    bot_plan = nil,
    bot_idx = 1,
    last_bot_wall = nil,
  }
  for i, len in ipairs(def.stock) do
    s.rack[i] = { len = len, offcut = false }
  end
  for i, o in ipairs(def.orders) do
    local order = { neighbor = o.neighbor, item = o.item, pieces = {} }
    for j, len in ipairs(o.pieces) do
      order.pieces[j] = { len = len, done = false }
      s.pieces_total = s.pieces_total + 1
    end
    s.orders[i] = order
  end
  return s
end

function M.score_for(s)
  return s.pieces_done * 100 + s.exact * 25 + s.offcut_cuts * 40
    - s.waste * 2
end

function M.stars_for(s)
  local st = s.def.stars or {}
  local sc = M.score_for(s)
  if sc >= (st.s3 or 1e9) then return 3 end
  if sc >= (st.s2 or 1e9) then return 2 end
  return 1
end

-- Tallies that only exist at the end: uncut stock boards and the
-- biggest offcut left on the rack for the street.
local function end_tallies(s)
  local uncut, rack_max = 0, 0
  for _, b in ipairs(s.rack) do
    if b.offcut then
      if b.len > rack_max then rack_max = b.len end
    else
      uncut = uncut + 1
    end
  end
  return uncut, rack_max
end

local function mission_met(s)
  local m = s.def.mission
  if not m then return true end
  if m.type == "waste_max" then return s.waste <= m.thr end
  if m.type == "offcut_min" then return s.offcut_cuts >= m.thr end
  if m.type == "exact_min" then return s.exact >= m.thr end
  local uncut, rack_max = end_tallies(s)
  if m.type == "uncut_min" then return uncut >= m.thr end
  if m.type == "rack_min" then return rack_max >= m.thr end
  return true
end

function M.max_remaining(s)
  local mx = 0
  for _, o in ipairs(s.orders) do
    for _, p in ipairs(o.pieces) do
      if not p.done and p.len > mx then mx = p.len end
    end
  end
  return mx
end

function M.max_board(s)
  local mx = 0
  for _, b in ipairs(s.rack) do
    if b.len > mx then mx = b.len end
  end
  return mx
end

local function finish(s, won, reason)
  s.over = true
  s.won = won
  s.reason = reason
  s.stars = won and M.stars_for(s) or 0
  s.mission_ok = won and mission_met(s) or false
  s.events[#s.events + 1] = won and "win" or "lose"
end

local function check_end(s)
  if s.over then return end
  if s.pieces_done >= s.pieces_total then
    finish(s, true, nil)
    return
  end
  local need = M.max_remaining(s)
  if need > M.max_board(s) then
    finish(s, false,
      "No board left fits the " .. need .. " cm piece.")
  end
end

-- Preview the selected cut: returns remainder, kind where kind is
-- "exact" | "offcut" | "waste" | "tooshort" | nil (no selection).
function M.preview(s)
  if not s.sel_board or not s.sel_piece then return nil, nil end
  local board = s.rack[s.sel_board]
  local piece = s.orders[s.sel_piece.order].pieces[s.sel_piece.piece]
  if not board or not piece or piece.done then return nil, nil end
  local rem = board.len - piece.len
  if rem < 0 then return rem, "tooshort" end
  if rem == 0 then return rem, "exact" end
  if rem >= M.MIN_OFFCUT then return rem, "offcut" end
  return rem, "waste"
end

function M.select_board(s, i)
  if s.over or not s.rack[i] then return false, "no_board" end
  s.sel_board = i
  s.events[#s.events + 1] = "select"
  return true
end

function M.select_piece(s, oi, pi)
  if s.over then return false, "over" end
  local order = s.orders[oi]
  if not order or not order.pieces[pi] or order.pieces[pi].done then
    return false, "no_piece"
  end
  s.sel_piece = { order = oi, piece = pi }
  s.events[#s.events + 1] = "select"
  return true
end

local function snapshot(s)
  return {
    rack = copy_rack(s.rack),
    done = copy_done(s.orders),
    cuts = s.cuts, waste = s.waste, exact = s.exact,
    offcut_cuts = s.offcut_cuts, pieces_done = s.pieces_done,
  }
end

function M.undo(s)
  if s.over then return false, "over" end
  local snap = table.remove(s.undo_stack)
  if not snap then return false, "empty" end
  s.rack = snap.rack
  for i, o in ipairs(s.orders) do
    for j, p in ipairs(o.pieces) do p.done = snap.done[i][j] end
  end
  s.cuts, s.waste, s.exact = snap.cuts, snap.waste, snap.exact
  s.offcut_cuts, s.pieces_done = snap.offcut_cuts, snap.pieces_done
  s.sel_board, s.sel_piece = nil, nil
  s.bot_plan = nil -- any bot plan is stale after a manual undo
  s.events[#s.events + 1] = "undo"
  return true
end

-- Cut the selected piece from the selected board.
-- Returns ok, err, info { piece, board_len, was_offcut, remainder,
-- kind, order_done }.
function M.saw(s)
  if s.over then return false, "over" end
  local rem, kind = M.preview(s)
  if not kind then return false, "no_selection" end
  if kind == "tooshort" then
    s.events[#s.events + 1] = "refuse"
    return false, "tooshort"
  end
  s.undo_stack[#s.undo_stack + 1] = snapshot(s)
  if #s.undo_stack > 24 then table.remove(s.undo_stack, 1) end
  local bi = s.sel_board
  local board = s.rack[bi]
  local order = s.orders[s.sel_piece.order]
  local piece = order.pieces[s.sel_piece.piece]
  local info = {
    piece = piece.len, board_len = board.len,
    was_offcut = board.offcut, remainder = rem, kind = kind,
    order = s.sel_piece.order,
  }
  piece.done = true
  s.pieces_done = s.pieces_done + 1
  s.cuts = s.cuts + 1
  if board.offcut then s.offcut_cuts = s.offcut_cuts + 1 end
  if kind == "exact" then s.exact = s.exact + 1 end
  if kind == "waste" then s.waste = s.waste + rem end
  table.remove(s.rack, bi)
  if kind == "offcut" then
    s.rack[#s.rack + 1] = { len = rem, offcut = true }
  end
  s.sel_board, s.sel_piece = nil, nil
  if not s._bot_cutting then s.bot_plan = nil end
  s.events[#s.events + 1] = "cut"
  if kind == "exact" then s.events[#s.events + 1] = "exact" end
  if kind == "offcut" then s.events[#s.events + 1] = "offcut" end
  if kind == "waste" then s.events[#s.events + 1] = "waste" end
  local order_done = true
  for _, p in ipairs(order.pieces) do
    if not p.done then order_done = false end
  end
  info.order_done = order_done
  s.last_cut = info
  if order_done then s.events[#s.events + 1] = "order_done" end
  check_end(s)
  return true, nil, info
end

-- ------------------------------------------------------------ bot --
-- Exact subset DP, mirrored in tools/gen_levels.py. Tallies vector:
-- { score, waste, exact, offcuts, uncut, rack_max }.

local function mission_met_tallies(def, t)
  local m = def.mission
  if not m then return 1 end
  if m.type == "waste_max" then return t[2] <= m.thr and 1 or 0 end
  if m.type == "offcut_min" then return t[4] >= m.thr and 1 or 0 end
  if m.type == "exact_min" then return t[3] >= m.thr and 1 or 0 end
  if m.type == "uncut_min" then return t[5] >= m.thr and 1 or 0 end
  if m.type == "rack_min" then return t[6] >= m.thr and 1 or 0 end
  return 1
end

local function dominates(a, b)
  if a[1] < b[1] or a[2] > b[2] or a[3] < b[3] or a[4] < b[4]
      or a[5] < b[5] or a[6] < b[6] then
    return false
  end
  return not (a[1] == b[1] and a[2] == b[2] and a[3] == b[3]
    and a[4] == b[4] and a[5] == b[5] and a[6] == b[6])
end

local function tallies_equal(a, b)
  return a[1] == b[1] and a[2] == b[2] and a[3] == b[3]
    and a[4] == b[4] and a[5] == b[5] and a[6] == b[6]
end

-- Solve from an arbitrary rack + remaining pieces. Rack boards
-- carry their kind: a chain on an offcut board earns the offcut
-- bonus on every cut including the first, and only stock boards
-- count as uncut. Returns a plan: list of
-- { piece, board_len, is_offcut } steps in execution order
-- (chains in board order, pieces descending within a chain),
-- or nil when the position is unsolvable.
function M.solve_from(def, rack, piece_lengths)
  local pieces = {}
  for _, len in ipairs(piece_lengths) do pieces[#pieces + 1] = len end
  table.sort(pieces, function(a, b) return a > b end)
  local P = #pieces
  local FULL = bit.lshift(1, P) - 1
  local subset_sum, subset_cnt = {}, {}
  subset_sum[0], subset_cnt[0] = 0, 0
  for mask = 1, FULL do
    local lsb = bit.band(mask, -mask)
    local bit_i = 0
    local v = lsb
    while v > 1 do v = bit.rshift(v, 1); bit_i = bit_i + 1 end
    local prev = mask - lsb
    subset_sum[mask] = subset_sum[prev] + pieces[bit_i + 1]
    subset_cnt[mask] = subset_cnt[prev] + 1
  end
  -- frontier[mask] = list of { tallies, assign } where assign is a
  -- list of submasks, one per processed board.
  local frontier = { [0] = { { { 0, 0, 0, 0, 0, 0 }, {} } } }
  for _, rboard in ipairs(rack) do
    local board = rboard.len
    local new_frontier = {}
    for mask, entries in pairs(frontier) do
      local remaining = FULL - mask
      local sub = remaining
      while true do
        if subset_sum[sub] <= board then
          local rem = board - subset_sum[sub]
          local d
          if sub == 0 then
            d = { 0, 0, 0, 0, rboard.offcut and 0 or 1, 0 }
          else
            local exact = rem == 0 and 1 or 0
            local waste = (rem > 0 and rem < M.MIN_OFFCUT) and rem or 0
            local offcuts = subset_cnt[sub]
              - (rboard.offcut and 0 or 1)
            local rack = rem >= M.MIN_OFFCUT and rem or 0
            local gain = 100 * subset_cnt[sub] + 25 * exact
              + 40 * offcuts - 2 * waste
            d = { gain, waste, exact, offcuts, 0, rack }
          end
          for _, entry in ipairs(entries) do
            local t = entry[1]
            local cand = {
              t[1] + d[1], t[2] + d[2], t[3] + d[3],
              t[4] + d[4], t[5] + d[5], math.max(t[6], d[6]),
            }
            local key = mask + sub
            local lst = new_frontier[key]
            if not lst then lst = {}; new_frontier[key] = lst end
            local dominated = false
            for _, e in ipairs(lst) do
              if dominates(e[1], cand) or tallies_equal(e[1], cand) then
                dominated = true
                break
              end
            end
            if not dominated then
              local kept = {}
              for _, e in ipairs(lst) do
                if not dominates(cand, e[1]) then
                  kept[#kept + 1] = e
                end
              end
              local assign = {}
              for i, a in ipairs(entry[2]) do assign[i] = a end
              assign[#assign + 1] = sub
              kept[#kept + 1] = { cand, assign }
              new_frontier[key] = kept
            end
          end
        end
        if sub == 0 then break end
        sub = bit.band(sub - 1, remaining)
      end
    end
    frontier = new_frontier
  end
  local entries = frontier[FULL]
  if not entries then return nil end
  local best = nil
  for _, entry in ipairs(entries) do
    if not best then
      best = entry
    else
      local ma = mission_met_tallies(def, entry[1])
      local mb = mission_met_tallies(def, best[1])
      if ma > mb or (ma == mb and entry[1][1] > best[1][1]) then
        best = entry
      end
    end
  end
  local plan = {}
  for bi, sub in ipairs(best[2]) do
    local chain = {}
    for i = 1, P do
      if bit.band(sub, bit.lshift(1, i - 1)) ~= 0 then
        chain[#chain + 1] = pieces[i]
      end
    end
    table.sort(chain, function(a, b) return a > b end)
    local cur = rack[bi].len
    for k, piece in ipairs(chain) do
      plan[#plan + 1] = {
        piece = piece, board_len = cur,
        is_offcut = rack[bi].offcut or k > 1,
      }
      cur = cur - piece
    end
  end
  return plan
end

-- Solve the level from scratch (full stock, all pieces).
function M.solve(def)
  local rack, pieces = {}, {}
  for i, len in ipairs(def.stock) do
    rack[i] = { len = len, offcut = false }
  end
  for _, o in ipairs(def.orders) do
    for _, len in ipairs(o.pieces) do pieces[#pieces + 1] = len end
  end
  return M.solve_from(def, rack, pieces)
end

local function replan(s)
  local pieces = {}
  for _, o in ipairs(s.orders) do
    for _, p in ipairs(o.pieces) do
      if not p.done then pieces[#pieces + 1] = p.len end
    end
  end
  s.bot_plan = M.solve_from(s.def, s.rack, pieces) or {}
  s.bot_idx = 1
end

-- Execute one bot step: select the matching board + piece, saw.
-- Replans from the current position whenever the plan is missing
-- or no longer matches the rack (manual cuts, undo).
local function bot_step(s)
  if not s.bot_plan then replan(s) end
  local step = s.bot_plan[s.bot_idx]
  if not step then return end
  -- Find the first rack board matching (len, kind).
  local bi = nil
  for i, b in ipairs(s.rack) do
    if b.len == step.board_len and b.offcut == step.is_offcut then
      bi = i
      break
    end
  end
  -- Find the first undone piece of this length.
  local oi, pi = nil, nil
  for i, o in ipairs(s.orders) do
    for j, p in ipairs(o.pieces) do
      if not p.done and p.len == step.piece then
        oi, pi = i, j
        break
      end
    end
    if oi then break end
  end
  if not bi or not oi then
    replan(s)
    return
  end
  M.select_board(s, bi)
  M.select_piece(s, oi, pi)
  s._bot_cutting = true
  local ok = M.saw(s)
  s._bot_cutting = false
  if ok then s.bot_idx = s.bot_idx + 1 end
end

-- Called every frame by the GUI. wall_elapsed is wall-clock seconds
-- since level start (excluding paused time); the bot paces its
-- cuts on wall time so headless low-FPS runs still finish.
function M.update(s, wall_elapsed, autoplay, _inputs)
  if s.over then return end
  if autoplay then
    if not s.last_bot_wall
        or wall_elapsed - s.last_bot_wall >= M.BOT_STEP then
      s.last_bot_wall = wall_elapsed
      bot_step(s)
    end
  end
end

return M
