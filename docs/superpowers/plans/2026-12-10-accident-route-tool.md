# 機車通勤路線事故比較工具實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 做出一個 Streamlit 工具，比較雙北兩地之間最多三條機車通勤路線的每公里事故數與沿線熱點，並部署到 Streamlit Community Cloud。

**Architecture:** 離線腳本先產生三份資料：清理後的事故、OSM 禁行機車路段、約 90 組常用地點的 GraphHopper 路線快取。`src/routerisk/` 裡的純函式負責篩選、緩衝區計數、禁行路段比對與 DBSCAN 熱點，`app.py` 只負責組合畫面。雲端版只讀快取；本機版有金鑰時，可以在地圖上點選任意起訖點，即時呼叫 API。

**Tech Stack:** Python 3.11、pandas、pyproj、shapely 2、scikit-learn（DBSCAN）、osmium（只在建置腳本用）、requests、Streamlit、folium、streamlit-folium、pytest。

**Spec:** `docs/design.md`（2026-12-10 定案）

## Global Constraints

- 座標計算一律用 TWD97（EPSG:3826），單位公尺。folium 顯示用 WGS84 的 `[lat, lon]`，GraphHopper 用 `[lon, lat]`。
- 不新增 geopandas。空間運算用 shapely 2 和 pyproj，現有 requirements 已足夠，只加 `osmium`。
- 範圍是雙北，BBOX 沿用 `routerisk.accidents.BBOX`：經度 121.28–122.01、緯度 24.67–25.30。
- 預設參數：緩衝區 30 公尺、DBSCAN `eps=100`、`min_samples=5`、每條路線前 5 個熱點、禁行重疊門檻 50 公尺、熱度圖外擴 1,000 公尺、途經點偏移 500 公尺。參數放在模組常數，不寫死在函式裡。
- 金鑰只放在 `.streamlit/secrets.toml` 的 `GRAPHHOPPER_KEY`，不進 repo，不印出來。雲端版不需要金鑰。
- GraphHopper 免費方案每天 500 點，`profile` 只能用 `car`。
- 進 repo 的資料檔總大小目標在 20 MB 以內，事故檔目標 10 MB 以內。原始 ZIP 與 `taiwan-latest.osm.pbf` 放在 `data/raw/`，不進 repo。
- 介面文字一律用「臺」，例如臺大、臺北車站。不可以把路線說成「安全」。說明分頁要有這句話：「本工具只呈現過去事故紀錄，不代表未來一定安全。」
- 介面樣式只用 `.streamlit/config.toml` 的主題、folium 的顏色與 Streamlit 原生元件，不注入自訂 CSS，避免部署後跑版。
- 測試用 `.venv/bin/pytest`，`pyproject.toml` 已設定 `pythonpath = ["src"]`。
- commit 訊息結尾加上 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。

## Review Focus

1. **起點與終點選同一個地點**：直接顯示「起點與終點相同」，不呼叫 API，也不讀快取。測試放在 Task 9。
2. **篩選後沿線 0 起事故**，例如雨天加夜間的短路線：每公里事故數為 0，沒有熱點，計算百分比時不能除以零。如果最快的路線是 0 起，其他路線的比較文字改寫成「每公里事故多 N 起」。測試放在 Task 5。
3. **本機版呼叫 GraphHopper 失敗**，包括 HTTP 4xx/5xx、逾時與額度用完：顯示可讀的錯誤訊息，畫面不能崩潰。測試放在 Task 3（`GraphHopperError`）與 Task 9。
4. **雲端版選到沒有快取的組合**：顯示「這組起訖點尚未預先計算」，不嘗試呼叫 API。測試放在 Task 9。
5. **熱點內所有肇因都沒有資訊**，例如全是「尚未發現肇事因素」：`causes` 為空，清單顯示「肇因皆未判明」；事故類型全是「其他」時，顯示「—」。測試放在 Task 6。

---

## 檔案結構

| 檔案 | 責任 | 狀態 |
|---|---|---|
| `src/routerisk/accidents.py` | 當事者層級資料清理成事故層級 | 已有，缺 `assign_accident_id` |
| `src/routerisk/restricted.py` | OSM 禁行判斷、取出禁行路段、與路線比對 | 新增 |
| `src/routerisk/routing.py` | GraphHopper 呼叫、回應解析、途經點、快取 | 新增 |
| `src/routerisk/places.py` | 常用地點清單 | 新增 |
| `src/routerisk/scoring.py` | 條件篩選、緩衝區計數、路線排序與比較文字 | 新增 |
| `src/routerisk/hotspots.py` | DBSCAN 熱點與熱點摘要 | 新增 |
| `src/routerisk/mapview.py` | folium 地圖與三個圖層、熱度圖點 | 新增 |
| `src/routerisk/explain.md` | 說明分頁內容，含 `{佔位符}` | 新增 |
| `app.py` | Streamlit 畫面 | 新增 |
| `scripts/build_restricted.py` | pbf → `data/processed/restricted_roads.parquet` 與摘要 | 新增 |
| `scripts/build_route_cache.py` | 預先算好所有常用地點組合 | 新增 |
| `scripts/sensitivity.py` | 參數敏感度分析 | 新增 |
| `scripts/check_graphhopper.py` | 已有，保留 | 已有 |
| `data/processed/` | 進 repo 的三份資料、清理與禁行摘要 JSON | 產生 |
| `data/route_cache/` | 每組起訖點一個 JSON | 產生 |
| `docs/validation.md` | 三項驗證的結果紀錄 | 新增 |

---

### Task 1: 完成事故資料清理與總數對照

**Files:**
- Modify: `src/routerisk/accidents.py`（`assign_accident_id`，目前是 `TODO(human)`）
- Test: `tests/test_accidents.py`（已有）
- Create: `docs/validation.md`
- Create（產生）: `data/processed/accidents_taipei.parquet`、`data/processed/cleaning_report.json`

**Interfaces:**
- Produces: `data/processed/accidents_taipei.parquet`，一列一起事故，欄位包括 `事故類別`（A1/A2）、`發生日期`、`發生時間`、`時`（int 0–23）、`發生地點`、`天候`（晴、陰、雨、風、霧或煙）、`主要肇因`、`事故類型`、`死亡`、`受傷`、`經度`、`緯度`、`x`、`y`（EPSG:3826）。

- [ ] **Step 1: 由使用者實作 `assign_accident_id`（Learn by Doing）**

這是專案裡唯一的 `TODO(human)`。docstring 已經寫明三條資料性質，兩個測試 `test_normal_accidents_get_one_id_each`、`test_same_key_interleaved_accidents_are_split` 也已經寫好。執行者在這一步發出 Learn by Doing 請求，然後等待使用者完成，不要替使用者寫。

- [ ] **Step 2: 執行測試**

Run: `.venv/bin/pytest tests/test_accidents.py -v`
Expected: 4 passed

- [ ] **Step 3: 執行清理腳本**

Run: `.venv/bin/python scripts/clean_accidents.py`
Expected: 印出各步驟筆數，`最終事故數` 約 6.9 萬（規劃時用相近規則試算過，雙北機車事故是 69,951 起），`輸出檔大小 MB` 小於 10。被拆成多起的六欄鍵事故會列出來，人工看一遍，確認是不同事故。

- [ ] **Step 4: 總數對照，寫進 `docs/validation.md`**

查警政署或臺北市、新北市政府公布的 114 年 A1、A2 件數，和 `cleaning_report.json` 裡篩選機車之前的「雙北事故數（指定編號後）」比對，用表格記下雙方數字、出處網址與查詢日期，以及差距的原因（例如統計口徑是否包含 A3、是否以發生地或處理單位歸屬）。查不到官方數字時，照實寫明，不要估計。

- [ ] **Step 5: Commit**

這是 repo 的第一個 commit，連同現有骨架一起提交。先用 `git status` 確認 `.streamlit/secrets.toml`、`data/raw/`、`.superpowers/` 都沒有出現在清單裡。

```bash
git add .gitignore README.md pyproject.toml requirements.txt .streamlit/secrets.toml.example scripts src tests docs data/processed
git commit -m "feat: 清理雙北機車事故資料並完成總數對照"
```

---

### Task 2: 判斷與取出 OSM 禁行機車路段

**Files:**
- Create: `src/routerisk/restricted.py`
- Create: `scripts/build_restricted.py`
- Modify: `requirements.txt`（加上 `osmium`，版本用 `.venv` 已安裝的版本）
- Test: `tests/test_restricted.py`

**Interfaces:**
- Produces: `is_restricted(tags: Mapping[str, str]) -> str | None`，回傳 `"explicit"`、`"inferred"` 或 `None`。
- Produces: `structure_of(tags: Mapping[str, str]) -> str`，回傳 `"bridge"`、`"tunnel"` 或 `"road"`。`bridge` 或 `tunnel` 的值只要存在且不是 `"no"`，就分別算 bridge、tunnel（例如 `viaduct` 算 bridge）。
- Produces: `extract_restricted(osm_path: Path, bbox: dict = BBOX) -> pd.DataFrame`，欄位為 `osm_id:int, name:str（沒有名稱時是空字串）, highway:str, structure:str, reason:str, wkb:bytes`，其中 `wkb` 是 EPSG:3826 的 LineString。路段的第一個節點在 bbox 內才收錄。
- Produces: `data/processed/restricted_roads.parquet`，以及 `data/processed/restricted_summary.json`，內容是 `{"explicit": int, "inferred": int}`。

- [ ] **Step 1: 寫 `is_restricted` 與 `structure_of` 的失敗測試**

```python
@pytest.mark.parametrize("tags, expected", [
    ({"highway": "secondary", "motorcycle": "no"}, "explicit"),
    ({"highway": "trunk", "bridge": "yes", "motorcycle:conditional": "no @ <=250 cc"}, "explicit"),
    ({"highway": "motorway"}, "explicit"),
    ({"highway": "motorway_link"}, "explicit"),
    ({"highway": "trunk", "bridge": "yes", "layer": "2"}, "inferred"),
    ({"highway": "trunk_link", "tunnel": "yes"}, "inferred"),
    ({"highway": "trunk", "bridge": "viaduct"}, "inferred"),
    ({"highway": "trunk"}, None),                                         # 平面的 trunk 不推論
    ({"highway": "trunk", "bridge": "yes", "motorcycle": "yes"}, None),
    ({"highway": "secondary", "bridge": "yes", "motorcycle": "designated",
      "motorcycle:conditional": "yes @ (displacement >= 250 cc)"}, None),  # 華翠大橋
    ({"highway": "secondary", "tunnel": "yes"}, None),                    # 只有 trunk 等級才推論
    ({"highway": "residential"}, None),
])
def test_is_restricted(tags, expected):
    assert is_restricted(tags) == expected

def test_structure_of():
    assert structure_of({"bridge": "viaduct"}) == "bridge"
    assert structure_of({"tunnel": "building_passage"}) == "tunnel"
    assert structure_of({"bridge": "no"}) == "road"
```

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_restricted.py -v`
Expected: FAIL，錯誤為 ImportError。

- [ ] **Step 3: 由使用者實作 `is_restricted`（Learn by Doing），執行者實作 `structure_of`**

規則照設計文件 5.2 節的四條。`motorcycle=yes` 或 `designated` 只用來排除第四條推論，前三條明確標示時，以明確標示為準。執行者先放好函式簽名與 `TODO(human)`，再發出 Learn by Doing 請求。Task 1 的 TODO(human) 這時已經完成，所以專案裡同時只有一個 TODO(human)。

- [ ] **Step 4: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_restricted.py -v`
Expected: PASS

- [ ] **Step 5: 寫 `extract_restricted` 的失敗測試**

在 `tmp_path` 寫一個小的 `.osm` XML 檔，osmium 可以直接讀 XML。檔案裡放四條 way：一條 `motorcycle=no` 的 secondary、一條 `bridge=yes` 的 trunk、一條一般的 residential、一條在 bbox 外的 motorway。

```python
def test_extract_restricted(tmp_path):
    path = write_osm_fixture(tmp_path)   # 測試檔內的輔助函式
    df = extract_restricted(path)
    assert sorted(df["reason"]) == ["explicit", "inferred"]
    row = df[df["reason"] == "inferred"].iloc[0]
    assert row["structure"] == "bridge"
    line = shapely.from_wkb(row["wkb"])
    assert line.geom_type == "LineString" and line.length > 0
    assert 250_000 < line.coords[0][0] < 350_000          # TWD97 的 x 範圍
```

- [ ] **Step 6: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_restricted.py::test_extract_restricted -v`
Expected: FAIL

- [ ] **Step 7: 實作 `extract_restricted`**

用 `osmium.SimpleHandler`，`apply_file(path, locations=True)`，只處理有 `highway` 的 way，`is_restricted` 回傳非 `None` 才收錄。座標用 `pyproj.Transformer("EPSG:4326", "EPSG:3826", always_xy=True)` 轉換。

- [ ] **Step 8: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_restricted.py -v`
Expected: PASS

- [ ] **Step 9: 寫 `scripts/build_restricted.py` 並執行**

讀 `data/raw/osm/taiwan-latest.osm.pbf`，輸出 parquet 與摘要 JSON，最後印出 explicit 和 inferred 各幾段，以及檔案大小。

Run: `.venv/bin/python scripts/build_restricted.py`
Expected: 約 7 秒內完成。explicit 約 2,000 段（規劃時掃描，motorway、motorway_link 加 motorcycle=no 共 2,021 段），inferred 為數百段。parquet 小於 3 MB。

- [ ] **Step 10: Commit**

```bash
git add src/routerisk/restricted.py scripts/build_restricted.py tests/test_restricted.py requirements.txt data/processed/restricted_roads.parquet data/processed/restricted_summary.json
git commit -m "feat: 從 OSM 取出雙北禁行機車路段"
```

---

### Task 3: GraphHopper 路線、途經點與快取

**Files:**
- Create: `src/routerisk/routing.py`
- Test: `tests/test_routing.py`

**Interfaces:**
- Produces:
  ```python
  LonLat = tuple[float, float]

  @dataclass
  class Route:
      coords: list[LonLat]          # GraphHopper 原始座標，[lon, lat]
      distance_m: float
      time_s: float
      details: dict[str, list[list]]  # road_class / street_name / road_environment，格式為 [from_idx, to_idx, value]

  class GraphHopperError(Exception): ...

  def parse_paths(resp_json: dict) -> list[Route]
  def offset_waypoints(start: LonLat, end: LonLat, offset_m: float = 500) -> tuple[LonLat, LonLat]
  def fetch_routes(start: LonLat, end: LonLat, key: str, post=requests.post) -> list[Route]
  def cache_path(cache_dir: Path, start: LonLat, end: LonLat) -> Path
  def load_cached(cache_dir: Path, start: LonLat, end: LonLat) -> list[Route] | None
  def save_cached(cache_dir: Path, start: LonLat, end: LonLat, routes: list[Route]) -> None

  last_remaining: int | None   # 最近一次回應的 X-RateLimit-Remaining，給建置快取的腳本判斷何時停下
  ```
- 請求內容：`profile="car"`、`points_encoded=False`、`algorithm="alternative_route"`、`alternative_route.max_paths=3`、`details=["road_class","street_name","road_environment"]`、`timeout=30`。
- `fetch_routes` 的規則：替代路線少於 2 條時，用 `offset_waypoints` 產生兩個途經點，各送一次 `points=[start, wp, end]` 的請求（不用 alternative_route），把結果加入。距離差在 1% 以內的路線視為重複，只留一條，最多 3 條。非 200 回應、逾時或連線錯誤，一律轉成 `GraphHopperError`，訊息包含 HTTP 狀態與 GraphHopper 回傳的 `message`。
- 快取檔名：起訖座標四捨五入到小數 5 位，格式為 `f"{lon1:.5f}_{lat1:.5f}__{lon2:.5f}_{lat2:.5f}.json"`。

- [ ] **Step 1: 寫失敗測試**

用假的 `post` 函式回傳固定 JSON，不連網路。

```python
def test_offset_waypoints_are_perpendicular_and_500m_away():
    a, b = (121.50, 25.00), (121.52, 25.00)          # 東西向
    w1, w2 = offset_waypoints(a, b)
    for w in (w1, w2):
        assert abs(w[0] - 121.51) < 1e-4               # 在中點的正南與正北
        assert 480 < meters_between((121.51, 25.00), w) < 520
    assert (w1[1] - 25.00) * (w2[1] - 25.00) < 0       # 一南一北

def test_fetch_routes_adds_waypoint_routes_when_only_one(fake_post_one_path): ...
    # 第一次請求回 1 條，之後兩次各回 1 條不同距離的路線 → 結果 3 條，共呼叫 post 3 次

def test_fetch_routes_dedupes_near_identical_paths(...): ...
    # 途經點請求回傳與原路線距離相差 0.5% → 視為重複，結果 2 條

def test_fetch_routes_raises_on_http_error():
    post = fake_post(status=429, body={"message": "API limit reached"})
    with pytest.raises(GraphHopperError, match="429.*API limit"):
        fetch_routes((121.5, 25.0), (121.52, 25.01), "k", post=post)

def test_fetch_routes_raises_on_timeout():
    def post(*a, **k): raise requests.Timeout()
    with pytest.raises(GraphHopperError):
        fetch_routes((121.5, 25.0), (121.52, 25.01), "k", post=post)

def test_cache_roundtrip(tmp_path):
    r = Route([(121.5, 25.0), (121.51, 25.01)], 1500.0, 300.0, {"street_name": [[0, 1, "羅斯福路"]]})
    assert load_cached(tmp_path, (121.5, 25.0), (121.51, 25.01)) is None
    save_cached(tmp_path, (121.5, 25.0), (121.51, 25.01), [r])
    assert load_cached(tmp_path, (121.500001, 25.0), (121.51, 25.01)) == [r]
```

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_routing.py -v`
Expected: FAIL，錯誤為 ImportError。

- [ ] **Step 3: 實作 `routing.py`**

途經點的算法：先把起訖點轉成 TWD97，在中點沿垂直於起訖連線的方向各偏移 `offset_m`，再轉回經緯度。

- [ ] **Step 4: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_routing.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/routerisk/routing.py tests/test_routing.py
git commit -m "feat: GraphHopper 路線、途經點補路線與快取"
```

---

### Task 4: 路線與禁行路段比對

**Files:**
- Modify: `src/routerisk/restricted.py`
- Test: `tests/test_restricted.py`

**Interfaces:**
- Consumes: Task 2 的 restricted DataFrame（`wkb` 為 EPSG:3826），以及 Task 3 的 `Route`。
- Produces:
  ```python
  @dataclass
  class Piece:
      line: LineString     # EPSG:3826
      street: str          # 沒有名稱時是 ""
      structure: str       # "bridge" | "tunnel" | "road"

  @dataclass
  class RestrictedHit:
      overlap_m: float
      lines: list[LineString]   # 重疊部分，EPSG:3826，給地圖畫紫色虛線
      names: list[str]          # 重疊到的禁行路段名稱，去重

      @property
      def flagged(self) -> bool: ...   # overlap_m > MIN_OVERLAP_M

  MIN_OVERLAP_M = 50
  MATCH_BUFFER_M = 10

  def route_pieces(route: Route) -> list[Piece]
  def match_restricted(route: Route, restricted: pd.DataFrame) -> RestrictedHit
  ```
- `route_pieces`：依 `street_name` 與 `road_environment` 兩組區間的交集切段。`road_environment` 的值中，`bridge` 對應 bridge，`tunnel` 對應 tunnel，其他值都算 road。
- 比對規則：只有結構相同、而且名稱不衝突時才計入重疊。名稱不衝突的意思是兩者相同，或其中一方是空字串。重疊長度是 `piece.line ∩ way.buffer(MATCH_BUFFER_M)` 的長度總和。用 `shapely.STRtree` 先依範圍篩出候選路段。

- [ ] **Step 1: 寫失敗測試**

用 TWD97 座標直接造路線與禁行路段。可以寫一個輔助函式，把 TWD97 座標轉回經緯度，造出 `Route`。

```python
def test_surface_road_under_elevated_is_not_flagged():
    # 禁行：市民大道高架（bridge），路線：同一條線上的平面道路（road，名稱市民大道四段）
    hit = match_restricted(route_along(LINE_1KM, street="市民大道四段", env="road"),
                           restricted_df(LINE_1KM, name="市民大道高架道路", structure="bridge"))
    assert hit.overlap_m == 0 and not hit.flagged

def test_route_on_restricted_bridge_is_flagged():
    hit = match_restricted(route_along(LINE_1KM, street="市民大道高架道路", env="bridge"),
                           restricted_df(LINE_1KM, name="市民大道高架道路", structure="bridge"))
    assert hit.flagged and 990 < hit.overlap_m < 1010
    assert hit.names == ["市民大道高架道路"]

def test_unnamed_restricted_way_still_matches():
    hit = match_restricted(route_along(LINE_1KM, street="", env="tunnel"),
                           restricted_df(LINE_1KM, name="", structure="tunnel"))
    assert hit.flagged

def test_perpendicular_crossing_is_below_threshold():
    hit = match_restricted(route_along(NS_LINE, street="", env="road"),
                           restricted_df(EW_LINE, name="", structure="road"))
    assert hit.overlap_m <= 2 * MATCH_BUFFER_M + 1 and not hit.flagged
```

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_restricted.py -k match -v`
Expected: FAIL

- [ ] **Step 3: 實作 `route_pieces` 與 `match_restricted`**

- [ ] **Step 4: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_restricted.py -v`
Expected: PASS

- [ ] **Step 5: 用真實資料檢查一次**

寫一段暫時的指令：讀 `restricted_roads.parquet`，用 `check_graphhopper.py` 的金鑰向 GraphHopper 要兩條路線，一條是沿市民大道平面道路（從臺北車站東側到松山車站附近），另一條是沿建國南北路平面道路，各約 2 點額度。
Expected: 兩條路線都不被標記；如果被標記，印出 `hit.names` 檢查原因，再回頭修比對規則。結果記在 `docs/validation.md` 的「禁行比對」小節。

- [ ] **Step 6: Commit**

```bash
git add src/routerisk/restricted.py tests/test_restricted.py docs/validation.md
git commit -m "feat: 路線與禁行機車路段比對，區分高架與平面"
```

---

### Task 5: 條件篩選、第 1 層計數與路線排序

**Files:**
- Create: `src/routerisk/scoring.py`
- Test: `tests/test_scoring.py`

**Interfaces:**
- Consumes: 事故 DataFrame（Task 1 的欄位）、`Route`、`RestrictedHit`。
- Produces:
  ```python
  PERIODS = {"全天": (0, 24), "上午尖峰": (7, 9), "下午尖峰": (17, 19), "夜間": (19, 6)}
  WEATHERS = {"全部": None, "晴或陰": {"晴", "陰"}, "雨": {"雨"}}
  BUFFER_M = 30

  def in_period(hour: pd.Series, period: tuple[int, int]) -> pd.Series   # [start, end)，end < start 時跨午夜
  def filter_accidents(acc: pd.DataFrame, period: tuple[int, int], weather: str) -> pd.DataFrame
  def route_line(route: Route) -> LineString                             # EPSG:3826
  def accidents_near(acc: pd.DataFrame, line: LineString, buffer_m: float = BUFFER_M) -> pd.DataFrame
  def score_routes(routes: list[Route], hits: list[RestrictedHit], acc: pd.DataFrame,
                   buffer_m: float = BUFFER_M) -> pd.DataFrame
  ```
- `score_routes` 一列一條路線，欄位如下：
  - `route_id`：int，從 0 開始，和輸入順序相同。
  - `km`、`minutes`：浮點數，四捨五入到小數 1 位。
  - `n`、`n_a1`：int。
  - `per_km`：浮點數，小數 1 位。
  - `restricted`：bool。
  - `rank`：Int64，未被標記禁行的路線依 `per_km` 由低到高排名，從 1 開始；被標記禁行的路線為 `<NA>`。
  - `compare`：str，和最快路線的比較文字。
- `compare` 的文字以「最快路線」為基準，最快路線是未被標記禁行的路線中 `minutes` 最小的那一條：
  - 最快路線本身：`"最快路線"`。
  - 其他路線：`"比最快路線多 {d} 分鐘，每公里事故{少|多} {p}%"`，`d` 取整數，`p` 是相對最快路線 `per_km` 的百分比，取整數。
  - 最快路線的 `per_km` 是 0 時，改寫成 `"比最快路線多 {d} 分鐘，每公里事故多 {x} 起"`。
  - 被標記禁行的路線，或所有路線都被標記禁行時：`"含禁行機車路段"`。
- `accidents_near` 先用線段的範圍框篩選，再用 `shapely.contains_xy(line.buffer(buffer_m), x, y)` 判斷。

- [ ] **Step 1: 寫失敗測試**

```python
def test_in_period_wraps_midnight():
    h = pd.Series([5, 6, 18, 19, 23, 0])
    assert in_period(h, (19, 6)).tolist() == [True, False, False, True, True, True]
    assert in_period(h, (7, 9)).sum() == 0

def test_filter_weather():
    acc = make_acc(天候=["晴", "陰", "雨", "風"])
    assert len(filter_accidents(acc, (0, 24), "晴或陰")) == 2
    assert len(filter_accidents(acc, (0, 24), "全部")) == 4

def test_accidents_near_uses_30m_buffer():
    acc = make_acc(x=[1000, 1000, 1000], y=[29, 31, -10])     # 線為 y=0、x 從 0 到 2000
    assert len(accidents_near(acc, LineString([(0, 0), (2000, 0)]))) == 2

def test_score_routes_ranks_and_compares(): ...
    # 三條路線：A 10 分 2 km 40 起（20/km）、B 12 分 2 km 20 起（10/km）、C 被標記禁行
    # → B rank 1、A rank 2、C rank <NA>
    # → A.compare == "最快路線"、B.compare == "比最快路線多 2 分鐘，每公里事故少 50%"
    # → C.compare == "含禁行機車路段"

def test_score_routes_zero_accidents_on_fastest(): ...
    # 最快路線 0 起、另一條 3 起 / 1.5 km → compare == "比最快路線多 {d} 分鐘，每公里事故多 2.0 起"，不拋出例外

def test_score_routes_all_restricted(): ...
    # rank 全為 <NA>，compare 全為 "含禁行機車路段"
```

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_scoring.py -v`
Expected: FAIL

- [ ] **Step 3: 實作 `scoring.py`**

- [ ] **Step 4: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_scoring.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/routerisk/scoring.py tests/test_scoring.py
git commit -m "feat: 條件篩選與沿線每公里事故數排序"
```

---

### Task 6: 第 2 層熱點

**Files:**
- Create: `src/routerisk/hotspots.py`
- Test: `tests/test_hotspots.py`

**Interfaces:**
- Consumes: `accidents_near` 的結果（含 `x`、`y`、`經度`、`緯度`、`事故類別`、`主要肇因`、`事故類型`、`時`、`發生地點`）。
- Produces:
  ```python
  EPS_M, MIN_SAMPLES, TOP_N = 100, 5, 5
  UNINFORMATIVE_CAUSES = {"尚未發現肇事因素",
      "相關跡證不足且無具體影像紀錄，當事人各執一詞，經分析後無法釐清肇事原因"}
  UNINFORMATIVE_TYPES = {"其他"}
  PERIOD_BUCKETS = ["上午尖峰", "下午尖峰", "夜間", "其他時段"]   # 依 scoring.PERIODS 分類

  @dataclass
  class Hotspot:
      number: int                      # 1 起，依 n 由大到小，同數再依 n_a1
      n: int
      n_a1: int
      lon: float
      lat: float                       # 中心點，由 x、y 平均後轉回經緯度
      causes: list[tuple[str, float]]  # 前兩個有資訊的肇因與比例，分母是 n（所有事故）
      accident_type: str | None        # 最常見的有資訊事故類型
      period_counts: dict[str, int]    # 鍵為 PERIOD_BUCKETS，值可為 0
      place: str                       # 最常見的 發生地點
      members: list[int]               # 在輸入 DataFrame 的位置，給地圖用

  def find_hotspots(acc_near: pd.DataFrame, eps_m: float = EPS_M,
                    min_samples: int = MIN_SAMPLES, top_n: int = TOP_N) -> list[Hotspot]
  ```

- [ ] **Step 1: 寫失敗測試**

```python
def test_two_clusters_and_noise():
    acc = cluster_at(0, 0, n=8) + cluster_at(1000, 0, n=6) + [point(5000, 0)]
    hs = find_hotspots(df(acc))
    assert [h.n for h in hs] == [8, 6]
    assert [h.number for h in hs] == [1, 2]

def test_fewer_than_min_samples_is_not_a_hotspot():
    assert find_hotspots(df(cluster_at(0, 0, n=4))) == []

def test_causes_skip_uninformative_and_use_n_as_denominator():
    acc = cluster_at(0, 0, n=10, 主要肇因=["尚未發現肇事因素"] * 4 + ["未保持行車安全距離"] * 4 + ["左轉彎未依規定"] * 2)
    h = find_hotspots(df(acc))[0]
    assert h.causes == [("未保持行車安全距離", 0.4), ("左轉彎未依規定", 0.2)]

def test_all_uninformative():
    acc = cluster_at(0, 0, n=5, 主要肇因=["尚未發現肇事因素"] * 5, 事故類型=["其他"] * 5)
    h = find_hotspots(df(acc))[0]
    assert h.causes == [] and h.accident_type is None

def test_period_counts():
    acc = cluster_at(0, 0, n=5, 時=[7, 8, 17, 20, 12])
    assert find_hotspots(df(acc))[0].period_counts == {"上午尖峰": 2, "下午尖峰": 1, "夜間": 1, "其他時段": 1}

def test_top_n_limit():
    acc = sum((cluster_at(i * 1000, 0, n=5 + i) for i in range(7)), [])
    assert len(find_hotspots(df(acc))) == 5

def test_empty_input():
    assert find_hotspots(df([])) == []
```

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_hotspots.py -v`
Expected: FAIL

- [ ] **Step 3: 實作 `hotspots.py`**

用 `sklearn.cluster.DBSCAN(eps=eps_m, min_samples=min_samples)` 對 `x`、`y` 分群，標籤 -1 是雜訊。輸入少於 `min_samples` 列時，直接回傳空清單。

- [ ] **Step 4: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_hotspots.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/routerisk/hotspots.py tests/test_hotspots.py
git commit -m "feat: DBSCAN 沿線熱點與熱點摘要"
```

---

### Task 7: 地圖與圖層

**Files:**
- Create: `docs/visual.md`（配色與字型的決定與理由）
- Create: `.streamlit/config.toml`（`[theme]` 區段）
- Create: `src/routerisk/mapview.py`
- Test: `tests/test_mapview.py`

**Interfaces:**
- Consumes: `Route`、`score_routes` 的 DataFrame、`Hotspot`、`RestrictedHit`、事故 DataFrame。
- Produces:
  ```python
  ROUTE_COLORS: list[str]   # 3 色，由 Step 0 決定
  HOTSPOT_COLOR: str        # 由 Step 0 決定
  RESTRICTED_COLOR: str     # 由 Step 0 決定
  HEAT_MARGIN_M = 1000
  LAYER_NAMES = ("熱點", "沿線事故點", "事故熱度圖")

  def heat_points(acc: pd.DataFrame, lines: list[LineString], margin_m: float = HEAT_MARGIN_M) -> list[list[float]]
  def build_map(routes: list[Route], scores: pd.DataFrame, hotspots: list[list[Hotspot]],
                near: list[pd.DataFrame], hits: list[RestrictedHit], heat: list[list[float]],
                selected: int) -> folium.Map
  ```
- `heat_points` 回傳 `[lat, lon]`，範圍是所有路線合起來的範圍框外擴 `margin_m`。傳入的事故是篩選後的資料。
- 圖層：三個 `folium.FeatureGroup`，名稱用 `LAYER_NAMES`，`show` 依序為 True、False、False。熱度圖用 `folium.plugins.HeatMap`，放在第三個圖層裡。另外加 `folium.LayerControl(position="bottomright", collapsed=False)`。
- 路線依 `route_id` 取 `ROUTE_COLORS`，不屬於任何圖層，一直顯示。每條路線在中點放一個 `DivIcon`，標出路線編號（`route_id + 1`），讓使用者不必只靠顏色分辨路線。被標記禁行的重疊部分用 `RESTRICTED_COLOR` 畫虛線。
- 熱點是 `folium.CircleMarker`，半徑和 `n` 的平方根成正比，上面疊一個 `DivIcon` 顯示 `number`。如果三條路線的熱點分開編號，同一個地點會出現兩個號碼，所以地圖只畫 `selected` 這條路線的熱點。
- 沿線事故點：每起事故一個小 `CircleMarker`，popup 內容為 `發生日期 發生時間 主要肇因`，同樣只畫選中路線的事故。

- [ ] **Step 0: 用 ui-ux-pro-max 定下配色與字型**

呼叫 ui-ux-pro-max skill，依它的說明執行 `scripts/search.py`，至少查以下三項：

- `"color blind safe categorical map lines" --domain color`
- `"legend not color alone" --domain chart`
- `"traditional chinese sans" --domain typography`

依查詢結果決定以下項目：

- `ROUTE_COLORS` 三色、`HOTSPOT_COLOR`、`RESTRICTED_COLOR`：五個顏色在紅綠色盲（deuteranopia、protanopia）模擬下要能互相分辨，而且在 OpenStreetMap 底圖上的對比至少 3:1，這是 WCAG 1.4.11 對非文字圖形的要求。
- `config.toml` 的 `[theme]`：`primaryColor`、`backgroundColor`、`textColor`，文字對比至少 4.5:1。
- 字型：用 Noto Sans TC，透過 `theme.font` 與 `[[theme.fontFaces]]` 設定，載入失敗時退回 `sans serif`。

把每個顏色的色碼、用途、對比值與理由寫進 `docs/visual.md`。查不到相符的結果時，照 skill 的規定註明「沒有找到驗證過的結果」，不要把通用建議寫成查詢結果。

- [ ] **Step 1: 寫失敗測試**

```python
def test_layers_and_defaults():
    m = build_map(**sample_inputs(), selected=0)
    groups = {c.layer_name: c for c in m._children.values() if isinstance(c, folium.FeatureGroup)}
    assert [groups[n].show for n in LAYER_NAMES] == [True, False, False]
    assert any(isinstance(c, folium.LayerControl) for c in m._children.values())

def test_hotspot_numbers_rendered():
    html = build_map(**sample_inputs(), selected=0).get_root().render()
    assert ">1<" in html and ">2<" in html

def test_route_number_labels_rendered():
    html = build_map(**sample_inputs(), selected=0).get_root().render()
    assert all(f"路線 {i}" in html for i in (1, 2, 3))   # sample_inputs 有三條路線

def test_palette_is_distinct():
    colors = ROUTE_COLORS + [HOTSPOT_COLOR, RESTRICTED_COLOR]
    assert len(ROUTE_COLORS) == 3 and len(set(c.lower() for c in colors)) == 5

def test_heat_points_clip_to_margin():
    acc = make_acc(x=[0, 500, 5000], y=[0, 0, 0])
    pts = heat_points(acc, [LineString([(0, 0), (100, 0)])], margin_m=1000)
    assert len(pts) == 2
```

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_mapview.py -v`
Expected: FAIL

- [ ] **Step 3: 實作 `mapview.py`**

- [ ] **Step 4: 執行測試，確認通過**

Run: `.venv/bin/pytest tests/test_mapview.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add docs/visual.md .streamlit/config.toml src/routerisk/mapview.py tests/test_mapview.py
git commit -m "feat: folium 地圖、編號熱點與三個可開關圖層"
```

---

### Task 8: 常用地點與路線快取

**Files:**
- Create: `src/routerisk/places.py`
- Create: `scripts/build_route_cache.py`
- Test: `tests/test_places.py`
- Create（產生）: `data/route_cache/*.json`

**Interfaces:**
- Consumes: Task 3 的 `fetch_routes`、`load_cached`、`save_cached`、`GraphHopperError`。
- Produces: `PLACES: dict[str, LonLat]`，key 是顯示名稱，依下拉選單順序排列。
- Produces: `DEMO_PAIRS: list[tuple[str, str]] = [("臺大正門", "臺北車站"), ("臺大正門", "松山車站"), ("板橋車站", "臺北車站")]`。
- Produces: `cache_dir() -> Path`，放在 `places.py`。有環境變數 `ROUTERISK_CACHE_DIR` 時用它，否則用 `ROOT / "data" / "route_cache"`，讓測試可以換成假的快取。

- [ ] **Step 1: 決定常用地點**

共 10 個：臺大正門、臺北車站、松山車站、板橋車站、西門町、市政府站、南港車站、內湖科學園區、新莊副都心、頂溪站。座標放在校門口或車站出入口外的道路上，不要放在校園、車站或建物內部。執行者先在 OSM 上找座標，再用 Step 4 的結果確認。

- [ ] **Step 2: 寫測試**

```python
def test_places_inside_bbox_and_distinct():
    assert len(PLACES) == 10
    for lon, lat in PLACES.values():
        assert 121.28 <= lon <= 122.01 and 24.67 <= lat <= 25.30
    assert len(set(PLACES.values())) == 10

def test_demo_pairs_use_known_places():
    assert all(a in PLACES and b in PLACES for a, b in DEMO_PAIRS)
```

Run: `.venv/bin/pytest tests/test_places.py -v`
Expected: 實作前 FAIL，實作後 PASS。

- [ ] **Step 3: 寫 `scripts/build_route_cache.py`**

逐一處理 90 組有方向的起訖組合，A→B 和 B→A 分開算，因為有單行道。已經有快取的組合就跳過。每次請求後讀取 `X-RateLimit-Remaining`，低於 20 時停下來，印出剩餘的組合數，隔天再跑一次會從中斷處繼續。剩餘額度讀 `routing.last_remaining`。腳本最後印出各組合的路線數，以及被標記禁行的路線數。

- [ ] **Step 4: 執行並檢查**

Run: `.venv/bin/python scripts/build_route_cache.py`
Expected: `data/route_cache/` 有 90 個 JSON，總大小小於 10 MB。從臺大正門出發的路線，第一個 `street_name` 不是「椰林大道」或「小椰林道」。如果一天的額度不夠，隔天再執行一次，直到 90 組都完成。

- [ ] **Step 5: Commit**

```bash
git add src/routerisk/places.py src/routerisk/routing.py scripts/build_route_cache.py tests/test_places.py data/route_cache
git commit -m "feat: 常用地點與 90 組路線快取"
```

---

### Task 9: Streamlit 畫面與說明分頁

**Files:**
- Create: `app.py`
- Create: `src/routerisk/explain.md`
- Modify: `.streamlit/config.toml`（加上 `[server] headless = true`）
- Modify: `docs/visual.md`（介面審查的發現與修改）
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: Task 1–8 的所有產出。
- Produces: `app.py` 用 `st.set_page_config(layout="wide", page_title="機車通勤路線事故比較")`。

畫面規格（設計文件第 7 節）：

- **模式**：讀得到 `st.secrets["GRAPHHOPPER_KEY"]` 就是本機版，`st.secrets` 拋出例外或沒有這個鍵就是雲端版。
- **側欄**：
  - 起點、終點：`st.selectbox`，選項是 `PLACES`，預設為 `DEMO_PAIRS[0]`。本機版另外可以在地圖上點選，點選的座標存在 `st.session_state`，取代下拉選單的值。
  - 時段：`st.selectbox`，選項是 `PERIODS` 的鍵加上「自訂」。選「自訂」時，多出兩個 `st.number_input`（0–23）。
  - 天候：`st.selectbox`，選項是 `WEATHERS` 的鍵。
- **分頁**：`st.tabs(["路線比較", "資料與方法說明"])`。
- **路線比較分頁**由上而下：
  1. 地圖：`st_folium(m, height=480, returned_objects=["last_clicked"])`。
  2. 比較表：顯示欄位為 路線（顏色名稱）、時間（分）、距離（公里）、每公里事故、事故數、死亡事故（A1）、熱點數、比較。
  3. 熱點清單：`st.radio` 切換路線，預設是 `rank == 1` 的路線，所有路線都被標記禁行時預設 `route_id 0`。每一項依序顯示：
     - 編號、地點、件數、死亡件數。
     - 前兩個肇因的比例，用 `st.progress` 顯示，`causes` 為空時顯示「肇因皆未判明」。
     - 一行時段件數加上最常見型態，`accident_type` 為 `None` 時顯示「—」。時段不是「全天」時，不顯示時段件數。
     - 沒有熱點時，顯示「這條路線沒有符合條件的熱點」。
- **說明分頁**：讀 `explain.md`，用 `str.format` 填入 `cleaning_report.json` 的最終事故數與 A1 數、`restricted_summary.json` 的 explicit 與 inferred 數。內容依序包括：資料來源與下載日期、清理步驟、每公里事故數與熱點的定義、禁行機車路段的四條規則、設計文件第 8 節的所有限制、熱度圖與熱點的差別、雲端版只能選常用地點，以及「本工具只呈現過去事故紀錄，不代表未來一定安全。」
- **錯誤訊息**，都用 `st.warning` 或 `st.error` 顯示，之後 `st.stop()`：
  - 起點與終點相同：「起點與終點相同，請選擇不同的地點。」
  - 雲端版沒有快取：「這組起訖點尚未預先計算。」
  - 本機版發生 `GraphHopperError`：「路線服務暫時無法使用：{訊息}」。
- **快取**：事故資料與禁行路段用 `@st.cache_data` 讀取。

- [ ] **Step 1: 寫失敗測試**

用 `streamlit.testing.v1.AppTest`。測試時，用 `monkeypatch.setenv("ROUTERISK_CACHE_DIR", ...)` 指到 `tests/fixtures/route_cache/`，裡面放一組小的假路線 JSON；事故資料用真實的 parquet。

```python
def test_default_pair_renders():
    at = AppTest.from_file("app.py", default_timeout=60).run()
    assert not at.exception
    assert len(at.dataframe) == 1 and len(at.dataframe[0].value) >= 1

def test_same_start_end_shows_warning():
    at = AppTest.from_file("app.py").run()
    at.sidebar.selectbox[1].set_value(at.sidebar.selectbox[0].value).run()
    assert "起點與終點相同" in at.warning[0].value

def test_uncached_pair_in_cloud_mode():
    at = AppTest.from_file("app.py").run()
    at.sidebar.selectbox[0].set_value("內湖科學園區").run()   # fixture 裡沒有這組
    assert "尚未預先計算" in at.warning[0].value

def test_explain_tab_has_disclaimer():
    at = AppTest.from_file("app.py").run()
    assert any("不代表未來一定安全" in md.value for md in at.markdown)
```

本機版的 `GraphHopperError` 用 `monkeypatch` 讓 `fetch_routes` 拋出例外，再設定 `at.secrets["GRAPHHOPPER_KEY"] = "x"`，assert `at.error[0].value` 以「路線服務暫時無法使用」開頭。

- [ ] **Step 2: 執行測試，確認失敗**

Run: `.venv/bin/pytest tests/test_app.py -v`
Expected: FAIL

- [ ] **Step 3: 實作 `app.py` 與 `explain.md`**

- [ ] **Step 4: 執行全部測試**

Run: `.venv/bin/pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: 在瀏覽器裡實際操作**

用 `preview_start` 啟動 `.venv/bin/streamlit run app.py`，在 `.claude/launch.json` 設定 port 8501。用三組示範路線各試一次，切換雨天、夜間，再依序打開三個圖層。檢查畫面和設計文件第 7 節一致，並截圖。

- [ ] **Step 6: 用 impeccable 審查介面並修正**

呼叫 impeccable skill，用 `critique` 指令審查執行中的畫面。這個工具屬於它的「Operate」模式，也就是重視精準與克制的操作型介面。審查時截兩種寬度的圖：1280 像素代表同學的筆電，1920 像素代表投影。三組示範路線各截一張，另外截一張打開三個圖層的狀態。

修正時只能動 Streamlit 改得到的地方：元件的選擇與順序、文字、間距（`st.columns`、`st.divider`）、`config.toml` 的主題、folium 的樣式。需要注入 CSS 才能修的問題，記下來，不修。

把每項發現、處理方式（已修、不修與原因）寫進 `docs/visual.md`，修完重跑 `.venv/bin/pytest -q`，結果要全部 PASS，再截一次圖確認。

- [ ] **Step 7: Commit**

```bash
git add app.py src/routerisk/explain.md .streamlit/config.toml docs/visual.md tests/test_app.py tests/fixtures
git commit -m "feat: Streamlit 畫面、熱點清單與說明分頁"
```

---

### Task 10: 熱點抽查與參數敏感度

**Files:**
- Create: `scripts/sensitivity.py`
- Modify: `docs/validation.md`

**Interfaces:**
- Consumes: `DEMO_PAIRS`、`cache_dir`、`load_cached`、`score_routes`、`accidents_near`、`find_hotspots`、`match_restricted`。

- [ ] **Step 1: 寫 `scripts/sensitivity.py`**

對 `DEMO_PAIRS` 的每一組，在全天、全部天候的條件下計算兩件事：

- 緩衝區 20、30、50 公尺時，各路線的 `rank`。
- DBSCAN `eps` 為 50、100、150 公尺時，以 `eps=100` 的前五名熱點為基準，其他設定下是否有熱點的中心點落在基準中心點 100 公尺內。

輸出兩張 Markdown 表格到標準輸出。

- [ ] **Step 2: 執行並把表格貼進 `docs/validation.md`**

Run: `.venv/bin/python scripts/sensitivity.py`
Expected: 印出兩張表。排名翻轉時，在 `validation.md` 寫明是哪一組、在哪個緩衝區寬度翻轉。

- [ ] **Step 3: 熱點抽查**

挑 3 到 5 個示範路線上的熱點，到道安資訊查詢網（roadsafety.tw）查同一地點，記下兩邊的件數或排名、查詢日期，以及是否一致。

- [ ] **Step 4: 確認示範路線經過的地下道與橋梁**

列出三組示範路線經過的 `tunnel` 與 `bridge` 路段名稱，對照臺北市、新北市政府的公告，確認是否准許機車通行，結果記在 `validation.md`。如果發現 OSM 判斷錯誤，照實記下，不要改寫規則去配合單一路段。

- [ ] **Step 5: Commit**

```bash
git add scripts/sensitivity.py docs/validation.md
git commit -m "docs: 熱點抽查、禁行路段確認與參數敏感度結果"
```

---

### Task 11: 部署到 Streamlit Community Cloud

**Files:**
- Modify: `README.md`（加上執行方式、雲端網址、建置腳本的順序）
- Modify: `requirements.txt`（確認雲端需要的套件都在，版本固定）

- [ ] **Step 1: 檢查 repo 內容**

Run: `git ls-files | xargs du -ch | tail -1`，以及 `git ls-files | grep -E "secrets.toml$|\.pbf$|\.zip$"`
Expected: 總大小小於 20 MB，第二個指令沒有任何輸出。

- [ ] **Step 2: 推上 GitHub（需要使用者同意）**

由使用者在 GitHub 建立 repo，提供網址。執行者先向使用者確認 repo 是公開還是私人，得到同意後才 `git remote add origin <url>` 並 `git push -u origin main`。

- [ ] **Step 3: 在 Streamlit Community Cloud 部署（使用者操作）**

由使用者登入 share.streamlit.io，選擇這個 repo、`main` 分支與 `app.py`。雲端版不需要設定 secrets。

- [ ] **Step 4: 驗證雲端版**

用瀏覽器打開部署網址，三組示範路線各試一次，確認比較表、熱點清單與說明分頁都正常，而且側欄沒有地圖點選的提示。截圖作為證據。

- [ ] **Step 5: Commit**

```bash
git add README.md requirements.txt
git commit -m "docs: 部署說明與雲端網址"
git push
```
