# 機車通勤路線事故比較工具

替雙北機車通勤的候選路線計算沿線每公里事故數，並列出沿線事故熱點。設計文件見 `docs/design.md`。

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

## 資料來源

內政部警政署，〈114 年傷亡道路交通事故資料〉，政府資料開放平臺資料集 177136。
