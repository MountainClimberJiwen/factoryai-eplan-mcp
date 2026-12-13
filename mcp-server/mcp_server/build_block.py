import sys, os, json
root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, root)

from eplan_connection import get_manager
from api.actions import target, fixtures, live, schematic, ops, terminals_live

m = get_manager()
if not m.connected:
    print("connect:", json.dumps(m.connect("localhost", "49152"), ensure_ascii=False))

elk = os.path.join(fixtures.SCRATCH_ROOT, "DemoStation_Persist.elk")
target.set_target(elk)

# 1. new page +ST/3
pg = schematic.live_create_page(location="ST", counter=3, page_type="CircuitSingleLine")
print("CREATE PAGE:", json.dumps(pg.get("results", pg), ensure_ascii=False))
page = pg.get("results", pg).get("page") or pg.get("page")
if not page:
    raise SystemExit("no page created")

# geometry (mm, y up; 4mm grid)
box_x, box_y, box_w, box_h = 100, 228, 200, 64
top = [(140, "L", "1"), (200, "N", "2"), (260, "PE", "3")]
bottom = [(120, "L", "4"), (156, "L", "5"), (192, "L", "6"),
          (228, "N", "7"), (264, "N", "8"), (292, "N", "9")]

operations = []
# enclosure box
operations.append({"op": "rect", "library": "SPECIAL", "symbol": "PANP",
                   "x": box_x, "y": box_y, "width": box_w, "height": box_h})

# terminals: top incoming row, bottom outgoing row
for x, lab, num in top:
    operations.append({"op": "place", "library": "IEC_symbol", "symbol": "X2_1", "variant": 0,
                       "x": x, "y": 220, "tag": "=+ST-X2:%s" % num, "snap": True})
for x, lab, num in bottom:
    operations.append({"op": "place", "library": "IEC_symbol", "symbol": "X2_1", "variant": 0,
                       "x": x, "y": 172, "tag": "=+ST-X2:%s" % num, "snap": True})

# leads: top row up out of the box, bottom row down out of the box
for x, _, _ in top:
    operations.append({"op": "line", "x1": x, "y1": 222, "x2": x, "y2": 242})
for x, _, _ in bottom:
    operations.append({"op": "line", "x1": x, "y1": 170, "x2": x, "y2": 150})

# free texts
operations.append({"op": "text", "x": 80, "y": 234, "text": "VF4", "height": 4.0})
operations.append({"op": "text", "x": 186, "y": 196, "text": "T072-20", "height": 3.5})
for x, lab, _ in top:
    operations.append({"op": "text", "x": x - 4, "y": 230, "text": lab, "height": 3.0})
for x, lab, _ in bottom:
    operations.append({"op": "text", "x": x - 4, "y": 176, "text": lab, "height": 3.0})
operations.append({"op": "text", "x": 112, "y": 142, "text": "L20", "height": 3.0})
operations.append({"op": "text", "x": 220, "y": 142, "text": "N20", "height": 3.0})
operations.append({"op": "text", "x": 306, "y": 180, "text": "2.5mm²", "height": 3.0})

batch = ops.live_batch(page, operations, read_back=True)
res = batch.get("results", batch)
print("BATCH success:", res.get("success"), "failed:", res.get("failed"),
      "stoppedAt:", res.get("stoppedAt"))
for op in res.get("ops", []):
    if not op.get("success", True):
        print("  OP FAIL:", op.get("index"), op.get("error"))

# strip definition (unplaced) with the block description
strip = terminals_live.live_set_terminal_strip_definition(
    strip="=+ST-X2", text="电源端子排 VF4", page=None)
print("STRIP DEF:", json.dumps(strip.get("results", strip), ensure_ascii=False))

# readback
strips = terminals_live.live_terminal_strips(contains="X2")
print("STRIPS:", json.dumps(strips.get("results", strips), ensure_ascii=False))

found = ops.live_find_placements(page, contains="X2", limit=50)
print("PLACEMENTS:", json.dumps(found.get("results", found), ensure_ascii=False)[:1500])

out = {"page": page, "batch": res, "strip": strip.get("results", strip),
       "strips": strips.get("results", strips), "found": found.get("results", found)}
with open(os.path.join(fixtures.SCRATCH_ROOT, "block_build.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print("WROTE block_build.json")
