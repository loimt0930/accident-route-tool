# 視覺決定

## 配色與字型

2026 年 12 月 10 日用 ui-ux-pro-max 查詢三項：

- `"color blind safe categorical map lines" --domain color`：最接近的結果是「GIS / Web Map Dashboard」配色，介面主色 `#0F766E`（深青綠）、背景 `#F8FAFC`、文字 `#0F172A`，並註明資料圖層要用色盲安全的顏色，而且不要和介面色重複。資料庫裡沒有現成的三條路線用色，所以路線、熱點與禁行路段的顏色改用下面的計算挑選，不是查詢結果。
- `"legend not color alone" --domain chart`：結果是圖表類的通則，「不要只靠顏色傳達意思」，因此每條路線在地圖上另外標出「路線 1、2、3」。
- `"traditional chinese sans" --domain typography`：結果為 Noto Sans TC（內文）搭配 Noto Serif TC（標題）。本工具標題與內文都用 Noto Sans TC，維持操作介面的一致。

### 地圖顏色

挑選方式：從色盲安全色組（Okabe–Ito、Paul Tol）與其加深版本中，找出五個顏色的組合，條件是在 OpenStreetMap 底圖（約 `#F2EFE9`）上對比至少 3:1（WCAG 1.4.11 非文字圖形），且在一般視覺、紅綠色盲兩種模擬（Machado 2009 的 deuteranopia、protanopia 矩陣）下，任兩色的 CIELAB 色差最小值最大。熱點限定為紅色系，符合「危險」的直覺。

| 用途 | 色碼 | 底圖對比 |
|---|---|---|
| 路線 1 | `#0072B2` 藍 | 4.5 |
| 路線 2 | `#6B4E16` 深褐 | 6.7 |
| 路線 3 | `#EE3377` 洋紅 | 3.4 |
| 熱點 | `#D55E00` 朱紅 | 3.4 |
| 禁行路段（虛線） | `#222222` 近黑 | 13.9 |

五色在三種視覺模擬下的最小色差為 27.1（CIELAB ΔE），一般認為 ΔE 大於 10 就能明顯分辨。綠色刻意不用，避免和介面主色深青綠混淆，也避開紅綠色盲最難分辨的組合。

### 介面主題

寫在 `.streamlit/config.toml`：主色 `#0F766E`（白底對比 5.5）、背景 `#F8FAFC`、文字 `#0F172A`（對比 17.1）、字型 Noto Sans TC（由 Google Fonts 載入，載入失敗時 Streamlit 退回預設的無襯線字）。
