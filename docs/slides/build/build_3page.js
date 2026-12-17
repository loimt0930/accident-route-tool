// 課程規定的 3 頁簡報：決策問題與結果、資料、系統架構與計算規則
// 用法：node build_3page.js <輸出.pptx>
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require("/Users/loimingtech/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/112024a3-c70a-44ac-a272-6dbf979078c1/d19dc638-bb99-47bd-8f00-b1e173d9a3e6/skills/pptx/scripts/apply_theme.js");

const OUT = process.argv[2];
const FONT = "Microsoft JhengHei";
const THEME = {
  name: "Plain White", headFontFace: FONT, bodyFontFace: FONT,
  colors: { dk1: "000000", lt1: "FFFFFF", dk2: "262626", lt2: "F2F2F2",
    accent1: "404040", accent2: "808080", accent3: "BFBFBF",
    accent4: "595959", accent5: "A6A6A6", accent6: "D9D9D9",
    hlink: "262626", folHlink: "595959" },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = "雙北機車通勤路線事故比較工具";
pres.author = "雷明帖";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "CONTENT", background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.3, w: 12.1, h: 0.7,
      fontSize: 28, bold: true, color: C.text1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "雙北機車通勤路線事故比較工具　雷明帖 (R14546035)", options: {
      x: 0.6, y: 7.05, w: 9, h: 0.28, fontSize: 11, color: C.text2, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.1, y: 7.05, w: 0.6, h: 0.28, fontSize: 11, color: C.text2, align: "right", margin: 0 },
});

// ---------- 共用函式 ----------
function content(title, notes) {
  const s = pres.addSlide({ masterName: "CONTENT" });
  s.addText(title, { placeholder: "title" });
  s.addNotes(notes);
  return s;
}
function text(s, t, o) {
  s.addText(t, Object.assign({ isTextBox: true, fontSize: 16, color: C.text2, margin: 0, valign: "top" }, o));
}
// 三線表：表頭上下各一條線，最後一列下方一條線
function threeLine(s, rows, o) {
  const thick = { type: "solid", pt: 1.5, color: "000000" }, thin = { type: "solid", pt: 0.75, color: "000000" };
  const none = { type: "none" };
  s.addTable(rows.map((r, i) => r.map((cell, j) => ({ text: cell, options: {
    bold: i === 0, fontSize: o.fontSize || 14, color: C.text2, valign: "middle",
    align: (o.align && o.align[j]) || "left", margin: [2, 5, 2, 5],
    border: [i === 0 ? thick : none, none, i === 0 ? thin : (i === rows.length - 1 ? thick : none), none],
  } }))), { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH, autoPage: false });
}
function box(s, head, detail, x, y, w, h) {
  s.addText([
    { text: head, options: { bold: true, fontSize: 14, breakLine: true } },
    { text: detail, options: { fontSize: 12 } },
  ], { shape: pres.shapes.RECTANGLE, isTextBox: true, x, y, w, h, color: C.text2, align: "center", valign: "middle",
    margin: 3, line: { color: C.text2, width: 1 }, fill: { color: C.background1 }, objectName: "box " + head });
}
function arrow(s, x1, y1, x2, y2) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color: C.text2, width: 1.25, endArrowType: "triangle" }, objectName: "arrow" });
}

// ---------- 1 決策問題與結果 ----------
{
  const s = content("決策問題與結果",
    "決策者是在雙北騎機車通勤的人。同一組起訖點通常有兩三條路可以走，導航只比較時間與距離，所以我做了一個工具，讓使用者看到多花幾分鐘，可以換到多少事故差距。\n" +
    "右邊截圖的左側欄是輸入的條件，起點是臺大正門，終點是臺北車站，時段是全天，天候是全部。\n" +
    "結果是路線 3 每公里 34.0 起，比最快的路線 1 多約 2 分鐘，每公里事故少 36%。\n" +
    "這是過去一年的事故紀錄，不代表未來一定安全，也沒有扣除車流量的影響。");
  const x = 0.6, w = 4.9;
  text(s, "決策者與決策問題", { x, y: 1.2, w, h: 0.35, fontSize: 18, bold: true, color: C.text1 });
  text(s, "在雙北騎機車通勤的人，要從同一組起訖點的兩三條路線中選一條。要決定的是，願意多花幾分鐘，換一條沿線過去事故較少的路。",
    { x, y: 1.62, w, h: 1.25, lineSpacingMultiple: 1.1 });
  text(s, "輸入的條件", { x, y: 3.0, w, h: 0.35, fontSize: 18, bold: true, color: C.text1 });
  text(s, "起點是臺大正門，終點是臺北車站。\n時段是全天，天候是全部。", { x, y: 3.42, w, h: 0.65, lineSpacingMultiple: 1.1 });
  text(s, "產出的結果", { x, y: 4.2, w, h: 0.35, fontSize: 18, bold: true, color: C.text1 });
  threeLine(s, [
    ["路線", "時間（分）", "每公里事故（起）"],
    ["路線 3", "11.6", "34.0"],
    ["路線 2", "11.4", "52.2"],
    ["路線 1（最快）", "9.9", "53.4"],
  ], { x, y: 4.65, w, colW: [1.7, 1.3, 1.9], rowH: 0.36, align: ["left", "right", "right"] });
  text(s, "路線 3 比最快路線多約 2 分鐘，\n每公里事故少 36%。", { x, y: 6.25, w, h: 0.6, lineSpacingMultiple: 1.1 });
  const iw = 6.75, ih = iw * 2120 / 2560;
  s.addImage({ path: path.join(__dirname, "assets", "screen_criteria.png"), x: 5.95, y: 1.15, w: iw, h: ih,
    objectName: "screenshot", altText: "工具畫面，左側欄是起點、終點、時段與天候，右側是結論句、比較表、地圖與熱點清單" });
  text(s, "圖 1　左側欄是輸入的條件，右側是比較表、路線地圖與事故熱點", { x: 5.95, y: 1.15 + ih + 0.06, w: iw, h: 0.25, fontSize: 12 });
}

// ---------- 2 資料 ----------
{
  const s = content("資料",
    "我用了三份資料。事故資料來自警政署，路網來自 OpenStreetMap，禁行清單來自臺北市交通管制工程處。\n" +
    "事故資料和路網沒有共同的編號，所以用座標連結。兩邊都轉成 TWD97 座標，單位是公尺，路線兩側 30 公尺內的事故就算在這條路線上。禁行清單則是先查出對應的 OSM 道路編號，再用編號連結。\n" +
    "事故資料一開始有 910,283 列，一列是一位當事者。留下雙北、合併成事故、只留有機車的，最後可用的是 69,516 起。真正因為資料有錯而刪掉的只有 448 起，原因是座標在雙北範圍外。\n" +
    "合併之後，新北市是 55,312 起，和新北市警察局公布的 114 年件數相同。");
  threeLine(s, [
    ["資料集", "原始筆數", "清理後可用", "連結欄位"],
    ["警政署 114 年 A1、A2 事故資料", "910,283 列（一列一位當事者）", "69,516 起機車事故", "經度、緯度"],
    ["OpenStreetMap 臺灣圖資", "雙北 193,347 條道路（含步道）", "67,445 條可騎道路", "道路座標、osm_way_id"],
    ["臺北市平面道路禁行機車列表", "5 筆", "5 筆，對應 33 條道路", "osm_way_id"],
  ], { x: 0.6, y: 1.2, w: 12.1, colW: [3.5, 3.4, 2.5, 2.7], rowH: 0.42, fontSize: 15 });
  text(s, "表 1　使用的資料集與連結欄位", { x: 0.6, y: 2.98, w: 8, h: 0.28, fontSize: 12 });

  threeLine(s, [
    ["事故資料的清理步驟", "剩下筆數"],
    ["原始資料", "910,283 列"],
    ["只留臺北市、新北市警察局處理的列", "177,382 列"],
    ["把同一起事故的當事者合併", "77,959 起"],
    ["只留至少一位當事者騎機車的事故", "69,964 起"],
    ["刪除座標在雙北範圍外的 448 起", "69,516 起"],
  ], { x: 0.6, y: 3.6, w: 6.1, colW: [4.4, 1.7], rowH: 0.45, fontSize: 15, align: ["left", "right"] });
  text(s, "表 2　事故資料各步驟剩下的筆數", { x: 0.6, y: 6.42, w: 6.1, h: 0.28, fontSize: 12 });

  text(s, "連結方式", { x: 7.2, y: 3.6, w: 5.5, h: 0.35, fontSize: 18, bold: true, color: C.text1 });
  const items = [
    "事故與道路沒有共同編號，所以用座標連結。兩邊都轉成 TWD97 (EPSG:3826)，路線兩側 30 公尺內的事故算在這條路線上。",
    "原始資料沒有事故編號，同一起事故靠類別、日期、時間、經緯度、地點與當事者順位合併。",
    "合併後新北市共 55,312 起，和新北市警察局公布的件數相同。",
  ];
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: i < items.length - 1, paraSpaceAfter: 8 } })),
    { isTextBox: true, x: 7.2, y: 4.05, w: 5.5, h: 2.7, fontSize: 15, color: C.text2, margin: 0, valign: "top", lineSpacingMultiple: 1.1 });
}

// ---------- 3 系統架構與計算規則 ----------
{
  const s = content("系統架構與計算規則",
    "上半部是資料流程，由左到右是資料來源、清理與轉換、儲存、計算、介面五層，每一格寫了用的工具或檔案格式。\n" +
    "前三層在我的電腦先處理好，線上版只讀 Parquet 和 NPZ，所以查詢時不用再讀原始檔。\n" +
    "禁行機車的路段在建路網時就拿掉，所以候選路線不會經過已知的禁行路段。\n" +
    "下半部是計算規則。先找最多三條候選路線，再算每公里事故數，由少到多排名，最後標出沿線的事故熱點。");
  const W = 2.1, G = 0.4, X = [0, 1, 2, 3, 4].map(i => 0.6 + i * (W + G));
  const H = 0.78, Y = [1.6, 2.58, 3.56];
  ["資料來源", "清理與轉換", "儲存", "計算", "介面"].forEach((t, i) =>
    text(s, t, { x: X[i], y: 1.15, w: W, h: 0.35, fontSize: 15, bold: true, align: "center", color: C.text1 }));
  const tall = Y[2] + H - Y[1];
  box(s, "警政署事故資料", "CSV，13 個檔案", X[0], Y[0], W, H);
  box(s, "OpenStreetMap", "PBF，330 MB", X[0], Y[1], W, H);
  box(s, "官方禁行清單", "CSV，33 條道路", X[0], Y[2], W, H);
  box(s, "清理與合併事故", "pandas、pyproj", X[1], Y[0], W, H);
  box(s, "建立機車路網\n取出禁行路段", "pyosmium、SciPy", X[1], Y[1], W, tall);
  box(s, "機車事故", "Parquet，3.2 MB", X[2], Y[0], W, H);
  box(s, "機車路網", "NumPy NPZ，11.5 MB", X[2], Y[1], W, H);
  box(s, "禁行機車路段", "Parquet，0.3 MB", X[2], Y[2], W, H);
  box(s, "每公里事故、熱點", "Shapely、pandas", X[3], Y[0], W, H);
  box(s, "候選路線", "SciPy Dijkstra", X[3], Y[1], W, H);
  box(s, "比較表、熱點清單", "Streamlit", X[4], Y[0], W, H);
  box(s, "地圖", "Folium", X[4], Y[1], W, tall);
  const m = i => Y[i] + H / 2;
  for (const i of [0, 1, 2]) { arrow(s, X[0] + W, m(i), X[1], m(i)); arrow(s, X[1] + W, m(i), X[2], m(i)); }
  for (const i of [0, 1]) { arrow(s, X[2] + W, m(i), X[3], m(i)); arrow(s, X[3] + W, m(i), X[4], m(i)); }
  arrow(s, X[2] + W, m(2), X[4], m(2));
  arrow(s, X[3] + W / 2, Y[1], X[3] + W / 2, Y[0] + H);
  text(s, "圖 2　資料流程。前三層先在本機處理好，線上版只讀取 Parquet 與 NPZ，輸入的地址另由 Photon API (JSON) 查座標",
    { x: 0.6, y: 4.42, w: 12.1, h: 0.28, fontSize: 12 });
  threeLine(s, [
    ["項目", "計算規則"],
    ["候選路線", "先找最快路線，再把用過路段的時間乘 1.4 重找。重疊 80% 以內、時間 1.5 倍以內才保留，最多三條"],
    ["每公里事故數", "路線兩側 30 公尺內、符合時段與天候條件的事故數，除以路線長度（公里）"],
    ["排名與比較", "每公里事故數由少到多排名，再和最快路線比較時間與事故，差距不到 10% 時寫「相近」"],
    ["事故熱點", "沿路線找 200 公尺內事故最多的一段，取出後再找下一段，最多 5 段，每段至少 5 起"],
  ], { x: 0.6, y: 4.82, w: 12.1, colW: [1.6, 10.5], rowH: 0.4, fontSize: 14 });
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
