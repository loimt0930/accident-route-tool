# 機車通勤路線事故比較工具

替雙北機車通勤的候選路線計算沿線每公里事故數，並列出沿線事故熱點。設計文件見 `docs/design.md`。

線上版：https://accident-route-tool.streamlit.app

起點與終點可以輸入地址或地名、選常用地點，或在地圖上點選。路線由工具在 OpenStreetMap 機車路網上計算，建路網時就排除禁行機車路段，不需要路線服務的金鑰。改版經過見 `docs/superpowers/specs/2026-12-15-motorcycle-routing-address-design.md`。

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
