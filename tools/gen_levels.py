#!/usr/bin/env python3
"""Offcut Alley - level generator + exact solver mirror.

Design: a timber stall on a Colombian street. Neighbors bring
wordless pictogram order cards (a shelf, a bench, a loom frame)
showing the board lengths they need. Tap a board on the rack, tap a
needed piece, check the bench preview (measure twice), then SAW IT.
The remainder goes on the shared offcut rack for the next neighbor
if it is at least MIN_OFFCUT long, else it is waste. Win: every
piece of every order cut. Lose: the longest remaining piece fits
no board left on the rack.

Score: +100 per piece, +25 exact fit (remainder 0), +40 cutting
from a shared offcut, -2 per cm of waste. Stars 92/75% of the
bot score. Missions rotate waste_max / offcut_min / exact_min /
uncut_min / rack_min.

The bot (mirrored in main/model.lua - keep them in sync): exact
DFS over (rack order, remaining pieces) maximising
(mission_met, score) lexicographically. Action enumeration order
is part of the contract: distinct remaining piece lengths
descending, then boards in rack order. First best plan wins ties.

Usage: python3 tools/gen_levels.py [--check]
Writes main/levels.lua. Edit this file, never levels.lua.
"""
import os
import sys
from functools import lru_cache

MIN_OFFCUT = 30

# neighbor portrait ids and furniture pictogram ids (art/atlas)
NEIGHBORS = ["salon", "baker", "weaver", "grandma", "kid", "fisher"]
ITEMS = ["shelf", "bench", "loom", "crate", "table", "stool",
         "planter", "ladder", "toybox", "counter", "bed", "bookshelf"]

# Hand-authored levels: stock boards, then 3 orders of piece lengths.
# Slack (stock - pieces) shrinks across the game; the solver proves
# every level winnable and sets mission thresholds + star bands.
LEVELS = [
    # name, stock, orders, mission type
    ("Morning Orders", [200, 160, 140],
     [[80, 80], [60, 60], [50, 50]], "waste_max"),
    ("The Salon Shelf", [240, 150, 120],
     [[120, 90], [60, 60], [50, 40]], "offcut_min"),
    ("Bakery Bench", [260, 210, 180],
     [[130, 110], [90, 80, 60], [70, 50]], "exact_min"),
    ("Weaver's Loom", [240, 220, 200, 160],
     [[150, 90], [110, 110, 80], [70, 60, 50]], "waste_max"),
    ("Market Day", [260, 240, 220, 180],
     [[170, 120], [140, 100, 90], [80, 70, 60]], "offcut_min"),
    ("Rain Coming", [280, 260, 240, 200],
     [[180, 130], [160, 120, 100], [90, 80, 70]], "rack_min"),
    ("The Long Board", [320, 300, 280, 240],
     [[190, 140, 90], [170, 130, 80], [110, 100, 70]], "waste_max"),
    ("Three Neighbors", [340, 320, 300, 260],
     [[200, 150, 100], [180, 140, 90], [120, 110, 80]], "exact_min"),
    ("Tight Timber", [360, 340, 320, 280],
     [[210, 160, 110], [190, 150, 100], [130, 120, 90]], "offcut_min"),
    ("Fiesta Week", [360, 340, 320, 300, 120],
     [[210, 160, 110, 70], [190, 150, 90], [130, 120, 80]], "uncut_min"),
    ("Sawdust Season", [360, 340, 320, 300, 280],
     [[230, 180, 130, 90], [210, 170, 120], [150, 140, 110]], "waste_max"),
    ("Alley Festival", [360, 360, 340, 340, 320],
     [[230, 180, 130, 90], [210, 170, 120, 80], [150, 140, 110]],
     "exact_min"),
]


def solve(stock, orders, mission=None):
    """Exact solver via subset DP over per-board cut chains.

    Equivalence: every play sequence partitions the pieces into one
    chain per stock board (first cut from stock, later cuts from
    its offcut remainder). Cutting a chain in descending piece
    order never scraps mid-chain (intermediate remainder is at
    least the smallest remaining piece, >= 40 > MIN_OFFCUT), so the
    outcome depends only on the partition + board assignment:
      exact      = chains whose sum equals the board length
      waste      = sum of final remainders in (0, MIN_OFFCUT)
      offcut_cuts= pieces - nonempty chains
      uncut      = empty chains
      rack_max   = largest final remainder >= MIN_OFFCUT
    DP over (board index, piece mask) with a Pareto frontier of
    tally vectors (score, waste, exact, offcuts, uncut, rack_max);
    dominance pruning is safe for every mission type. Enumeration
    order is part of the contract with the Lua bot: boards in stock
    order, submasks of the remaining pieces in decreasing numeric
    order, pieces indexed by descending length. Objective:
    lexicographic (mission_met, score), first best wins ties.
    Plan steps: (piece, board_len, is_offcut) per cut, chains in
    board order, pieces descending within a chain.
    """
    pieces = sorted((p for o in orders for p in o), reverse=True)
    P = len(pieces)
    subset_sum = [0] * (1 << P)
    subset_cnt = [0] * (1 << P)
    for mask in range(1, 1 << P):
        lsb = mask & (-mask)
        bit = lsb.bit_length() - 1
        prev = mask ^ lsb
        subset_sum[mask] = subset_sum[prev] + pieces[bit]
        subset_cnt[mask] = subset_cnt[prev] + 1

    def mission_met(t):
        if mission is None:
            return 1
        mtype, thr = mission
        _, waste, exact, offcuts, uncut, rack_max = t
        if mtype == "waste_max":
            return 1 if waste <= thr else 0
        if mtype == "offcut_min":
            return 1 if offcuts >= thr else 0
        if mtype == "exact_min":
            return 1 if exact >= thr else 0
        if mtype == "uncut_min":
            return 1 if uncut >= thr else 0
        if mtype == "rack_min":
            return 1 if rack_max >= thr else 0
        return 1

    def dominates(a, b):
        # a at least as good as b on every tally, better somewhere
        return (a[0] >= b[0] and a[1] <= b[1] and a[2] >= b[2]
                and a[3] >= b[3] and a[4] >= b[4] and a[5] >= b[5]
                and a != b)

    # frontier[mask] = list of (tallies, assignment tuple of submasks)
    frontier = {0: [((0, 0, 0, 0, 0, 0), ())]}
    states = 0
    for board in stock:
        new_frontier = {}
        for mask, entries in frontier.items():
            remaining = ((1 << P) - 1) ^ mask
            sub = remaining
            while True:
                if subset_sum[sub] <= board:
                    rem = board - subset_sum[sub]
                    if sub == 0:
                        d = (0, 0, 0, 0, 1, 0)
                    else:
                        exact = 1 if rem == 0 else 0
                        waste = rem if 0 < rem < MIN_OFFCUT else 0
                        offcuts = subset_cnt[sub] - 1
                        rack = rem if rem >= MIN_OFFCUT else 0
                        gain = (100 * subset_cnt[sub] + 25 * exact
                                + 40 * offcuts - 2 * waste)
                        d = (gain, waste, exact, offcuts, 0, rack)
                    for tallies, assign in entries:
                        cand = (tallies[0] + d[0], tallies[1] + d[1],
                                tallies[2] + d[2], tallies[3] + d[3],
                                tallies[4] + d[4],
                                max(tallies[5], d[5]))
                        key = mask | sub
                        lst = new_frontier.setdefault(key, [])
                        states += 1
                        if any(dominates(t, cand) or t == cand
                               for t, _ in lst):
                            continue
                        lst[:] = [(t, a) for t, a in lst
                                  if not dominates(cand, t)]
                        lst.append((cand, assign + (sub,)))
                if sub == 0:
                    break
                sub = (sub - 1) & remaining
        frontier = new_frontier
        if not frontier:
            return None
    full = (1 << P) - 1
    entries = frontier.get(full)
    if not entries:
        return None
    best = None
    for tallies, assign in entries:
        if best is None:
            best = (tallies, assign)
        else:
            ma, mb = mission_met(tallies), mission_met(best[0])
            if ma > mb or (ma == mb and tallies[0] > best[0][0]):
                best = (tallies, assign)
    tallies, assign = best
    plan = []
    for board, sub in zip(stock, assign):
        chain = sorted((pieces[i] for i in range(P) if sub >> i & 1),
                       reverse=True)
        cur = board
        for k, piece in enumerate(chain):
            plan.append((piece, cur, 1 if k > 0 else 0))
            cur -= piece
    return {
        "score": tallies[0], "waste": tallies[1], "exact": tallies[2],
        "offcut_cuts": tallies[3], "uncut": tallies[4],
        "rack_max": tallies[5], "plan": tuple(plan),
        "mission_met": mission_met(tallies), "pieces": P,
        "states": states,
    }


def greedy(stock, orders):
    """First-fit decreasing baseline: how wasteful careless play is."""
    rack = [(ln, 0) for ln in stock]
    pieces = sorted((p for o in orders for p in o), reverse=True)
    waste = 0
    for piece in pieces:
        for i, (blen, is_off) in enumerate(rack):
            if blen >= piece:
                rem = blen - piece
                del rack[i]
                if rem >= MIN_OFFCUT:
                    rack.append((rem, 1))
                elif rem > 0:
                    waste += rem
                break
        else:
            return None  # stuck
    return waste


def mission_for(mtype, opt):
    """Threshold with human slack, derived from the optimal tallies."""
    if mtype == "waste_max":
        thr = opt["waste"] + 30
        return thr, "Waste no more than %d cm" % thr
    if mtype == "offcut_min":
        thr = max(1, opt["offcut_cuts"] - 1)
        return thr, ("Reuse 1 shared offcut" if thr == 1
                     else "Reuse %d shared offcuts" % thr)
    if mtype == "exact_min":
        thr = max(1, opt["exact"] - 1)
        return thr, ("Make 1 exact fit" if thr == 1
                     else "Make %d exact fits" % thr)
    if mtype == "uncut_min":
        return 1, "Leave one stock board uncut"
    if mtype == "rack_min":
        thr = max(40, opt["rack_max"] - 20)
        return thr, "Leave a %d cm offcut for the street" % thr
    raise ValueError(mtype)


def build_levels():
    out = []
    for i, (name, stock, orders, mtype) in enumerate(LEVELS):
        opt = solve(stock, orders)
        assert opt, "level %d unsolvable" % (i + 1)
        thr, text = mission_for(mtype, opt)
        bot = solve(stock, orders, (mtype, thr))
        if not bot or not bot["mission_met"]:
            print("WARN level %d mission %s infeasible (opt=%s)"
                  % (i + 1, mtype, opt))
            bot = opt
            bot["mission_met"] = 0
        g = greedy(stock, orders)
        out.append({
            "number": i + 1, "name": name, "stock": stock,
            "orders": orders, "mission_type": mtype,
            "mission_thr": thr, "mission_text": text,
            "bot": bot, "opt": opt, "greedy_waste": g,
            "slack": sum(stock) - sum(p for o in orders for p in o),
            "s3": int(bot["score"] * 0.92), "s2": int(bot["score"] * 0.75),
        })
    return out


def lua_levels(levels):
    lines = []
    lines.append("-- Offcut Alley: level definitions. GENERATED by")
    lines.append("-- tools/gen_levels.py - do not hand-edit; edit the")
    lines.append("-- generator and re-run it. A timber stall on a")
    lines.append("-- Colombian street: neighbors bring wordless")
    lines.append("-- pictogram order cards, you cut boards to length,")
    lines.append("-- and offcuts go on the shared rack for the next")
    lines.append("-- neighbor. Measure twice, cut once.")
    lines.append("-- Score: +100 per piece, +25 exact fit, +40 per")
    lines.append("-- shared-offcut cut, -2 per cm of waste.")
    lines.append("-- Stars 92/75% of the bot score.")
    lines.append("local M = {}")
    lines.append("")
    lines.append("M.MIN_OFFCUT = %d" % MIN_OFFCUT)
    lines.append("")
    for lv in levels:
        n = lv["number"]
        lines.append("M.LEVELS_%d = {" % n)
        lines.append('  number = %d, name = "%s",' % (n, lv["name"]))
        lines.append('  mission = { type = "%s", thr = %d, text = "%s" },'
                     % (lv["mission_type"], lv["mission_thr"],
                        lv["mission_text"]))
        lines.append("  stars = { s2 = %d, s3 = %d },"
                     % (lv["s2"], lv["s3"]))
        lines.append("  bot_score = %d," % lv["bot"]["score"])
        lines.append("  stock = { %s },"
                     % ", ".join(str(x) for x in lv["stock"]))
        lines.append("  orders = {")
        for j, order in enumerate(lv["orders"]):
            neighbor = NEIGHBORS[(n + j) % len(NEIGHBORS)]
            item = ITEMS[(n * 2 + j) % len(ITEMS)]
            lines.append(
                '    { neighbor = "%s", item = "%s", pieces = { %s } },'
                % (neighbor, item, ", ".join(str(x) for x in order)))
        lines.append("  },")
        lines.append("}")
        lines.append("")
    lines.append("M.LEVELS = {")
    for lv in levels:
        lines.append("  M.LEVELS_%d," % lv["number"])
    lines.append("}")
    lines.append("")
    lines.append("function M.level_def(n)")
    lines.append("  local d = M.LEVELS[n]")
    lines.append("  return {")
    lines.append("    number = d.number, name = d.name,")
    lines.append("    mission = d.mission, stars = d.stars,")
    lines.append("    bot_score = d.bot_score,")
    lines.append("    stock = d.stock, orders = d.orders,")
    lines.append("  }")
    lines.append("end")
    lines.append("")
    lines.append("-- Endless: wave k reuses the level template")
    lines.append("-- ((k-1) % 12) + 1 with the orders rotated by the")
    lines.append("-- wave, so every wave is a proven-solvable set of")
    lines.append("-- orders in a fresh order. 3 failed waves end the run.")
    lines.append("function M.endless_def(wave)")
    lines.append("  local t = M.level_def(((wave - 1) % 12) + 1)")
    lines.append("  t.number = wave")
    lines.append('  t.name = "Street Wave " .. wave')
    lines.append("  t.endless = true")
    lines.append("  local rot = (wave - 1) % #t.orders")
    lines.append("  if rot > 0 then")
    lines.append("    local os_ = {}")
    lines.append("    for i = 1, #t.orders do")
    lines.append("      os_[i] = t.orders[((i + rot - 1) % #t.orders) + 1]")
    lines.append("    end")
    lines.append("    t.orders = os_")
    lines.append("  end")
    lines.append("  return t")
    lines.append("end")
    lines.append("")
    lines.append("return M")
    lines.append("")
    return "\n".join(lines)


def main():
    levels = build_levels()
    print("%-4s %-18s %5s %5s %6s %6s %6s %6s %7s  %s" % (
        "Lv", "Name", "Slack", "Waste", "Greedy", "Exact", "Offcut",
        "Score", "States", "Mission"))
    for lv in levels:
        b = lv["bot"]
        print("%-4d %-18s %5d %5d %6s %6d %6d %6d %7d  %s" % (
            lv["number"], lv["name"], lv["slack"], b["waste"],
            lv["greedy_waste"], b["exact"], b["offcut_cuts"],
            b["score"], b["states"], lv["mission_text"]))
    if "--check" in sys.argv:
        print("check only, levels.lua not written")
        return
    proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(proj, "main", "levels.lua")
    with open(path, "w") as f:
        f.write(lua_levels(levels))
    print("wrote", path)


if __name__ == "__main__":
    main()
