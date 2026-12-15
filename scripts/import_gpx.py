#!/usr/bin/env python3
"""把佳明导出的 GPX 轨迹画成内嵌 SVG 卡片。

佳明 MCP 只给距离/心率/配速等汇总，没有坐标；轨迹要自己在佳明 Connect
「活动详情 → 导出 GPX」导出，再喂给这个脚本。

用法：
    python scripts/import_gpx.py <某个.gpx> <内容目录>          # 单条
    python scripts/import_gpx.py gpx/2026-12-15-easy-12k.gpx    # 用文件名当 slug

输出：内容目录下的 track.svg（只保留形状，不含任何经纬度文本）。
原始 GPX 不要提交，里面是精确到米的坐标。
"""

from __future__ import annotations

import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# Windows 控制台默认 GBK，中文提示会变乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 画布（viewBox 单位 = px 的 1/1，靠 CSS 缩放）
W, H = 640, 420
PAD = 34
# 简化阈值：轨迹抽稀到「相邻保留点至少间隔 6 米」，文件小、形状不失真
MIN_STEP_M = 4.0
# 再叠一层道格拉斯-普克，删掉中间几乎共线的点
RDP_EPS_M = 1.2


def haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = a
    lat2, lon2 = b
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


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


def decimate(pts: list[tuple[float, float]], min_step: float) -> list[tuple[float, float]]:
    """按距离抽稀：相邻保留点间距小于 min_step 的丢掉。"""
    out = [pts[0]]
    for p in pts[1:]:
        if haversine(out[-1], p) >= min_step:
            out.append(p)
    if out[-1] != pts[-1]:
        out.append(pts[-1])
    return out


def _perp_dist(p, a, b) -> float:
    """点到线段的距离（先用米做投影）。"""
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def rdp_idx(points: list, eps: float) -> list:
    """道格拉斯-普克抽稀，返回保留点的下标（输入是投影后的米制坐标）。"""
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


def to_svg(pts: list[tuple[float, float]]) -> str:
    # 墨卡托近似：纬度方向 1 度 ≈ 111320 m，经度方向按 cos(lat) 收缩
    lat0 = sum(p[0] for p in pts) / len(pts)
    lon0 = sum(p[1] for p in pts) / len(pts)
    scale_x = 111320.0 * math.cos(math.radians(lat0))
    scale_y = 110540.0
    xy = [((lon - lon0) * scale_x, -(lat - lat0) * scale_y) for lat, lon in pts]

    xs = [p[0] for p in xy]
    ys = [p[1] for p in xy]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)

    # 等比缩放放进画布，居中
    inner_w, inner_h = W - 2 * PAD, H - 2 * PAD
    k = min(inner_w / span_x, inner_h / span_y)
    off_x = PAD + (inner_w - span_x * k) / 2
    off_y = PAD + (inner_h - span_y * k) / 2
    pts_px = [(off_x + (x - min_x) * k, off_y + (y - min_y) * k) for x, y in xy]

    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts_px)
    start_x, start_y = pts_px[0]
    end_x, end_y = pts_px[-1]

    # 比例尺：选一个能塞进画布 35% 宽度的整百/整千米刻度
    usable = (W - 2 * PAD) * 0.35
    bar_m = 100.0
    for cand in (100, 200, 500, 1000, 2000, 5000):
        if cand * k <= usable:
            bar_m = cand
    bar_px = bar_m * k
    bar_x = PAD
    bar_y = H - PAD + 6
    bar_label = f"{int(bar_m)} m" if bar_m < 1000 else f"{bar_m / 1000:g} km"

    return f"""<svg class="run-track" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="跑步轨迹形状">
  <path class="run-track__line" d="{d}" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
  <circle class="run-track__start" cx="{start_x:.1f}" cy="{start_y:.1f}" r="6" fill="none" stroke="#22c55e" stroke-width="3" vector-effect="non-scaling-stroke"/>
  <circle class="run-track__end" cx="{end_x:.1f}" cy="{end_y:.1f}" r="5" fill="#f59e0b" stroke="none"/>
  <g class="run-track__scale" stroke="currentColor" stroke-width="1.5" opacity="0.55" vector-effect="non-scaling-stroke">
    <line x1="{bar_x:.1f}" y1="{bar_y:.1f}" x2="{bar_x + bar_px:.1f}" y2="{bar_y:.1f}"/>
    <line x1="{bar_x:.1f}" y1="{bar_y - 4:.1f}" x2="{bar_x:.1f}" y2="{bar_y + 4:.1f}"/>
    <line x1="{bar_x + bar_px:.1f}" y1="{bar_y - 4:.1f}" x2="{bar_x + bar_px:.1f}" y2="{bar_y + 4:.1f}"/>
  </g>
  <text class="run-track__scale-label" x="{bar_x:.1f}" y="{bar_y - 9:.1f}" fill="currentColor" opacity="0.55" font-size="13" font-family="inherit">{bar_label}</text>
</svg>
"""


def build(gpx: Path, out_dir: Path) -> None:
    raw, _ = read_gpx(gpx)
    pts = decimate(raw, MIN_STEP_M)

    # 投影到米制再做 RDP（按下标保留，避免坐标重复时对不上）
    lat0 = pts[0][0]
    scale_x = 111320.0 * math.cos(math.radians(lat0))
    proj = [((lon - pts[0][1]) * scale_x, (lat - pts[0][0]) * 110540.0) for lat, lon in pts]
    pts = [pts[i] for i in rdp_idx(proj, RDP_EPS_M)]

    total = sum(haversine(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "track.svg"
    target.write_text(to_svg(pts), encoding="utf-8")
    print(f"{gpx.name}: {len(raw)} pts -> {len(pts)} pts, len {total / 1000:.2f} km -> {target}")


def entry_date(gpx: Path, first_time: str | None) -> str | None:
    """优先用 GPX 里的时间（转北京时间），退而用文件名里的日期。"""
    if first_time:
        try:
            from datetime import datetime, timedelta, timezone

            dt = datetime.fromisoformat(first_time.replace("Z", "+00:00"))
            return (dt + timedelta(hours=8)).astimezone(timezone.utc).strftime("%Y-%m-%d")
        except ValueError:
            pass
    import re

    m = re.search(r"(\d{4}-\d{2}-\d{2})", gpx.name)
    return m.group(1) if m else None


def build_batch(folder: Path, content_dir: Path) -> int:
    """把一个目录里的 GPX 按日期对号入座到 content/running/<slug>/。"""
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
            print(f"  skip {gpx.name}: {day} 对应{len(matches)}条记录（{hint}）")
            skipped += 1
            continue
        build(gpx, matches[0])
        ok += 1
    print(f"done: {ok} ok, {skipped} skipped")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if len(argv) == 3:
        return build(Path(argv[1]), Path(argv[2])) or 0
    if len(argv) == 2:
        arg = Path(argv[1])
        if arg.is_dir():
            return build_batch(arg, Path("content/running"))
        slug = arg.stem
        out = Path("content/running") / slug
        if not out.is_dir():
            print(f"找不到 {out}，先在 front matter 里定好 slug", file=sys.stderr)
            return 1
        return build(arg, out) or 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
