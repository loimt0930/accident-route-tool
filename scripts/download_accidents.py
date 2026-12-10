"""下載 114 年傷亡道路交通事故資料（政府資料開放平臺資料集 177136）並解壓。

用法：python scripts/download_accidents.py
結果：data/raw/114年傷亡道路交通事故資料.zip 與解壓後的 CSV 放在 data/raw/extracted/
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import requests

DATASET_ID = 177136
DOWNLOAD_URL = (
    "https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/"
    "FCD9C2D4-CB71-4EAA-AA4C-B088E5FE3157/resource/"
    "EF9B9192-7E4D-4E48-BF8A-AA3D4B298788/download"
)

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
ZIP_PATH = RAW_DIR / "114年傷亡道路交通事故資料.zip"
EXTRACT_DIR = RAW_DIR / "extracted"


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    tmp.rename(dest)


def decode_name(info: zipfile.ZipInfo) -> str:
    """Windows 壓縮的 ZIP 常把中文檔名存成 cp950，zipfile 會誤解成 cp437。"""
    if info.flag_bits & 0x800:  # 已標記 UTF-8
        return info.filename
    raw = info.filename.encode("cp437")
    for enc in ("utf-8", "cp950"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return info.filename


def extract(zip_path: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = Path(decode_name(info)).name  # 只取檔名，避免路徑跳脫
            target = out_dir / name
            with zf.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            written.append(target)
    return written


def main() -> int:
    if ZIP_PATH.exists():
        print(f"已有 {ZIP_PATH.name}，略過下載")
    else:
        print(f"下載資料集 {DATASET_ID} ...")
        download(DOWNLOAD_URL, ZIP_PATH)
        print(f"完成，{ZIP_PATH.stat().st_size / 1e6:.1f} MB")
    files = extract(ZIP_PATH, EXTRACT_DIR)
    for p in sorted(files):
        print(f"  {p.name}  {p.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
