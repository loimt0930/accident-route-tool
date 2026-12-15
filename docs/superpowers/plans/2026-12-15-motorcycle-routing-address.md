# 機車路線自建與地址輸入實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把候選路線從 GraphHopper 汽車路線改成工具自己在 OSM 路網上算的機車路線（算路線時就排除禁行路段），並讓線上版可以輸入地址、地名或在地圖上點選起訖點。

**Architecture:** 離線腳本 `scripts/build_graph.py` 從 OSM 建出雙北機車路網（路口為節點、路段幾何存在邊上），存成 `data/processed/moto_graph.npz` 進版控。`routerisk/router.py` 載入路網，用 scipy 最短路徑與懲罰法算最多 3 條路線，輸出沿用 `routing.Route`，下游的計分、熱點與地圖不動。地址搜尋用 Photon，透過 `streamlit-searchbox` 邊打邊查。GraphHopper 相關程式、快取與金鑰全部移除。

**Tech Stack:** Python 3.11、numpy、scipy（`sparse.csgraph`、`spatial.cKDTree`）、shapely 2、pyproj、osmium（只在建置腳本用）、requests、Streamlit 1.68、streamlit-searchbox、folium、pytest。

**Spec:** `docs/superpowers/specs/2026-12-15-motorcycle-routing-address-design.md`

## Global Constraints

- 範圍 BBOX 沿用 `routerisk.accidents.BBOX`。座標計算用 TWD97（EPSG:3826）。
- 路網收的 highway：trunk、primary、secondary、tertiary、unclassified、residential、living_street 與各自的 `_link`，以及有名稱的 service。不收 motorway、motorway_link、construction、proposed。
- 排除：`is_restricted()` 判為禁行（明確與推論都算）並套用修正清單；`access`、`vehicle`、`motor_vehicle` 為 no 或 private，除非 `motorcycle` 為 yes 或 designated。
- 預設速度（km/h）：trunk 60、primary 50、secondary 45、tertiary 40、unclassified 與 residential 30、living_street 與 service 20，`_link` 同主類別；有 `maxspeed` 用它。乘機車市區折減係數 0.8。號誌節點（`highway=traffic_signals`）每經過一次加 15 秒。這些放在 `graph.py` 的同一個設定區。
- 候選路線：懲罰係數 1.4；與已選路線重疊超過 80%（長度）或時間超過最快 1.5 倍就捨棄並加重懲罰再試，最多試 6 次；最多 3 條。
- 吸附距離超過 300 公尺時提示「定位點離道路較遠」。
- 路網檔 50 MB 以下，線上版載入 5 秒內，單次算路線 3 秒內。
- Photon：`https://photon.komoot.io/api/`，帶 `bbox`、`limit`，User-Agent 用 `accident-route-tool (course project)`，不含個人資訊；逾時 3 秒；輸入停止約 0.3 秒再查。
- 測試不連網。Photon 一律以假函式取代。
- 修正清單 `data/restricted_overrides.csv` 欄位：`osm_way_id,action,direction,reason,source,checked`；`action` 為 ban 或 allow；`direction` 為 both、forward、backward（相對 way 的節點順序）。
- 介面文字用「臺」，不可以把路線說成「安全」。不注入自訂 CSS。
- 測試用 `.venv/bin/pytest`。commit 訊息結尾加 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。推上 GitHub（會觸發線上版重新部署）前先問使用者。

## Review Focus

1. **起訖點吸附到孤立的小路網**（校園內部道路、被禁行路段隔開的匝道區）：應該仍找得到路線。做法是路網只保留最大的強連通分量。測試放在 Task 2、3。
2. **兩個地點很近，吸附後是同一個點**：顯示「起點與終點相同」，不算路線，也不報錯。測試放在 Task 5。
3. **只找到一條路線**（例如很短的行程）：比較表與結論句正常顯示。舊文字「唯一不經過禁行機車路段的路線」已經不對，要改成「只找到這一條路線」。測試放在 Task 5。
4. **Photon 失敗、逾時或回傳空結果**：搜尋框顯示退回訊息，常用地點與地圖點選照常可用，頁面不出錯。測試放在 Task 7。
5. **地圖點選或搜尋結果在 BBOX 外**：提示換地點，不算路線。測試放在 Task 5、7。

---

### Task 1: 禁行修正清單與方向

**Files:**
- Create: `data/restricted_overrides.csv`
- Modify: `src/routerisk/restricted.py`、`scripts/build_restricted.py`
- Test: `tests/test_restricted.py`

**Interfaces:**
- Produces: `load_overrides(path: Path) -> pd.DataFrame`（欄位同 Global Constraints，`osm_way_id` 為 int）；`OVERRIDES_PATH`（`ROOT/data/restricted_overrides.csv`）；`apply_override(way_id: int, reason: str | None, overrides: pd.DataFrame) -> tuple[str | None, str]`，回傳（禁行原因或 None, 方向 both/forward/backward）；`extract_restricted(osm_path, bbox=BBOX, overrides=None)` 的輸出多一欄 `direction`。

- [ ] **Step 1: 找出三處官方禁行的 way id**：用 osmium 掃 `taiwan-latest.osm.pbf`，找堤頂大道一段往南（港墘路至南京東路）、大直橋往明水路的匝道、環河北路往南（社中街至民生西路）的 way（依名稱、起訖路口節點與單向方向判斷）。若是雙向 way，記錄禁行方向。寫入 CSV，`source` 填 `data.gov.tw 資料集 158072`，`checked` 填 `2026-12-15`。
- [ ] **Step 2: 查證推論禁行的跨河橋梁與隧道**：列出 `reason == "inferred"` 且名稱不含「快速」「交流道」「匝道」「高架」「國道」「快速公路」的路段名稱，逐一查官方公告、維基百科或新聞，確定一般機車可通行的加 `allow`（至少自強隧道），查不到來源的維持禁行。查證結果整理成表，留給 Task 8 寫進 `docs/validation.md`。
- [ ] **Step 3: 寫失敗的測試**

```python
def test_load_overrides_rejects_bad_action(tmp_path): ...   # action="maybe" → ValueError
def test_override_ban_and_allow():
    ov = pd.DataFrame({"osm_way_id": [1, 2], "action": ["ban", "allow"], "direction": ["forward", "both"],
                       "reason": ["", ""], "source": ["x", "y"], "checked": ["2026-12-15"] * 2})
    assert apply_override(1, None, ov) == ("explicit", "forward")
    assert apply_override(2, "inferred", ov) == (None, "both")
    assert apply_override(3, "inferred", ov) == ("inferred", "both")
def test_overrides_file_is_valid():
    ov = load_overrides(OVERRIDES_PATH)
    assert len(ov[ov.action == "ban"]) >= 3 and len(ov[ov.action == "allow"]) >= 1
```

- [ ] **Step 4: 跑測試確認失敗**：`.venv/bin/pytest tests/test_restricted.py -q`，預期 ImportError。
- [ ] **Step 5: 實作** `load_overrides`、`apply_override`，並讓 `extract_restricted` 對每條 way 套用修正（allow 的不輸出，ban 的即使原規則通過也輸出），輸出加 `direction`。`build_restricted.py` 傳入 `load_overrides(OVERRIDES_PATH)`。
- [ ] **Step 6: 跑測試確認通過**，再跑 `.venv/bin/python scripts/build_restricted.py` 重建 parquet，確認三處禁行在檔案中、自強隧道不在。
- [ ] **Step 7: Commit**（CSV、restricted.py、build_restricted.py、parquet、summary json、測試）

### Task 2: 建機車路網

**Files:**
- Create: `src/routerisk/graph.py`、`scripts/build_graph.py`、`data/processed/moto_graph.npz`
- Modify: `requirements.txt`（加 `scipy==1.17.1`）
- Test: `tests/test_graph.py`

**Interfaces:**
- Consumes: Task 1 的 `is_restricted`、`apply_override`、`load_overrides`、`structure_of`。
- Produces（`graph.py`）：
  - `SPEED_KMH: dict[str, float]`、`URBAN_FACTOR = 0.8`、`SIGNAL_DELAY_S = 15`。
  - `allowed_directions(tags: Mapping[str, str], way_id: int, overrides: pd.DataFrame) -> tuple[bool, bool]`：（順向可走, 逆向可走），已考慮 highway 種類、禁行、修正清單方向、access 規則、oneway（yes、1、-1、roundabout）。
  - `speed_kmh(tags) -> float`：maxspeed 優先，解析失敗退回預設，再乘 `URBAN_FACTOR`。
  - `Graph` dataclass：`node_xy: np.ndarray (n,2) TWD97`、`u, v: int32`、`length_m, time_s: float32`、`way_id: int64`、`forward: bool`（邊方向是否與 way 節點順序相同）、`name_idx: int32`、`names: np.ndarray[str]`、`structure: int8`（0 road、1 bridge、2 tunnel）、`geom_ptr: int32 (m+1)`、`geom_xy: float32 (k,2)`（每條邊的折線，從 u 到 v）。
  - `save_graph(g: Graph, path: Path)`、`load_graph(path: Path) -> Graph`。
  - `build_graph(osm_path: Path, bbox=BBOX, overrides=None) -> Graph`：兩趟掃描（先數節點被幾條可用 way 使用以找出路口，再切邊），號誌延滯加在經過號誌節點的邊上，最後只保留最大的強連通分量。

- [ ] **Step 1: 寫失敗的測試**

```python
def test_oneway_and_reverse():
    assert allowed_directions({"highway": "primary", "oneway": "yes"}, 1, EMPTY) == (True, False)
    assert allowed_directions({"highway": "primary", "oneway": "-1"}, 1, EMPTY) == (False, True)
def test_excluded_kinds():
    assert allowed_directions({"highway": "motorway"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "service"}, 1, EMPTY) == (False, False)          # 沒有名稱
    assert allowed_directions({"highway": "primary", "motorcycle": "no"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "residential", "access": "private"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "residential", "access": "no", "motorcycle": "yes"}, 1, EMPTY) == (True, True)
def test_override_direction():    # ban forward 只關掉順向
    assert allowed_directions({"highway": "secondary"}, 7, ban_forward_7) == (False, True)
def test_speed():
    assert speed_kmh({"highway": "primary"}) == pytest.approx(40.0)
    assert speed_kmh({"highway": "primary", "maxspeed": "60"}) == pytest.approx(48.0)
    assert speed_kmh({"highway": "primary", "maxspeed": "abc"}) == pytest.approx(40.0)
def test_build_small_osm(tmp_path):   # 用 osmium 寫一個小 .osm：十字路口、一條單行道、一段孤立道路、一個號誌節點
    g = build_graph(path, bbox=..., overrides=EMPTY)
    # 孤立道路被丟掉；單行道只有一個方向的邊；經過號誌的邊 time_s 多 15 秒；save/load 後陣列相同
```

- [ ] **Step 2: 跑測試確認失敗**：`.venv/bin/pytest tests/test_graph.py -q`。
- [ ] **Step 3: 實作 `graph.py`**（osmium 只在 `build_graph` 內匯入，線上版不需要）。強連通分量用 `scipy.sparse.csgraph.connected_components(connection="strong")`。
- [ ] **Step 4: 跑測試確認通過。**
- [ ] **Step 5: 寫 `scripts/build_graph.py` 並執行**，印出節點數、邊數、檔案大小與載入時間。檔案超過 50 MB 時，先把 `geom_xy` 改存相對座標的 int16 或簡化幾何（容差 2 公尺）再試。
- [ ] **Step 6: Commit**

### Task 3: 路線計算

**Files:**
- Create: `src/routerisk/router.py`
- Modify: `src/routerisk/routing.py`（加 `ways` 欄位）
- Test: `tests/test_router.py`

**Interfaces:**
- Consumes: Task 2 的 `Graph`、`load_graph`。
- Produces：
  - `routing.Route` 加欄位 `ways: list[tuple[int, bool]] = field(default_factory=list)`（way id、是否順向）。
  - `GRAPH_PATH`（`ROOT/data/processed/moto_graph.npz`）。
  - `Snap` dataclass：`edge: int`、`offset_m: float`（從 u 沿邊的距離）、`dist_m: float`（點到邊的距離）、`xy: tuple[float, float]`。
  - `snap(g: Graph, lonlat: LonLat) -> Snap`：用 `geom_xy` 頂點建 cKDTree 找候選，再在候選邊上投影找最近點。
  - `find_routes(g: Graph, start: LonLat, end: LonLat) -> list[Route]`：最多 3 條，依時間排序；起訖吸附到同一點或不連通時回傳 `[]`。Route 的 `details` 有 `street_name` 與 `road_environment`（值為 bridge、tunnel、road）兩種區間，格式同 GraphHopper（`[from_idx, to_idx, value]`，索引對 `coords`）。
- 參數常數：`PENALTY = 1.4`、`MAX_OVERLAP = 0.8`、`MAX_TIME_RATIO = 1.5`、`MAX_TRIES = 6`、`MAX_ROUTES = 3`、`FAR_SNAP_M = 300`。

- [ ] **Step 1: 寫失敗的測試**（小型人工 `Graph`，直接用陣列建）

```python
def test_fastest_follows_oneway(): ...            # 單行道只能單向用
def test_snap_projects_onto_edge(): ...           # 點在長邊中間時 offset_m ≈ 一半長度，dist_m 為垂直距離
def test_alternatives_distinct(): ...             # 有兩條平行路時回傳 2 條，重疊 < 80%
def test_alternative_too_slow_dropped(): ...      # 另一條慢 2 倍時只回傳 1 條
def test_same_snap_returns_empty(): ...
def test_details_intervals_cover_coords():        # street_name 區間連續覆蓋 0..len(coords)-1
def test_real_graph_demo_pairs_are_legal():       # 用 GRAPH_PATH 與 DEMO_PAIRS：每組 ≥2 條，
    # 每條的 ways 都不在 restricted_roads（依 direction）裡；單次 find_routes < 3 秒
def test_real_graph_avoids_official_bans(): ...   # 設計穿越三處官方禁行最快的起訖點，路線的 ways 不含那些 id 與方向
def test_real_graph_can_use_ziqiang_tunnel(): ... # 士林到內湖方向的起訖點，至少一條路線經過自強隧道
```

- [ ] **Step 2: 跑測試確認失敗。**
- [ ] **Step 3: 實作 `router.py`。** 起訖點不在節點上，做法：每次查詢把路網的權重矩陣加上兩個虛擬節點（起點連到吸附邊的可走端點、端點連到終點，權重依 `offset_m` 比例分配該邊的時間），再用 `csgraph.dijkstra(indices=src, return_predecessors=True)`。建 `csr_matrix` 前先對重複的 (u, v) 取最小值（`csr_matrix` 會加總重複項）。懲罰法：每選定一條，把它用到的邊權重乘 `PENALTY`，捨棄的那次再乘一次。還原路線時串接各邊的 `geom_xy`，起訖兩端截到吸附點。路網用模組層級快取只載入一次。
- [ ] **Step 4: 跑測試確認通過。**
- [ ] **Step 5: Commit**

### Task 4: 行車時間檢查與校準

**Files:**
- Create: `scripts/compare_times.py`
- Test: 無（分析腳本），結果寫入 `docs/validation.md` 草稿段落（Task 8 整理）

**Interfaces:**
- Consumes: `data/route_cache/`（舊 GraphHopper 快取，仍在）、`restricted.match_restricted`、Task 3 的 `find_routes`。

- [ ] **Step 1: 寫腳本**：讀 90 組快取，挑出沒有被標記禁行的 GraphHopper 路線（58 條），對同一組起訖點用 `find_routes` 的最快路線比較時間與距離，印出每條的比值、中位數與四分位數。
- [ ] **Step 2: 執行**：`.venv/bin/python scripts/compare_times.py`。中位數時間差距在 30% 以內就通過；超過時調整 `URBAN_FACTOR` 或 `SIGNAL_DELAY_S`，重建路網（Task 2 Step 5）後再跑，最多三輪，記錄每輪參數與結果。
- [ ] **Step 3: 複製一份舊快取到 `tests/fixtures/graphhopper_cache/`**（只留這 58 條所屬的檔案），讓這個檢查在 Task 5 刪除快取後仍可重跑；腳本改讀這個位置。
- [ ] **Step 4: Commit**（腳本、fixture、若有調整的 `graph.py` 與路網檔）

### Task 5: 畫面改用自建路線，移除 GraphHopper

**Files:**
- Modify: `app.py`、`src/routerisk/scoring.py`、`src/routerisk/mapview.py`、`src/routerisk/places.py`、`src/routerisk/routing.py`、`src/routerisk/restricted.py`、`scripts/sensitivity.py`、`tests/test_app.py`、`tests/test_scoring.py`、`tests/test_mapview.py`、`tests/test_places.py`
- Delete: `src/routerisk/candidates.py`、`scripts/build_route_cache.py`、`scripts/check_graphhopper.py`、`data/route_cache/`、`tests/fixtures/route_cache/`、`tests/test_candidates.py`、`tests/test_routing.py` 中測 GraphHopper 的部分

**Interfaces:**
- Consumes: Task 3 的 `find_routes`、`load_graph`、`snap`、`FAR_SNAP_M`。
- Produces：
  - `scoring.ONLY_ROUTE_TEXT = "只找到這一條路線"`（取代 `ONLY_LEGAL_TEXT`）；`score_routes(routes, acc, buffer_m=BUFFER_M)`（拿掉 `hits`，`restricted` 欄位刪除，全部參與排名）。
  - `restricted.restricted_near(restricted: pd.DataFrame, lines: list[shapely.LineString], margin_m: float = 300) -> list[shapely.LineString]`。
  - `mapview.build_map(routes, scores, hotspots, near, restricted_lines, heat, selected, layers=..., endpoints=None)`：`hits` 參數換成 `restricted_lines`（黑色虛線，tooltip「禁行機車路段（路線已避開）」）。
  - 側欄：起點、終點各一個 `selectbox`（10 個常用地點，Task 7 再換成搜尋框）加「點地圖時設定」；點選位置存在 `st.session_state["clicks"]`，與現在本機版的行為相同，但不再區分本機與雲端。

- [ ] **Step 1: 改測試**
  - `test_scoring.py`：一條路線時 `compare == ONLY_ROUTE_TEXT`，結論句含「只找到這一條路線」；刪掉禁行排除相關測試。
  - `test_app.py`：刪掉快取、金鑰、GraphHopper 相關測試與 fixture；新增 `test_default_pair_renders`（預設臺大正門→臺北車站，比較表至少 2 列）、`test_same_snapped_point_warns`（兩個點擊相距 5 公尺 → 顯示「起點與終點相同」，不呼叫 `find_routes`）、`test_click_outside_bbox_warns`、`test_no_route_found_message`（monkeypatch `find_routes` 回傳 `[]`）、`test_far_snap_hint`（吸附距離 > 300 公尺時側欄出現「定位點離道路較遠」）。
  - `test_mapview.py`：`build_map` 用新參數，`restricted_lines` 畫成虛線。
  - `test_places.py`：刪 `cached_destinations` 測試，保留「地點不在禁行路段上」。
- [ ] **Step 2: 跑測試確認失敗。**
- [ ] **Step 3: 實作**：照 Interfaces 改 scoring、mapview、restricted；`places.py` 刪 `cache_dir`、`cached_destinations`；`routing.py` 只留 `Route`、`LonLat` 與座標轉換；`app.py` 用 `@st.cache_resource` 載入路網、`@st.cache_data` 包 `find_routes`；比較表說明文字改為「每公里事故是路線兩側 30 公尺內的事故數除以路線長度，排名依每公里事故由少到多。路線由工具在 OpenStreetMap 道路上計算，已避開禁行機車路段，行車時間是估計值。」地圖說明的「黑色虛線：禁行機車路段」改為「黑色虛線：路線附近的禁行機車路段（路線已避開）」。`sensitivity.py` 改用 `find_routes`。刪除 Files 列出的檔案。`.streamlit/secrets.toml` 不動，但程式不再讀它。
- [ ] **Step 4: 跑全部測試**：`.venv/bin/pytest -q`，全部通過。
- [ ] **Step 5: 本機開 app 操作一次**（preview_start），三組示範與一次地圖點選，截圖確認。
- [ ] **Step 6: Commit**

### Task 6: 重算示範數字，更新簡報

**Files:**
- Modify: `docs/slides/build/build.js`、`docs/slides/build/notes.js`、`docs/slides/build/assets/*`、`docs/slides/期末簡報_機車路線事故比較.pptx` 與 `.pdf`

- [ ] **Step 1: 跑 `scripts/sensitivity.py`**，取得三組示範在 20、30、50 公尺下的每公里事故、時間、距離、事故數、A1 與排名。若某組只剩一條路線或三條幾乎相同，回報後再決定是否換示範組合（在 `places.DEMO_PAIRS` 改）。
- [ ] **Step 2: 本機啟動 app，用 scratchpad 的 `shots/shoot.js`（改指向 localhost）重拍截圖**，重做 `assets` 裡的裁切圖。
- [ ] **Step 3: 改 `build.js`、`notes.js`**：示範表、敏感度圖數值、系統流程（GraphHopper 改成自建路網）、禁行判斷頁（改成「算路線時排除」與官方清單核對）、限制頁（行車時間為估計值、忠孝西路夜間開放未處理）、結論頁。
- [ ] **Step 4: 重建 pptx，跑 `validate.py`，轉 PDF 逐頁看圖檢查**（文字溢出、重疊）。
- [ ] **Step 5: Commit**

### Task 7: 地址搜尋

**Files:**
- Create: `src/routerisk/geocode.py`
- Modify: `app.py`、`requirements.txt`（加 `streamlit-searchbox==0.1.24`）
- Test: `tests/test_geocode.py`、`tests/test_app.py`

**Interfaces:**
- Produces：
  - `Place` dataclass：`label: str`（例如「臺大檔案館（中正區）」）、`lonlat: LonLat`、`kind: str`（OSM 的 key:value）。
  - `search(query: str, get=requests.get) -> list[Place]`：空字串回傳 10 個常用地點；否則呼叫 Photon，限 BBOX，合併同名同區，公車站排在其他結果之後，最多 8 筆；失敗或逾時丟 `GeocodeError`。
  - `GeocodeError(Exception)`。

- [ ] **Step 1: 寫失敗的測試**

```python
def test_empty_query_returns_common_places(): assert [p.label for p in search("")][:2] == ["臺大正門", "臺北車站"]
def test_parses_and_labels(fake_get_returning_fixture_json): ...   # label 含行政區
def test_dedupes_and_bus_stops_last(): ...
def test_outside_bbox_dropped(): ...
def test_timeout_raises_geocode_error(): ...                        # get 丟 requests.Timeout
```

並在 `test_app.py` 加 `test_geocode_failure_falls_back`：monkeypatch `geocode.search` 丟 `GeocodeError`，頁面不出錯，顯示「地址搜尋暫時無法使用，請改選常用地點或在地圖上點選」。

- [ ] **Step 2: 跑測試確認失敗。**
- [ ] **Step 3: 實作 `geocode.py`**（結果以 `functools.lru_cache` 依查詢字串快取），`app.py` 側欄把起點、終點的 `selectbox` 換成 `st_searchbox(search_fn, debounce=300, default_options=常用地點)`；選定後在下方用小字顯示實際定位到的名稱。地圖點選仍會覆蓋搜尋結果，並沿用現有的說明文字。若 `streamlit-searchbox` 在 Streamlit 1.68 無法運作，改用 `st.text_input` 加 `selectbox` 列出結果（兩步驟），並在回報中說明。
- [ ] **Step 4: 跑全部測試。**
- [ ] **Step 5: 本機操作**：輸入「松山車站」「羅斯福路四段」各一次，確認建議清單與路線；關掉網路模擬 Photon 失敗（或 monkeypatch）確認退回訊息。
- [ ] **Step 6: Commit**，問使用者是否推上 GitHub；推上後用瀏覽器在線上版操作一次地址輸入與三組示範。

### Task 8: 文件更新

**Files:**
- Modify: `docs/validation.md`、`README.md`、`src/routerisk/explain.md`、`docs/design.md`

- [ ] **Step 1: `docs/validation.md`**：新增「禁行規則與官方資料的核對」（官方 5 筆比對表、修正清單內容與來源、推論路段查證表）；第 2 節的 GraphHopper 比對與 2.2 改成「改版前的紀錄」小節並說明為何改版；新增「行車時間檢查」（Task 4 結果與參數）；第 4 節敏感度表換成 Task 6 的數字；新增「路網」小節（節點數、邊數、90 組常用起訖點中找到 3、2、1 條路線的組數，由一個小腳本算出）。
- [ ] **Step 2: `explain.md`**：路線來源、行車時間是估計值、地址搜尋的精度限制（門牌常查不到）、忠孝西路夜間開放未處理。
- [ ] **Step 3: `README.md` 與 `docs/design.md`**：線上版說明改成「可輸入地址或在地圖上點選」，design.md 末尾加一節「12/15 改版」指向新的設計文件。
- [ ] **Step 4: 用 zh-tw-writing 的 `check_zh.py` 檢查新寫的段落並修正。**
- [ ] **Step 5: Commit**

### Task 9: 書面報告更新

**Files:**
- Modify: `docs/report/report_text.py`、`docs/report/make_figures.py`、`docs/report/figures/*`、輸出的 docx 與 pdf

- [ ] **Step 1: 改 `report_text.py`**：二（三）候選路線、三（一）禁行判斷、四 工具介面（地址輸入）、五 示範結果（表 3）、六（二）禁行比對（官方清單核對取代 GraphHopper 測試，表 4 改寫）、六（四）敏感度、七 限制、八 結論；參考文獻加入資料集 158072 與 Photon。
- [ ] **Step 2: 改 `make_figures.py` 的數值**，重做圖 1（系統流程，取自新簡報第 5 頁）、圖 2、圖 3（新截圖）、圖 4。
- [ ] **Step 3: 重建報告**，跑 `check_zh.py`，轉 PDF 看版面。
- [ ] **Step 4: Commit**
