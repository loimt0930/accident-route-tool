# 雙北機車通勤路線事故比較工具

比較同一組起訖點的候選機車路線，算出沿線過去一年的每公里機車事故數，並列出事故熱點與主要肇因。

線上版：https://accident-route-tool.streamlit.app （一段時間沒人使用會休眠，按畫面上的按鈕後約半分鐘恢復）

![線上版的結論句、比較表、地圖與熱點清單](docs/showcase/figures/screen.jpg)

## 示範結果

條件為全天、全部天候，點選起訖點可以開啟線上版的同一組比較。

| 起訖點 | 最快路線 | 每公里事故最少的路線 | 每公里事故減少 |
|---|---|---|---|
| [臺大正門→臺北車站](https://accident-route-tool.streamlit.app/?from=%E8%87%BA%E5%A4%A7%E6%AD%A3%E9%96%80&to=%E8%87%BA%E5%8C%97%E8%BB%8A%E7%AB%99) | 9.9 分，每公里 53.4 起 | 11.6 分，每公里 34.0 起 | 36% |
| [臺大正門→松山車站](https://accident-route-tool.streamlit.app/?from=%E8%87%BA%E5%A4%A7%E6%AD%A3%E9%96%80&to=%E6%9D%BE%E5%B1%B1%E8%BB%8A%E7%AB%99) | 16.7 分，每公里 65.6 起 | 19.2 分，每公里 31.5 起 | 52% |
| [頂溪站→臺北車站](https://accident-route-tool.streamlit.app/?from=%E9%A0%82%E6%BA%AA%E7%AB%99&to=%E8%87%BA%E5%8C%97%E8%BB%8A%E7%AB%99) | 9.0 分，每公里 79.3 起 | 10.4 分，每公里 50.6 起 | 36% |

工具沒有機車流量資料，每公里事故數不等於騎一趟的風險，結果只呈現過去的事故紀錄，不代表未來一定安全。

## 文件

| 文件 | 內容 |
|---|---|
| [專題展示](docs/showcase/專題展示_機車路線事故比較.pdf) | 兩頁摘要：決策問題、示範結果、方法、驗證與限制 |
| [3 頁簡報](docs/slides/3頁簡報_機車路線事故比較.pdf) | 決策問題與結果、資料、系統架構，另有 [PPTX](docs/slides/3頁簡報_機車路線事故比較.pptx) |
| [期末簡報](docs/slides/期末簡報_機車路線事故比較.pdf) | 12 頁簡報，另有 [PPTX](docs/slides/期末簡報_機車路線事故比較.pptx) |
| [書面報告](docs/report/期末報告_雙北機車通勤路線事故比較工具.pdf) | 完整的資料、方法、驗證與限制，另有 [Word 檔](docs/report/期末報告_雙北機車通勤路線事故比較工具.docx) |
| [驗證紀錄](docs/validation.md) | 總數對照、禁行核對、行車時間檢查、熱點抽查與敏感度分析 |
| [設計文件](docs/design.md) | 第一版設計，改用自建機車路網的經過見[第二版設計](docs/superpowers/specs/2026-12-15-motorcycle-routing-address-design.md) |

## 輸入與路線

起點與終點可以輸入地址或地名、選常用地點，或在地圖上點選。路線由工具在 OpenStreetMap 機車路網上計算，建路網時就排除已知的禁行機車路段，不需要路線服務的金鑰。

## 安裝

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 準備事故資料

原始資料（43 MB ZIP）不放進 repo，先下載再清理：

```bash
.venv/bin/python scripts/download_accidents.py
.venv/bin/python scripts/clean_accidents.py
```

清理後的事故層級資料存在 `data/processed/accidents_taipei.parquet`，這個檔案會放進 repo。

## 準備禁行路段與機車路網

道路資料來自 OpenStreetMap 臺灣圖資（Geofabrik 的 taiwan-latest.osm.pbf，約 300 MB，不放進 repo），下載到 `data/raw/osm/` 後執行：

```bash
.venv/bin/python scripts/build_restricted.py
.venv/bin/python scripts/build_graph.py
```

第一個指令產生 `data/processed/restricted_roads.parquet`（禁行機車路段，地圖上的黑色虛線），第二個指令產生 `data/processed/moto_graph.npz`（雙北機車路網，約 12 MB，建置約 1 分鐘）。OpenStreetMap 沒標到的禁行路段寫在 `data/restricted_overrides.csv`，每列附來源與查核日期，修改後兩個指令都要重跑。兩份結果都已放進 repo，只有更新圖資或修正清單時才需要重跑。

## 執行

```bash
.venv/bin/streamlit run app.py
```

本機與線上版功能相同。地址搜尋要連網（Photon），搜尋失敗時仍可選常用地點或點地圖。路線計算不需要連網，但地圖底圖與 Leaflet 要從網路載入，示範時要有網路或手機熱點。

## 測試

```bash
.venv/bin/pytest -q
```

測試不會連網，地址搜尋一律用假函式取代。用到真實路網的測試，在 `moto_graph.npz` 不存在時略過。

## 驗證與敏感度分析

驗證紀錄見 `docs/validation.md`，介面審查紀錄見 `docs/visual.md`。敏感度分析、行車時間檢查與路網統計可以重跑：

```bash
.venv/bin/python scripts/sensitivity.py
.venv/bin/python scripts/compare_times.py
.venv/bin/python scripts/route_counts.py
```

## 資料來源

內政部警政署，〈114 年傷亡道路交通事故資料〉，政府資料開放平臺資料集 177136。

臺北市交通管制工程處，〈臺北市平面道路禁行機車列表〉，政府資料開放平臺資料集 158072。

路網、禁行路段與地址搜尋：© OpenStreetMap 貢獻者，ODbL 授權。地址搜尋使用 Photon（photon.komoot.io）。
