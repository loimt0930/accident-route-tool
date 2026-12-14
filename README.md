# 機車通勤路線事故比較工具

替雙北機車通勤的候選路線計算沿線每公里事故數，並列出沿線事故熱點。設計文件見 `docs/design.md`。

線上版：https://accident-route-tool.streamlit.app （雲端版，只能選 10 個常用地點，路線來自預先計算的快取）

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

## GraphHopper 金鑰

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

再把 `secrets.toml` 裡的 `GRAPHHOPPER_KEY` 換成自己的金鑰。這個檔案已列在 `.gitignore`。

## 準備禁行路段與路線快取

禁行機車路段來自 OpenStreetMap 臺灣圖資（Geofabrik 的 taiwan-latest.osm.pbf，約 300 MB，不放進 repo），下載到 `data/raw/osm/` 後執行：

```bash
.venv/bin/python scripts/build_restricted.py
.venv/bin/python scripts/build_route_cache.py
```

第一個指令產生 `data/processed/restricted_roads.parquet`，第二個指令替 10 個常用地點的 90 組起訖點向 GraphHopper 要路線，存在 `data/route_cache/`。快取腳本每次請求間隔 3 秒，剩餘額度低於 20 時停止，免費方案一天約 500 次，額度不夠時隔天再執行一次，已快取的組合不會重抓。這兩份結果都已放進 repo，只換地點或更新圖資時才需要重跑。

## 執行

```bash
.venv/bin/streamlit run app.py
```

有 `.streamlit/secrets.toml` 時是本機版，可以在地圖上點選任意起點與終點，沒有快取的組合會即時向 GraphHopper 要路線，結果也存進 `data/route_cache/`，重開後不必再花額度。地圖點選產生的快取檔不是常用地點，提交前可以刪掉。沒有金鑰時是雲端版，只能選常用地點，路線全部來自快取，不需要連線到路線服務。

## 測試

```bash
.venv/bin/pytest -q
```

測試不會呼叫 GraphHopper，也不會讀取金鑰。

## 驗證與敏感度分析

驗證紀錄見 `docs/validation.md`，介面審查紀錄見 `docs/visual.md`。敏感度分析可以重跑：

```bash
.venv/bin/python scripts/sensitivity.py
```

## 資料來源

內政部警政署，〈114 年傷亡道路交通事故資料〉，政府資料開放平臺資料集 177136。

路網與禁行路段：© OpenStreetMap 貢獻者，ODbL 授權。路線：GraphHopper Routing API。
