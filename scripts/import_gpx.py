#!/usr/bin/env python3
"""把佳明导出的 GPX 轨迹做成记录页里的地图卡片。

佳明 MCP 只给距离/心率/配速等汇总，没有坐标；轨迹要自己在佳明 Connect
「活动详情 → 右上角 … → 导出 GPX」导出，再喂给这个脚本。

输出两样东西，叠在一起显示：
  track.jpg  高德路网底图（静态图，浏览器零外部请求；暗色主题用 CSS 反相）
  track.svg  轨迹线 + 起终点 + 比例尺 + 署名（内联进页面，跟随主题换色）

没网时加 `--svg` 只出 track.svg（纯形状，底图留白）。

用法：
    python scripts/import_gpx.py ~/Downloads/活动.gpx 2026-12-15-easy-12k
    python scripts/import_gpx.py ~/Downloads/gpx/          # 批量：按日期对号入座
    python scripts/import_gpx.py x.gpx 2026-12-15-easy-12k --svg

原始 GPX 不要提交，里面是精确坐标。
"""

from __future__ import annotations

import math
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 画布坐标系（SVG viewBox 与底图共用），页面上按卡片宽度缩放
CANVAS_W, CANVAS_H = 1240, 744
CANVAS_PAD = 90          # 纯形状模式留白
TRACK_RGB = (14, 116, 144)
START_RGB = (34, 197, 94)
END_RGB = (245, 158, 11)

TILE_URL = (
    "https://webrd0{server}.is.autonavi.com/appmaptile"
    "?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}"
)
TILE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RunlogBot/1.0 (+blog)"
CACHE_DIR = Path(__import__("tempfile").gettempdir()) / "runlog-tiles"

# GPX 抽稀
MIN_STEP_M = 4.0
RDP_EPS_M = 1.2


# ---------- GPX ----------

def read_gpx(path: Path) -> tuple[list[tuple[float, float]], str | None]:
    """返回 (轨迹点, 首个时间戳)。时间戳用来匹配当天的记录。"""
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    root = ET.parse(path).getroot()
    pts: list[tuple[float, float]] = []
    first_time: str | None = None
    for node in root.findall(".//g:trkpt", ns) or root.findall(".//{*}trkpt"):
        try:
            pts.append((float(node.get("lat")), float(node.get("lon"))))
        except (TypeError, ValueError):
            continue
        if first_time is None:
            t = node.find("g:time", ns) or node.find("{*}time")
            if t is not None and t.text:
                first_time = t.text.strip()
    if not pts:
        raise SystemExit(f"{path} 里没找到 trkpt，确认导出的是 GPX 轨迹而不是路线")
    return pts, first_time


def haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def decimate(pts, min_step: float):
    out = [pts[0]]
    for p in pts[1:]:
        if haversine(out[-1], p) >= min_step:
            out.append(p)
    if out[-1] != pts[-1]:
        out.append(pts[-1])
    return out


def _perp_dist(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def rdp_idx(points, eps: float):
    keep = [0, len(points) - 1]
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        a, b = points[i], points[j]
        idx, best = -1, 0.0
        for k in range(i + 1, j):
            d = _perp_dist(points[k], a, b)
            if d > best:
                idx, best = k, d
        if best > eps:
            keep.append(idx)
            stack.append((i, idx))
            stack.append((idx, j))
    return sorted(set(keep))


def simplify(pts):
    pts = decimate(pts, MIN_STEP_M)
    lat0 = pts[0][0]
    scale_x = 111320.0 * math.cos(math.radians(lat0))
    proj = [((lon - pts[0][1]) * scale_x, (lat - pts[0][0]) * 110540.0) for lat, lon in pts]
    return [pts[i] for i in rdp_idx(proj, RDP_EPS_M)]


# ---------- 坐标 ----------

WGS_A = 6378245.0
WGS_EE = 0.00669342162296594323


def _out_of_china(lat: float, lon: float) -> bool:
    return not (73.66 < lon < 135.05 and 3.86 < lat < 53.55)


def _tf_lat(x: float, y: float) -> float:
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _tf_lon(x: float, y: float) -> float:
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def wgs2gcj(lat: float, lon: float):
    """WGS84（佳明/GPX）→ GCJ02（高德瓦片），否则轨迹和路网差几百米。"""
    if _out_of_china(lat, lon):
        return lat, lon
    dlat = _tf_lat(lon - 105.0, lat - 35.0)
    dlon = _tf_lon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = 1 - WGS_EE * math.sin(radlat) ** 2
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((WGS_A * (1 - WGS_EE)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (WGS_A / sqrtmagic * math.cos(radlat) * math.pi)
    return lat + dlat, lon + dlon


def lonlat_to_px(lon: float, lat: float, z: int):
    n = 256.0 * (2 ** z)
    x = (lon + 180.0) / 360.0 * n
    siny = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + siny) / (1 - siny)) / (4 * math.pi)) * n
    return x, y


# ---------- 底图 ----------

def _fetch_tile(z: int, x: int, y: int) -> Path | None:
    cache = CACHE_DIR / str(z) / str(x)
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{y}.png"
    if target.exists() and target.stat().st_size > 500:
        return target
    for attempt in range(3):
        server = 1 + (x + y + attempt) % 4
        url = TILE_URL.format(server=server, x=x, y=y, z=z)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": TILE_UA})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
            if data[:4] != b"\x89PNG":
                raise ValueError("not a png")
            target.write_bytes(data)
            return target
        except Exception:
            continue
    return None


def _pick_zoom(bbox, w: int, h: int) -> int:
    for z in range(17, 11, -1):
        x0, y0 = lonlat_to_px(bbox[0], bbox[3], z)
        x1, y1 = lonlat_to_px(bbox[2], bbox[1], z)
        if (x1 - x0) <= w and (y1 - y0) <= h:
            return z
    return 12


def render_basemap(pts_gcj, out_img: Path):
    """抓瓦片拼底图（不画轨迹），返回 (画布内的像素点序列, 米/像素)。"""
    from PIL import Image

    lons = [p[1] for p in pts_gcj]
    lats = [p[0] for p in pts_gcj]
    bbox = (min(lons), min(lats), max(lons), max(lats))
    z = _pick_zoom(bbox, CANVAS_W, CANVAS_H)

    x0p, y0p = lonlat_to_px(bbox[0], bbox[3], z)
    x1p, y1p = lonlat_to_px(bbox[2], bbox[1], z)
    cx, cy = (x0p + x1p) / 2, (y0p + y1p) / 2
    left, top = cx - CANVAS_W / 2, cy - CANVAS_H / 2

    tx0, ty0 = int(left // 256), int(top // 256)
    tx1, ty1 = int((left + CANVAS_W) // 256), int((top + CANVAS_H) // 256)
    cols, rows = tx1 - tx0 + 1, ty1 - ty0 + 1
    if cols * rows > 60:
        raise RuntimeError(f"需要 {cols * rows} 张瓦片，太多，缩小范围")

    canvas = Image.new("RGB", (cols * 256, rows * 256), (238, 238, 238))
    jobs = [(tx0 + i, ty0 + j) for i in range(cols) for j in range(rows)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda t: (t, _fetch_tile(z, t[0], t[1])), jobs))
    missing = 0
    for (tx, ty), path in results:
        if path is None:
            missing += 1
            continue
        with Image.open(path) as tile:
            tile.info.pop("transparency", None)
            canvas.paste(tile.convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
    if missing > len(jobs) // 2:
        raise RuntimeError(f"{missing}/{len(jobs)} 张瓦片下载失败")

    img = canvas.crop(
        (int(left - tx0 * 256), int(top - ty0 * 256),
         int(left - tx0 * 256) + CANVAS_W, int(top - ty0 * 256) + CANVAS_H)
    )
    out_img.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_img, "JPEG", quality=86, optimize=True, progressive=True)

    px = []
    for lat, lon in pts_gcj:
        x, y = lonlat_to_px(lon, lat, z)
        px.append((x - left, y - top))
    lat0 = sum(p[0] for p in pts_gcj) / len(pts_gcj)
    m_per_px = 156543.03392 * math.cos(math.radians(lat0)) / (2 ** z)
    return px, m_per_px


def fit_to_canvas(pts):
    """把经纬度点等比铺进画布，返回 (画布像素点, 米/像素)。"""
    lat0 = sum(p[0] for p in pts) / len(pts)
    lon0 = sum(p[1] for p in pts) / len(pts)
    scale_x = 111320.0 * math.cos(math.radians(lat0))
    xy = [((lon - lon0) * scale_x, -(lat - lat0) * 110540.0) for lat, lon in pts]
    xs = [p[0] for p in xy]
    ys = [p[1] for p in xy]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    inner_w, inner_h = CANVAS_W - 2 * CANVAS_PAD, CANVAS_H - 2 * CANVAS_PAD
    k = min(inner_w / span_x, inner_h / span_y)
    off_x = CANVAS_PAD + (inner_w - span_x * k) / 2
    off_y = CANVAS_PAD + (inner_h - span_y * k) / 2
    px = [(off_x + (x - min_x) * k, off_y + (y - min_y) * k) for x, y in xy]
    return px, 1.0 / k


# ---------- 叠加层 SVG ----------

def write_overlay_svg(px, m_per_px: float, out: Path, credit: bool) -> None:
    """轨迹线、起终点、比例尺、（可选）底图署名；颜色交给 CSS 的 currentColor。"""
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in px)
    sx, sy = px[0]
    ex, ey = px[-1]

    bar_m = 100.0
    for cand in (100, 200, 500, 1000, 2000, 5000):
        if 80 <= cand / m_per_px <= 220:
            bar_m = cand
    bar_px = bar_m / m_per_px
    bar_x, bar_y = 36.0, CANVAS_H - 34.0
    bar_label = f"{int(bar_m)} m" if bar_m < 1000 else f"{bar_m / 1000:g} km"

    credit_svg = ""
    if credit:
        credit_svg = (
            f'<text class="run-track__credit" x="{CANVAS_W - 16:.0f}" y="{CANVAS_H - 20:.0f}" '
            f'text-anchor="end" fill="currentColor" font-size="24" font-family="inherit">© 高德地图</text>'
        )

    svg = f"""<svg class="run-track" viewBox="0 0 {CANVAS_W} {CANVAS_H}" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="跑步轨迹">
  <path class="run-track__halo" d="{d}" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="9" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
  <path class="run-track__line" d="{d}" fill="none" stroke="currentColor" stroke-width="4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
  <circle class="run-track__start" cx="{sx:.1f}" cy="{sy:.1f}" r="9" fill="none" stroke="#22c55e" stroke-width="4" vector-effect="non-scaling-stroke"/>
  <circle class="run-track__start-dot" cx="{sx:.1f}" cy="{sy:.1f}" r="3.5" fill="#fff"/>
  <circle class="run-track__end" cx="{ex:.1f}" cy="{ey:.1f}" r="7" fill="#f59e0b" stroke="#fff" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
  <g class="run-track__scale" stroke="currentColor" stroke-width="2" opacity="0.75" vector-effect="non-scaling-stroke">
    <line x1="{bar_x:.1f}" y1="{bar_y:.1f}" x2="{bar_x + bar_px:.1f}" y2="{bar_y:.1f}"/>
    <line x1="{bar_x:.1f}" y1="{bar_y - 6:.1f}" x2="{bar_x:.1f}" y2="{bar_y + 6:.1f}"/>
    <line x1="{bar_x + bar_px:.1f}" y1="{bar_y - 6:.1f}" x2="{bar_x + bar_px:.1f}" y2="{bar_y + 6:.1f}"/>
  </g>
  <text class="run-track__scale-label" x="{bar_x:.1f}" y="{bar_y - 16:.1f}" fill="currentColor" opacity="0.8" font-size="24" font-family="inherit">{bar_label}</text>
  {credit_svg}
</svg>
"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")


# ---------- 入口 ----------

def build(gpx: Path, out_dir: Path, use_basemap: bool = True) -> None:
    raw, _ = read_gpx(gpx)
    pts = simplify(raw)
    total = sum(haversine(pts[i], pts[i + 1]) for i in range(len(pts) - 1))

    jpg = out_dir / "track.jpg"
    svg = out_dir / "track.svg"
    if use_basemap:
        try:
            gcj = [wgs2gcj(lat, lon) for lat, lon in pts]
            px, m_per_px = render_basemap(gcj, jpg)
            write_overlay_svg(px, m_per_px, svg, credit=True)
            print(f"{gpx.name}: {len(raw)} 点 → {len(pts)} 点，{total / 1000:.2f} km → {jpg.name} + {svg.name}")
            return
        except Exception as exc:  # 没网 / 瓦片挂了就退回纯形状
            print(f"{gpx.name}: 底图失败（{type(exc).__name__}: {exc}），退回纯轨迹")
            if jpg.exists():
                jpg.unlink()

    px, m_per_px = fit_to_canvas(pts)
    write_overlay_svg(px, m_per_px, svg, credit=False)
    print(f"{gpx.name}: {len(raw)} 点 → {len(pts)} 点，{total / 1000:.2f} km → {svg.name}")


def entry_date(gpx: Path, first_time: str | None) -> str | None:
    if first_time:
        try:
            from datetime import datetime, timedelta, timezone

            dt = datetime.fromisoformat(first_time.replace("Z", "+00:00"))
            return (dt + timedelta(hours=8)).astimezone(timezone.utc).strftime("%Y-%m-%d")
        except ValueError:
            pass
    m = re.search(r"(\d{4}-\d{2}-\d{2})", gpx.name)
    return m.group(1) if m else None


def build_batch(folder: Path, content_dir: Path, use_basemap: bool = True) -> int:
    files = sorted(folder.glob("*.gpx"))
    if not files:
        print(f"{folder} 里没有 .gpx")
        return 1
    ok = skipped = 0
    for gpx in files:
        _, first_time = read_gpx(gpx)
        day = entry_date(gpx, first_time)
        if not day:
            print(f"  skip {gpx.name}: 认不出日期（GPX 没时间、文件名也没有 2026-12-15 这种）")
            skipped += 1
            continue
        matches = [d for d in sorted(content_dir.glob(f"{day}*")) if d.is_dir()]
        if len(matches) != 1:
            hint = "没有" if not matches else "有多条：" + ", ".join(d.name for d in matches)
            print(f"  skip {gpx.name}: {day} 对应 {len(matches)} 条记录（{hint}）")
            skipped += 1
            continue
        build(gpx, matches[0], use_basemap)
        ok += 1
    print(f"done: {ok} ok, {skipped} skipped")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    use_basemap = "--svg" not in argv
    if len(args) == 2:
        return build(Path(args[0]), Path(args[1]), use_basemap) or 0
    if len(args) == 1:
        arg = Path(args[0])
        if arg.is_dir():
            return build_batch(arg, Path("content/running"), use_basemap)
        out = Path("content/running") / arg.stem
        if not out.is_dir():
            print(f"找不到 {out}，先在 front matter 里定好 slug", file=sys.stderr)
            return 1
        return build(arg, out, use_basemap) or 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
