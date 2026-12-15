"""報告圖 4：三組示範路線在不同緩衝區寬度下的每公里事故數（黑白長條圖）。

數字由專案的計分程式算出（scripts/sensitivity.py 使用的同一套函式，自建機車路網，全天、全部天候），
這裡直接寫入，因為專案虛擬環境沒有 matplotlib。
用法：python make_figures.py（需要 matplotlib 與 ~/Library/Fonts/KAIU.TTF）
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).parent
KAIU = Path.home() / "Library/Fonts/KAIU.TTF"
font_manager.fontManager.addfont(str(KAIU))
CJK = font_manager.FontProperties(fname=str(KAIU)).get_name()
plt.rcParams.update({"font.family": [CJK, "Times New Roman"], "font.size": 11,
                     "axes.unicode_minus": False})

BUFFERS = [20, 30, 50]
PAIRS = {
    "臺大正門→臺北車站": {"路線 1": [40.4, 53.4, 64.2], "路線 2": [44.1, 52.2, 59.5], "路線 3": [24.8, 34.0, 39.3]},
    "臺大正門→松山車站": {"路線 1": [53.3, 65.6, 75.5], "路線 2": [26.8, 31.5, 41.4], "路線 3": [39.0, 47.5, 52.2]},
    "頂溪站→臺北車站": {"路線 1": [68.6, 79.3, 92.8], "路線 2": [50.3, 64.8, 80.7], "路線 3": [41.0, 50.6, 63.4]},
}
STYLE = [dict(color="white", edgecolor="black", hatch=""),
         dict(color="white", edgecolor="black", hatch="///"),
         dict(color="black", edgecolor="black", hatch="")]

fig, axes = plt.subplots(1, 3, figsize=(16 / 2.54, 6.8 / 2.54), sharey=True)
for ax, (pair, routes) in zip(axes, PAIRS.items()):
    names = list(routes)
    w = 0.27
    for k, buf in enumerate(BUFFERS):
        xs = [i + (k - 1) * w for i in range(len(names))]
        ax.bar(xs, [routes[n][k] for n in names], width=w, linewidth=0.7,
               label=f"{buf} 公尺", **STYLE[k])
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=8)
    ax.set_xlabel(pair, fontsize=9, labelpad=4)
    ax.set_ylim(0, 100)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="y", labelsize=8)
axes[0].set_ylabel("每公里事故（起）", fontsize=9)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, frameon=False, fontsize=8.5, loc="upper center", ncol=3,
           handlelength=1.4, columnspacing=1.2)
fig.tight_layout(w_pad=0.8, rect=(0, 0, 1, 0.9))
fig.savefig(HERE / "figures" / "fig4_sensitivity.png", dpi=300)
print("wrote", HERE / "figures" / "fig4_sensitivity.png")
