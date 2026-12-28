"""Parts lists, into hardware/parts: one per board, one LCSC order for a single synth with leftovers taken out, one list of the
leftovers to count first, and what LCSC doesn't sell for this. Prices and stock are read from LCSC on the day; --offline skips them."""
import csv, json, os, re, sys, urllib.request
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
import control_board, main_board
from paths import GEN, HW

OUT = os.path.join(HW, "parts")
BOARDS = {"main": main_board.BOARD, "control": control_board.BOARD}
REFLOW_BY_HAND = {"470n_film", "47u", "100u", "HEADER40", "SOCKET40", "PINS2", "PINS5", "POT10k", "POT50k", "POT2x50k", "ENCODER", "SLIDER", "JACK", "OLED"}
OTHER = [("4", "M3 female-female spacer, 11 mm long, 5.5 mm across", "Between the two boards"),
         ("8", "M3 x 6 mm screw, head up to 6 mm across", "Spacers, from both sides"),
         ("4", "M3 x 12 mm countersunk screw", "Case, from below"),
         ("4", "M3 heat-set insert, 4 mm long, for a 4.0 mm hole", "Case lid"),
         ("4", "Stick-on rubber foot, 8 to 10 mm across", "Case base"),
         ("7", "2.54 mm pin header, pins", "J4 (2 pins) and J5 (5 pins) on the main board, cut from a strip"),
         ("1", "4-pin 2.54 mm header", "Display; often in the bag with the module"),
         ("1", "Main board, 100 x 100 mm, 4 layers, 1.6 mm", "hardware/fab/main_gerbers.zip; five is the usual minimum"),
         ("1", "Control board, 235 x 142 mm, 2 layers, 1.6 mm", "hardware/fab/control_gerbers.zip; five is the usual minimum"),
         ("2", "Paste stencil, 0.12 mm steel", "Main board: underside only. Control board: front only. Or one for both: hardware/fab/stencil_both_boards.zip")]


def refkey(r):
    m = re.match(r"([A-Z]+)(\d+)", r); return m[1], int(m[2])


def write(name, head, rows):
    with open(os.path.join(OUT, name), "w", newline="\n", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(head); w.writerows(rows)


def lookup(code):
    for _ in range(3):
        try:
            q = urllib.request.Request("https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="+code, headers={"User-Agent": "Mozilla/5.0"})
            return code, json.load(urllib.request.urlopen(q, timeout=15))["result"]
        except OSError:
            pass
    return code, None


def main():
    os.makedirs(OUT, exist_ok=True)
    need, info = Counter(), {}
    for name, board in BOARDS.items():
        groups = OrderedDict()
        for p in board.parts:
            if p["kind"] in ("TP", "HOLE"):
                continue
            how = "by hand, last: supply link" if p["desc"] == "Section link" else "by hand" if p["kind"] in REFLOW_BY_HAND else "hot plate"
            v = p["mpn"] if p["kind"] in ("BUTTON", "TINYBTN", "JACK", "POT10k", "POT50k", "POT2x50k", "HEADER40", "SOCKET40", "LED") else p["value"]
            groups.setdefault((v or p["kind"], p["fp"].split(":")[1], p["lcsc"] or "", p["mpn"], how), []).append(p["ref"])
            if p["lcsc"]:
                need[p["lcsc"]] += 1; info[p["lcsc"]] = p
        write(f"bom_{name}.csv", ["Qty", "References", "Value", "Footprint", "LCSC", "MPN", "Soldering"],
              [[len(r), " ".join(sorted(r, key=refkey)), v, fp, l, mpn, how] for (v, fp, l, mpn, how), r in sorted(groups.items(), key=lambda g: refkey(min(g[1], key=refkey)))])
    left = {r["LCSC"]: int(r["Expected left"]) for r in csv.DictReader(open(os.path.join(GEN, "leftovers.csv")))}
    write("leftovers_to_count.csv", ["LCSC", "MPN", "Value", "Needed", "Expected left", "Buy"],
          [[k, info[k]["mpn"], info[k]["value"], need[k], left[k], max(0, need[k]-left[k])] for k in sorted(left, key=lambda k: left[k]-need[k])])
    buy = {k: q-left.get(k, 0) for k, q in need.items() if q > left.get(k, 0)}
    found = {} if "--offline" in sys.argv else dict(ThreadPoolExecutor(8).map(lookup, buy))
    rows, total, short = [], 0.0, []
    for k, q in buy.items():
        r, p = found.get(k), info[k]
        if not r:
            rows.append([k, p["mpn"], p["kind"] if p["kind"] != "R" else p["value"], q, q, "", "", ""]); continue
        step = r["split"] or 1
        n = max(r["minBuyNumber"], -(-q//step)*step)
        price = float(([x for x in r["productPriceList"] if x["ladder"] <= n] or r["productPriceList"][:1])[-1]["usdPrice"])
        total += n*price
        if r["stockNumber"] < n:
            short.append(k+" "+p["mpn"])
        rows.append([k, r["productModel"], p["value"] or p["kind"], q, n, price, round(n*price, 2), r["stockNumber"]])
    write("order_LCSC.csv", ["LCSC Part Number", "MPN", "Value", "Needed", "Order qty", "Unit USD", "Line USD", "Stock"], sorted(rows, key=lambda r: -(r[6] or 0)))
    write("other_parts.csv", ["Qty", "Item", "For"], OTHER)
    print(f"{sum(need.values())} parts, {len(buy)} lines to buy, USD {total:.2f}; not enough stock: {short or 'none'}")
    if set(buy)-{k for k, v in found.items() if v} and "--offline" not in sys.argv:
        raise SystemExit("no price for "+", ".join(set(buy)-{k for k, v in found.items() if v}))


if __name__ == "__main__":
    main()
