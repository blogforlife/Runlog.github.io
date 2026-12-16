#!/usr/bin/env python3
"""从佳明拉取最近训练，生成 content/running/ 下的跑步记录。

用法（用系统 Python 跑，需要 `pip install garminconnect`）：

    python scripts\\sync_garmin.py
    ... scripts\\sync_garmin.py --dry-run      只打印将要生成什么，不写文件

脚本只负责“拉数据 + 写 markdown”，构建和发布交给调用方（自动化任务或人）。

输出最后一行是状态：
    NEW <n>        新写入了 n 条
    NO_NEW         没有新的跑步记录
    AUTH_FAILED    佳明登录/token 失效，需要重新 `garmin-mcp login`
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "running"
TOKEN_DIR = os.environ.get("GARMIN_TOKEN_DIR", r"D:\DSH-work\.garmin-tokens-cn")

RUN_TYPES = {"running", "trail_running", "treadmill_running", "track_running"}

# 训练类型 → (分类, 标题前缀, slug 前缀)
TYPE_MAP = {
    "recovery": ("恢复跑", "恢复", "recovery"),
    "easy": ("轻松跑", "有氧", "easy"),
    "long": ("长距离", "长距离", "long"),
    "tempo": ("节奏跑", "节奏", "tempo"),
    "interval": ("间歇跑", "间歇", "interval"),
    "trail": ("越野跑", "越野", "trail"),
    "race": ("比赛日", "比赛日", "race"),
}


def out(*parts: str) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
    print(*parts)


def fmt_sec(total: float) -> str:
    total = int(round(total))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def pace_str(sec: float, km: float) -> str:
    if km <= 0:
        return "—"
    p = sec / km
    return f"{int(p // 60)}'{int(round(p % 60)):02d}\""


def classify(name: str, km: float, pace_sec: float, has_strides: bool) -> tuple[str, str, str]:
    """根据佳明活动名、距离和配速猜训练类型。"""
    n = name or ""
    if "间歇" in n or "interval" in n.lower():
        return TYPE_MAP["interval"]
    if "阈值" in n or "节奏" in n or "tempo" in n.lower():
        return TYPE_MAP["tempo"]
    if "长距离" in n or km >= 18:
        return TYPE_MAP["long"]
    if "恢复" in n:
        return TYPE_MAP["recovery"]
    if "越野" in n:
        return TYPE_MAP["trail"]
    if "比赛" in n:
        return TYPE_MAP["race"]
    # 有氧/晨跑/轻松：按配速再分一档，慢于 6'00" 算恢复
    if pace_sec >= 360 and km <= 8:
        return TYPE_MAP["recovery"]
    return TYPE_MAP["easy"]


def te_label(te: float | None) -> str:
    if not te:
        return ""
    if te < 1.0:
        return "无作用"
    if te < 2.0:
        return "恢复"
    if te < 3.0:
        return "维持"
    if te < 4.0:
        return "提高"
    if te < 5.0:
        return "高效"
    return "极致"


def existing_slugs() -> set[str]:
    if not CONTENT.is_dir():
        return set()
    return {p.name for p in CONTENT.iterdir() if p.is_dir()}


def collapse_laps(laps: list[dict]) -> list[dict]:
    """把连续的短圈（跨步）合并成一行，避免表格里出现一堆 100 米。"""
    rows: list[dict] = []
    i = 0
    while i < len(laps):
        lap = laps[i]
        dist = (lap.get("distance") or 0) / 1000.0
        if 0 < dist < 0.3:
            j = i
            while j < len(laps) and 0 < ((laps[j].get("distance") or 0) / 1000.0) < 0.3:
                j += 1
            group = laps[i:j]
            rows.append(
                {
                    "label": f"短圈 ×{len(group)}",
                    "dist": sum((g.get("distance") or 0) / 1000.0 for g in group),
                    "sec": sum(g.get("duration") or 0 for g in group),
                    "hr": _avg([g.get("averageHR") for g in group]),
                    "elev": sum(g.get("elevationGain") or 0 for g in group),
                }
            )
            i = j
            continue
        rows.append(
            {
                "label": str(len(rows) + 1),
                "dist": dist,
                "sec": lap.get("duration") or 0,
                "hr": lap.get("averageHR"),
                "elev": lap.get("elevationGain") or 0,
            }
        )
        i += 1
    return rows


def _avg(values: list) -> float | None:
    vals = [v for v in values if v]
    return sum(vals) / len(vals) if vals else None


def build_entry(act: dict, summary: dict, splits: list[dict]) -> tuple[str, str, dict]:
    """返回 (slug, markdown, meta)。"""
    start = summary.get("startTimeLocal") or act.get("startTimeLocal") or ""
    dt = datetime.fromisoformat(start.replace(" ", "T"))
    date_iso = dt.strftime("%Y-%m-%d")
    name = summary.get("activityName") or act.get("activityName") or ""
    dist_km = (summary.get("distance") or act.get("distance") or 0) / 1000.0
    sec = summary.get("duration") or act.get("duration") or 0
    avg_hr = summary.get("averageHR") or act.get("averageHR")
    max_hr = summary.get("maxHR") or act.get("maxHR")
    elev = summary.get("elevationGain") or act.get("elevationGain") or 0
    te = summary.get("trainingEffect") or summary.get("aerobicTrainingEffect")

    laps = collapse_laps(splits)
    has_strides = any(r["label"].startswith("短圈") for r in laps)
    pace_sec = sec / dist_km if dist_km else 0
    cat, prefix, slug_prefix = classify(name, dist_km, pace_sec, has_strides)

    km_int = int(round(dist_km))
    slug = f"{date_iso}-{slug_prefix}-{km_int}k"

    # 标题
    title = f"{prefix} {km_int} 公里"
    short_rows = [r for r in laps if r["label"].startswith("短圈")]
    if short_rows and has_strides:
        title += f" + {short_rows[0]['label'].split('×')[-1]} 组跨步"

    # 描述：配速 + 心率
    desc_parts = [pace_str(sec, dist_km)]
    if avg_hr:
        desc_parts.append(f"平均心率 {int(avg_hr)}")
    desc = "、".join(desc_parts)

    # 开场白
    hhmm = dt.strftime("%H:%M")
    lead = f"{dt.month} 月 {dt.day} 日{_time_of_day(hhmm)} {hhmm} 出发，{dist_km:.2f} 公里"
    if name:
        lead += f"（佳明里叫「{name}」）"
    lead += "。"

    # 分段表
    table = ["| 分段 | 距离 | 配速 | 平均心率 | 爬升 |", "| --- | --- | --- | --- | --- |"]
    for r in laps:
        table.append(
            f"| {r['label']} | {r['dist']:.2f} km | {pace_str(r['sec'], r['dist'])} | "
            f"{int(r['hr']) if r['hr'] else '—'} | {int(r['elev'])} m |"
        )

    # 数据速览
    km_laps = [r for r in laps if not r["label"].startswith("短圈") and r["dist"] > 0.5]
    fastest = min(km_laps, key=lambda r: r["sec"] / r["dist"]) if km_laps else None
    slowest = max(km_laps, key=lambda r: r["sec"] / r["dist"]) if km_laps else None
    half = len(km_laps) // 2
    first = sum(r["sec"] for r in km_laps[:half]) / max(1e-9, sum(r["dist"] for r in km_laps[:half]))
    second = sum(r["sec"] for r in km_laps[half:]) / max(1e-9, sum(r["dist"] for r in km_laps[half:]))

    data = [
        f"- 总距离 {dist_km:.2f} 公里，用时 {fmt_sec(sec)}，平均配速 {pace_str(sec, dist_km)}",
    ]
    if fastest and slowest:
        data.append(
            f"- 最快公里 {fastest['label']} {pace_str(fastest['sec'], fastest['dist'])}，"
            f"最慢公里 {slowest['label']} {pace_str(slowest['sec'], slowest['dist'])}"
        )
    if km_laps and half:
        data.append(f"- 前半程平均配速 {pace_str(first, 1)}，后半程 {pace_str(second, 1)}")
    if avg_hr:
        data.append(f"- 平均心率 {int(avg_hr)}（最高 {int(max_hr) if max_hr else '—'} bpm），累计爬升 {int(elev)} 米")
    if te:
        data.append(f"- 有氧训练效果 {te:.1f}（{te_label(te)}）")

    parts = [
        "---",
        f'title: "{_yaml_escape(title)}"',
        f'description: "{_yaml_escape(desc)}"',
        f"date: {dt.strftime('%Y-%m-%dT%H:%M:%S')}+08:00",
        f"slug: {slug}",
        f"distance: {dist_km:.2f}",
        f'duration: "{fmt_sec(sec)}"',
        f"avg_hr: {int(avg_hr) if avg_hr else '—'}",
        f"max_hr: {int(max_hr) if max_hr else '—'}",
        f"elevation: {int(elev)}",
        f"categories: [{cat}]",
        "tags: [自动同步]",
        "---",
        "",
        lead,
        "",
        "## 分段配速",
        "",
        *table,
        "",
        "## 数据速览",
        "",
        *data,
        "",
        f"> 数据来自 Garmin 佳明（活动 ID {act.get('activityId')}），由脚本自动同步，配速由距离与时长算出。",
        "",
    ]
    meta = {"slug": slug, "date": date_iso, "cat": cat, "km": dist_km, "pace": pace_str(sec, dist_km)}
    return slug, "\n".join(parts), meta


def _time_of_day(hhmm: str) -> str:
    try:
        h = int(hhmm.split(":")[0])
    except Exception:
        return ""
    if h < 6:
        return "清晨"
    if h < 9:
        return "早晨"
    if h < 12:
        return "上午"
    if h < 14:
        return "中午"
    if h < 18:
        return "下午"
    return "傍晚"


def _yaml_escape(text: str) -> str:
    """转义 YAML 双引号字符串里的特殊字符。"""
    return text.replace("\\", r"\\").replace('"', r"\"")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30, help="拉多少条最近活动（含非跑步）")
    ap.add_argument(
        "--since",
        default=None,
        help="只同步该日期（YYYY-MM-DD）之后的记录，默认取最早一篇记录所在月的 1 号",
    )
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    try:
        from garminconnect import Garmin
    except ImportError:
        out("缺少 garminconnect：请用佳明 MCP 的虚拟环境运行本脚本。")
        return 2

    try:
        client = Garmin(is_cn=True)
        client.login(TOKEN_DIR)
        acts = client.get_activities(0, args.limit)
    except Exception as exc:  # noqa: BLE001
        out(f"佳明登录或拉取失败：{type(exc).__name__}: {exc}")
        out("AUTH_FAILED")
        return 3

    have = existing_slugs()
    seen_dates = set()
    if CONTENT.is_dir():
        for p in CONTENT.iterdir():
            m = re.match(r"(\d{4}-\d{2}-\d{2})", p.name)
            if m:
                seen_dates.add(m.group(1))

    if args.since:
        since = args.since
    elif seen_dates:
        since = min(seen_dates)[:7] + "-01"
    else:
        since = ""

    created = 0
    for act in acts:
        type_key = (act.get("activityType") or {}).get("typeKey")
        if type_key not in RUN_TYPES:
            continue
        start = act.get("startTimeLocal") or ""
        if not re.match(r"\d{4}-\d{2}-\d{2}", start):
            continue
        day = start[:10]
        if day in seen_dates:
            continue
        if since and day < since:
            continue
        aid = act.get("activityId")
        try:
            summary = client.get_activity(aid)
            try:
                splits_raw = client.get_activity_splits(aid)
            except Exception:  # noqa: BLE001
                splits_raw = {}
            laps = (splits_raw or {}).get("lapDTOs") or (splits_raw or {}).get("splits") or []
            slug, md, meta = build_entry(act, summary or {}, laps)
        except Exception as exc:  # noqa: BLE001
            out(f"跳过 {start} {act.get('activityName')}: {type(exc).__name__}: {exc}")
            continue

        if slug in have:
            continue
        if args.dry_run:
            out(f"[dry] 将生成 content/running/{slug}/index.md  ({meta['cat']}，{meta['km']:.2f} km，{meta['pace']})")
        else:
            d = CONTENT / slug
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.md").write_text(md, encoding="utf-8", newline="\n")
            out(f"已生成 content/running/{slug}/index.md  ({meta['cat']}，{meta['km']:.2f} km，{meta['pace']})")
        have.add(slug)
        seen_dates.add(day)
        created += 1

    if created == 0:
        out("NO_NEW")
    else:
        out(f"NEW {created}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
