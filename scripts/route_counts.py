"""90 組常用起訖點各找到幾條候選路線，以及單次計算時間。寫進 docs/validation.md 的「路網」小節。"""

import collections
import sys
import time
from itertools import permutations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from routerisk.places import PLACES  # noqa: E402
from routerisk.router import find_routes, load_cached_graph  # noqa: E402

g = load_cached_graph()
counts, secs = collections.Counter(), []
for a, b in permutations(PLACES, 2):
    t = time.perf_counter()
    counts[len(find_routes(g, PLACES[a], PLACES[b]))] += 1
    secs.append(time.perf_counter() - t)
secs.sort()
print(f"節點 {len(g.node_xy):,}，邊 {len(g.u):,}")
print("候選路線條數：", {k: counts[k] for k in sorted(counts, reverse=True)})
print(f"計算時間中位數 {secs[len(secs) // 2]:.2f} 秒，最長 {secs[-1]:.2f} 秒")
