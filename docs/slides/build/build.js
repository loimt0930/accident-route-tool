// 期末簡報：雙北機車通勤路線事故比較工具
// 用法：node build.js <輸出.pptx>
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const { applyTheme } = require("/Users/loimingtech/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/112024a3-c70a-44ac-a272-6dbf979078c1/d19dc638-bb99-47bd-8f00-b1e173d9a3e6/skills/pptx/scripts/apply_theme.js");
const { NOTES } = require("./notes.js");

const A = path.join(__dirname, "assets");
const SZ = JSON.parse(fs.readFileSync(path.join(A, "sizes.json")));
const OUT = process.argv[2] || path.join(__dirname, "deck.pptx");

const FONT = "Microsoft JhengHei";
const THEME = {
  name: "Plain White",
  headFontFace: FONT,
  bodyFontFace: FONT,
  colors: {
    dk1: "000000", lt1: "FFFFFF", dk2: "262626", lt2: "F2F2F2",
    accent1: "404040", accent2: "808080", accent3: "BFBFBF",
    accent4: "595959", accent5: "A6A6A6", accent6: "D9D9D9",
    hlink: "262626", folHlink: "595959",
  },
};
const BLACK = "000000", DARK = "262626", GREY = "595959";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = "雙北機車通勤路線事故比較工具";
pres.author = "雷明帖";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.75,
      fontSize: 28, bold: true, color: C.text1, align: "left", valign: "middle", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.2, y: 6.95, w: 0.6, h: 0.3, fontSize: 11, color: C.text2, align: "right" },
});
pres.defineSlideMaster({ title: "COVER", background: { color: "FFFFFF" }, objects: [] });

// ---------- helpers ----------
let n = 0;
const seen = new Set();
function sec(name) { if (!seen.has(name)) { pres.addSection({ title: name }); seen.add(name); } }
function content(title, section) {
  sec(section);
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  s.addNotes(NOTES[n++]);
  return s;
}
function img(slide, key, x, y, w, h) {
  const [pw, ph] = SZ[key];
  if (w && !h) h = w * ph / pw;
  if (h && !w) w = h * pw / ph;
  slide.addImage({ path: path.join(A, key + ".png"), x, y, w, h, objectName: key,
    altText: key });
  return { w, h };
}
function text(slide, t, o) {
  slide.addText(t, Object.assign({ isTextBox: true, fontSize: 18, color: C.text2, margin: 0, valign: "top" }, o));
}
function bullets(slide, items, o) {
  const runs = items.map((s, i) => ({ text: s,
    options: { bullet: { indent: 16 }, breakLine: i < items.length - 1, paraSpaceAfter: 12 } }));
  slide.addText(runs, Object.assign({ isTextBox: true, fontSize: 18, color: C.text2, margin: 0,
    valign: "top", lineSpacingMultiple: 1.15 }, o));
}
function caption(slide, t, x, y, w) {
  text(slide, t, { x, y, w, h: 0.5, fontSize: 12, color: C.text2, align: "left" });
}
// 三線表：表頭上下各一條線，最後一列下方一條線
function threeLine(slide, rows, o) {
  const thick = { type: "solid", pt: 1.5, color: BLACK };
  const thin = { type: "solid", pt: 0.75, color: BLACK };
  const none = { type: "none" };
  const fs = o.fontSize || 15;
  const data = rows.map((r, i) => r.map((cell, j) => {
    const last = i === rows.length - 1;
    const top = i === 0 ? thick : none;
    const bottom = i === 0 ? thin : (last ? thick : none);
    return { text: cell, options: {
      bold: i === 0, fontSize: fs, color: DARK, valign: "middle",
      align: (o.align && o.align[j]) || "left",
      border: [top, none, bottom, none],
      margin: [4, 6, 4, 6],
    } };
  }));
  slide.addTable(data, { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH,
    fontFace: FONT, autoPage: false });
}
function box(slide, head, detail, x, y, w, h) {
  slide.addText([
    { text: head, options: { bold: true, fontSize: 16, breakLine: true } },
    { text: detail, options: { fontSize: 13, color: GREY } },
  ], { isTextBox: true, shape: pres.shapes.RECTANGLE, x, y, w, h, color: DARK,
    align: "center", valign: "middle", margin: 4, line: { color: DARK, width: 1 },
    fill: { color: "FFFFFF" }, objectName: "box " + head });
}
function arrow(slide, x1, y1, x2, y2) {
  const flipH = x2 < x1, flipV = y2 < y1;
  slide.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001,
    flipH, flipV, line: { color: DARK, width: 1.25, endArrowType: "triangle" }, objectName: "arrow" });
}

// ---------- 1 封面 ----------
{
  sec("背景");
  const s = pres.addSlide({ masterName: "COVER", sectionTitle: "背景" });
  text(s, "雙北機車通勤路線事故比較工具", { x: 0.9, y: 2.2, w: 11.5, h: 1.0, fontSize: 40, bold: true, color: C.text1 });
  text(s, "期末專題", { x: 0.9, y: 3.25, w: 11.5, h: 0.5, fontSize: 20, color: C.text2 });
  text(s, "雷明帖 (R14546035)\n2026 年 12 月 18 日", { x: 0.9, y: 4.25, w: 8, h: 0.9, fontSize: 18, color: C.text2, lineSpacingMultiple: 1.2 });
  text(s, "線上版　accident-route-tool.streamlit.app\n程式碼　github.com/loimt0930/accident-route-tool",
    { x: 0.9, y: 5.75, w: 11, h: 0.8, fontSize: 14, color: C.text2, lineSpacingMultiple: 1.2 });
  s.addNotes(NOTES[n++]);
}

// ---------- 2 研究背景與決策問題 ----------
{
  const s = content("研究背景與決策問題", "背景");
  bullets(s, [
    "在雙北騎機車通勤，同一組起訖點通常有兩三條路可以選，導航只比較時間與距離。",
    "警政署公開每一起 A1、A2 事故的時間、地點與肇因，但沒有工具把這些紀錄對到通勤路線上。",
    "工具要回答的問題是，在可以接受的額外時間內，哪一條路線沿線過去的事故較少。",
  ], { x: 0.6, y: 1.6, w: 5.6, h: 4.8, fontSize: 20 });
  threeLine(s, [
    ["使用者輸入", "工具輸出"],
    ["起點與終點", "最多三條候選路線的時間與距離"],
    ["時段", "各路線每公里事故數與排名"],
    ["天候", "和最快路線相比多花的時間與少掉的事故比例"],
    ["", "沿線前五個事故熱點與主要肇因"],
  ], { x: 6.8, y: 1.7, w: 5.9, colW: [1.8, 4.1], rowH: 0.7, fontSize: 16 });
}

// ---------- 3 課程要求與本工具的對應 ----------
{
  const s = content("課程要求與本工具的對應", "背景");
  threeLine(s, [
    ["課程要求", "本工具的做法"],
    ["使用真實資料", "警政署 114 年 A1、A2 事故逐案資料，清理並合併成 69,516 起雙北機車事故；另用 OpenStreetMap 道路資料建出機車路網，並找出禁行機車路段"],
    ["接受決策條件", "起點與終點（輸入地址或地名、選常用地點，或在地圖上點選）、時段（全天、上午尖峰、下午尖峰、夜間或自訂小時）與天候（全部、晴或陰、雨）"],
    ["產出有用的結果", "依每公里事故數排序候選路線，和最快路線比較多花的時間與少掉的事故比例，並列出沿線熱點與肇因"],
    ["說明結果的依據", "說明分頁列出資料來源、清理步驟、路線與事故的計算方式、假設與限制"],
  ], { x: 0.6, y: 1.55, w: 12.1, colW: [2.4, 9.7], rowH: [0.55, 0.95, 0.95, 0.95, 0.95], fontSize: 16 });
}

// ---------- 4 資料來源與清理 ----------
{
  const s = content("資料來源與清理", "方法");
  threeLine(s, [
    ["清理步驟", "剩下筆數"],
    ["原始資料（一列是一位當事者）", "910,283 列"],
    ["保留臺北市、新北市警察局處理", "177,382 列"],
    ["依當事者順位合併成事故", "77,959 起"],
    ["至少一位當事者騎機車", "69,964 起"],
    ["刪除座標在雙北範圍外", "69,516 起"],
  ], { x: 0.6, y: 1.6, w: 6.3, colW: [4.4, 1.9], rowH: 0.55, fontSize: 15, align: ["left", "right"] });
  caption(s, "表 1　事故資料清理後的筆數，最後 69,516 起中 A1 有 150 起", 0.6, 5.1, 6.3);
  bullets(s, [
    "資料來源是政府資料開放平臺的〈114 年傷亡道路交通事故資料〉，沒有事故編號，同一起事故有好幾列。",
    "合併後新北市 A1、A2 共 55,312 起，和新北市警察局公布的 114 年件數相同。",
    "座標轉成 TWD97 (EPSG:3826)，用公尺計算距離。",
    "雙北事故約 90% 有機車參與，篩選的作用是排除純汽車事故。",
  ], { x: 7.4, y: 1.6, w: 5.3, h: 4.9, fontSize: 16 });
}

// ---------- 5 系統流程 ----------
{
  const s = content("系統流程", "方法");
  const W = 2.55, H = 1.0;
  const xA = 0.6, xB = 3.65, xC = 6.95, xD = 10.15;
  const y1 = 1.6, y2 = 3.35, y3 = 5.1;
  box(s, "事故資料", "警政署 114 年 A1、A2", xA, y1, W, H);
  box(s, "OpenStreetMap", "Geofabrik 臺灣圖資", xA, y2, W, H);
  box(s, "官方禁行清單", "臺北市平面道路禁行機車", xA, y3, W, H);
  box(s, "清理與合併", "69,516 起機車事故", xB, y1, W, H);
  box(s, "禁行機車路段", "明確 2,216 段、推論 781 段", xB, y2, W, H);
  box(s, "機車路網", "9.3 萬個路口，已排除禁行", xB, y3, W, H);
  box(s, "候選路線", "最快路線加最多兩條替代", xC, 4.22, W, H);
  box(s, "每公里事故數", "兩側 30 公尺內，依條件篩選", xC, y1, W, H);
  box(s, "沿線熱點", "200 公尺視窗，最多 5 段", xD, y1, W, H);
  box(s, "Streamlit 介面", "比較表、地圖、熱點清單", xD, 4.22, W, H);
  arrow(s, xA + W, y1 + H / 2, xB, y1 + H / 2);
  arrow(s, xA + W, y2 + H / 2, xB, y2 + H / 2);
  arrow(s, xA + W, y3 + H / 2, xB, y2 + H * 0.8);
  arrow(s, xB + W / 2, y2 + H, xB + W / 2, y3);
  arrow(s, xB + W, y1 + H / 2, xC, y1 + H / 2);
  arrow(s, xB + W, y3 + H / 2, xC, 4.22 + 0.7);
  arrow(s, xC + W / 2, 4.22, xC + W / 2, y1 + H);
  arrow(s, xC + W, y1 + H / 2, xD, y1 + H / 2);
  arrow(s, xD + W / 2, y1 + H, xD + W / 2, 4.22);
  caption(s, "圖 1　資料處理與計算流程。路線在機車路網上計算，算路線時就排除禁行路段", 0.6, 6.4, 11.5);
}

// ---------- 6 機車路網與候選路線 ----------
{
  const s = content("機車路網與候選路線", "方法");
  bullets(s, [
    "從 OpenStreetMap 建出雙北機車路網，排除國道、標記禁止機車、只准 250 cc 以上與快速道路高架或地下段。",
    "再依臺北市平面道路禁行機車清單，補上 OSM 沒標的忠孝西路平面車道、堤頂大道、大直橋匝道與環河北路。",
    "先找最快路線，再把用過的路段時間乘 1.4 重找，和已選路線重疊不到 80%、時間不到 1.5 倍的才保留，最多三條。",
    "行車時間依道路等級與速限估算，每個號誌加 10 秒，和 30 組汽車路線比較，中位數慢 24%。",
  ], { x: 0.6, y: 1.5, w: 6.0, h: 5.0, fontSize: 17 });
  const d = img(s, "restricted_map", 7.1, 1.55, 5.6);
  caption(s, "圖 2　臺大正門→松山車站。黑色虛線是路線附近被排除的禁行路段，三條候選路線都沒有經過",
    7.1, 1.55 + d.h + 0.12, 5.6);
}

// ---------- 7 每公里事故數與熱點 ----------
{
  const s = content("每公里事故數與熱點", "方法");
  bullets(s, [
    "每公里事故數是路線兩側 30 公尺內、符合時段與天候條件的事故數，除以路線長度。",
    "路線依每公里事故數由少到多排序，並和最快路線比較多花幾分鐘、事故少幾成。",
    "熱點的找法是把沿線事故投影到路線上，取 200 公尺內事故最多的一段，再找下一段，最多 5 段，每段至少 5 起。",
    "原本用 DBSCAN 分群，事故密集的幹道會連成 1.5 到 2.6 公里長的一群，指不出路口，因此改用固定長度的視窗。",
  ], { x: 0.6, y: 1.5, w: 5.0, h: 5.2, fontSize: 16 });
  const d = img(s, "hotspot_list", 5.95, 1.6, 6.75);
  caption(s, "圖 3　臺大正門→臺北車站的路線 3，地圖上的熱點編號與右側清單一致，清單列出前兩個主要肇因的比例",
    5.95, 1.6 + d.h + 0.12, 6.75);
}

// ---------- 8 工具畫面與示範組合 ----------
{
  const s = content("工具畫面與示範組合", "結果");
  const d = img(s, "screen_main", 0.6, 1.35, null, 5.0);
  caption(s, "圖 4　線上版主畫面，依序是結論句、比較表、地圖與熱點清單", 0.6, 1.35 + d.h + 0.1, d.w);
  threeLine(s, [
    ["示範起訖點", "結果"],
    ["臺大正門→臺北車站", "路線 3 走新生南路與仁愛路，每公里 34.0 起，比最快路線多 2 分鐘、事故少 36%"],
    ["臺大正門→松山車站", "路線 2 走辛亥路與信義路，每公里 31.5 起，比最快路線多 3 分鐘、事故少 52%"],
    ["頂溪站→臺北車站", "跨縣市。路線 3 每公里 50.6 起，比最快路線多 1 分鐘、事故少 36%"],
  ], { x: 7.85, y: 1.5, w: 4.85, colW: [1.75, 3.1], rowH: [0.5, 1.25, 1.25, 1.25], fontSize: 14 });
  text(s, "條件為全天、全部天候。", { x: 7.85, y: 5.75, w: 4.85, h: 0.4, fontSize: 13, color: C.text2 });
}

// ---------- 9 驗證 ----------
{
  const s = content("驗證：總數對照、禁行核對與熱點抽查", "結果");
  threeLine(s, [
    ["項目", "做法", "結果"],
    ["總數對照", "新北市 A1、A2 件數與新北市警察局統計通報比對", "55,312 起，和官方數字相同；臺北市查不到 114 年的官方件數"],
    ["禁行核對", "臺北市平面道路禁行機車清單 5 筆，逐筆檢查路網與路線", "OSM 只標了忠孝西路的地下道。補上平面車道與其他 3 處後，測試起訖點都改走其他道路，其中 3 處與官方建議的替代路線相同"],
    ["熱點抽查", "臺北市交工處指出基隆路與羅斯福路口 114 年 1 至 5 月傷亡為全市第 1 名", "依路口統計，基隆路／羅斯福路 54 起，同為臺北市第 1 名"],
  ], { x: 0.6, y: 1.6, w: 12.1, colW: [1.7, 5.0, 5.4], rowH: [0.6, 1.2, 1.2, 1.2], fontSize: 17 });
  text(s, "熱點抽查的件數不同，是因為官方數字包含所有車種與財損事故，本工具只有機車參與的 A1、A2 事故，比對的是排名。",
    { x: 0.6, y: 6.25, w: 12.1, h: 0.5, fontSize: 15, color: C.text2 });
}

// ---------- 10 參數敏感度 ----------
{
  const s = content("參數敏感度", "結果");
  s.addChart(pres.charts.BAR, [
    { name: "20 公尺", labels: ["路線 1", "路線 2", "路線 3"], values: [40.4, 44.1, 24.8] },
    { name: "30 公尺", labels: ["路線 1", "路線 2", "路線 3"], values: [53.4, 52.2, 34.0] },
    { name: "50 公尺", labels: ["路線 1", "路線 2", "路線 3"], values: [64.2, 59.5, 39.3] },
  ], {
    x: 0.6, y: 1.5, w: 6.4, h: 4.4, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
    chartColors: ["BFBFBF", "808080", "262626"],
    chartColorsOpacity: 100,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: "262626",
    dataLabelFontFace: "+mn-lt", dataLabelFormatCode: "0.0",
    catAxisLabelFontSize: 14, catAxisLabelColor: "262626", catAxisLabelFontFace: "+mn-lt",
    valAxisLabelFontSize: 12, valAxisLabelColor: "595959", valAxisLabelFontFace: "+mn-lt",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20,
    showValAxisTitle: true, valAxisTitle: "每公里事故（起）", valAxisTitleFontSize: 12,
    valAxisTitleColor: "595959", valAxisTitleFontFace: "+mn-lt",
    valGridLine: { color: "D9D9D9", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 12, legendColor: "262626", legendFontFace: "+mn-lt",
    showTitle: false, objectName: "sensitivity chart",
  });
  caption(s, "圖 5　臺大正門→臺北車站三條路線在不同緩衝區寬度下的每公里事故數", 0.6, 6.0, 6.4);
  bullets(s, [
    "緩衝區改成 20 或 50 公尺時，每組的第一名都不變，臺大正門→松山車站與頂溪站→臺北車站的排名完全相同。",
    "臺大正門→臺北車站的路線 1 與 2 在 20 公尺時互換第二、三名，30 公尺時兩者相差不到 10%，結論句會寫相近。",
    "熱點視窗改成 100 或 300 公尺，18 組比較中有 17 組保留至少 3 個原本的熱點。",
  ], { x: 7.4, y: 1.6, w: 5.3, h: 5.0, fontSize: 16 });
}

// ---------- 11 限制與未來工作 ----------
{
  const s = content("限制與未來工作", "結語");
  text(s, "限制", { x: 0.6, y: 1.5, w: 5.8, h: 0.5, fontSize: 20, bold: true, color: C.text1 });
  bullets(s, [
    "沒有機車流量資料，車多的幹道事故本來就多，每公里事故數不等於每一趟的風險。",
    "行車時間是依道路等級與速限的估計值，沒有即時路況。",
    "OSM 有些車行地下道沒標禁行機車，也查不到官方清單，例如示範路線經過的辛亥路地下道。忠孝西路的夜間開放也沒有處理。",
    "只有 114 年一個年度的 A1、A2 事故，不含財損事故。",
    "30 公尺緩衝區在高架與平行道路附近，可能把事故算到錯的路上。",
  ], { x: 0.6, y: 2.1, w: 5.8, h: 4.6, fontSize: 16 });
  text(s, "未來工作", { x: 6.9, y: 1.5, w: 5.8, h: 0.5, fontSize: 20, bold: true, color: C.text1 });
  bullets(s, [
    "取得各地下道與橋梁的機車通行規定，補進禁行修正清單。",
    "取得路段車流量，把事故數換成每萬車次的事故率。",
    "加入多個年度，檢查熱點是否每年重複出現。",
  ], { x: 6.9, y: 2.1, w: 5.8, h: 4.6, fontSize: 16 });
}

// ---------- 12 結論 ----------
{
  const s = content("結論", "結語");
  bullets(s, [
    "本工具把警政署的事故紀錄對到通勤候選路線上，讓使用者看到多花幾分鐘能換到多少事故差距。",
    "改用自建的機車路網後，每條候選路線都可以騎，任兩個地點都能比較。",
    "三組示範中，多花 1 到 3 分鐘，每公里事故可以少 36% 到 52%。",
    "本工具只呈現過去事故紀錄，不代表未來一定安全。",
  ], { x: 0.6, y: 1.6, w: 12.1, h: 3.8, fontSize: 20 });
  text(s, "線上版　accident-route-tool.streamlit.app\n程式碼　github.com/loimt0930/accident-route-tool",
    { x: 0.6, y: 5.6, w: 12.1, h: 0.8, fontSize: 15, color: C.text2, lineSpacingMultiple: 1.2 });
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
