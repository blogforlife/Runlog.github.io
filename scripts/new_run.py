#!/usr/bin/env python3
"""新建一条跑步记录。

用法示例：
  python scripts/new_run.py -t 轻松跑 --distance 10.1 --duration 58:20 \
      --hr 134 --elevation 20 --cadence 176 --rpe 4 \
      --weather "晴，5℃" --route "小区外环" --shoes "飞马 41"

  # 只看会生成什么，不写文件
  python scripts/new_run.py -t 节奏跑 -d 8 -D 41:12 --hr 148 --dry-run

不传 --title / --desc 时按「类型 + 距离」「配速 + 心率」自动生成，
生成后编辑器打开把 body 里的体感、复盘补上即可。
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

# 训练类型 -> 目录 slug（与 content/categories/ 下的分类同名）
TYPES = {
    "轻松跑": "easy",
    "恢复跑": "recovery",
    "节奏跑": "tempo",
    "间歇跑": "interval",
    "长距离": "long",
    "越野跑": "trail",
    "比赛日": "race",
}

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "content" / "running"


def parse_duration(raw: str) -> int:
    """把 58:20 / 1:58:40 / 58 变成秒数。"""
    raw = raw.strip()
    if not raw:
        raise SystemExit("--duration 不能为空，格式如 52:31 或 1:58:40")
    parts = raw.split(":")
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        raise SystemExit(f"看不懂的时间格式：{raw}（应为 52:31 或 1:58:40）")
    if len(nums) == 1:
        return nums[0] * 60
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    raise SystemExit(f"看不懂的时间格式：{raw}")


def fmt_duration(sec: int) -> str:
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_pace(sec: int, dist: float) -> str:
    pace = round(sec / dist) if dist else 0
    m, s = divmod(pace, 60)
    return f"{m}'{s:02d}\""


def main() -> int:
    ap = argparse.ArgumentParser(description="新建一条跑步记录")
    ap.add_argument("-t", "--type", required=False, choices=TYPES, help="训练类型")
    ap.add_argument("-d", "--distance", type=float, help="距离，单位 km")
    ap.add_argument("-D", "--duration", help='用时，如 58:20 或 1:58:40（纯数字=分钟）')
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"), help="日期 YYYY-MM-DD")
    ap.add_argument("--time", default=datetime.now().strftime("%H:%M"), help="开始时间 HH:MM")
    ap.add_argument("--hr", type=int, help="平均心率")
    ap.add_argument("--max-hr", type=int, help="最高心率")
    ap.add_argument("--elevation", type=int, help="累计爬升 m")
    ap.add_argument("--cadence", type=int, help="平均步频")
    ap.add_argument("--rpe", type=int, choices=range(1, 11), help="主观强度 1-10")
    ap.add_argument("--weather", help="天气，如 '晴，8℃'")
    ap.add_argument("--route", help="路线，如 '滨江步道'")
    ap.add_argument("--shoes", help="跑鞋")
    ap.add_argument("--tags", default="", help="额外标签，逗号分隔")
    ap.add_argument("--title", help="标题（默认自动生成）")
    ap.add_argument("--desc", help="副标题 / 摘要（默认自动生成）")
    ap.add_argument("--force", action="store_true", help="目录已存在时覆盖")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不写文件")
    ap.add_argument("--list-types", action="store_true", help="列出可用训练类型")
    args = ap.parse_args()

    if args.list_types:
        for cn, slug in TYPES.items():
            print(f"  {cn:6s} -> {slug}")
        return 0

    if not args.type or args.distance is None or not args.duration:
        ap.error("至少要给 --type / --distance / --duration")

    sec = parse_duration(args.duration)
    pace = fmt_pace(sec, args.distance)
    slug_type = TYPES[args.type]
    slug = f"{args.date}-{slug_type}"
    out_dir = RUNS_DIR / slug
    out_file = out_dir / "index.md"

    title = args.title or f"{args.type} {args.distance:g} km"
    desc = args.desc
    if not desc:
        bits = [f"配速 {pace}/km"]
        if args.hr:
            bits.append(f"平均心率 {args.hr}")
        if args.rpe:
            bits.append(f"RPE {args.rpe}")
        desc = "，".join(bits) + "。"

    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    tag_lines = "".join(f"    - {t}\n" for t in tags)

    fm = [
        "---",
        f"title: {title}",
        f"description: {desc}",
        # 必须带时区，Hugo 才能正确解析（2026-12-16 07:30 这种写法会报错）
        f"date: {args.date}T{args.time}:00+08:00",
        f"slug: {slug}",
        f"distance: {args.distance:g}",
        f'duration: "{fmt_duration(sec)}"',
    ]
    for key, val, fmt in (
        ("avg_hr", args.hr, "{}"),
        ("max_hr", args.max_hr, "{}"),
        ("elevation", args.elevation, "{}"),
        ("cadence", args.cadence, "{}"),
        ("rpe", args.rpe, "{}"),
        ("weather", args.weather, "{}"),
        ("route", args.route, "{}"),
        ("shoes", args.shoes, "{}"),
    ):
        if val is not None:
            text = val if isinstance(val, str) else fmt.format(val)
            if isinstance(val, str) and any(c in val for c in ":#"):
                text = f'"{val}"'
            fm.append(f"{key}: {text}")
    fm.append("categories:")
    fm.append(f"    - {args.type}")
    if tags:
        fm.append("tags:")
        fm.append(tag_lines.rstrip("\n"))
    fm.append("---")

    body = """
> 今天跑的是 **{type}**：{dist:g} km / {dur}，配速 {pace}/km。

## 体感

## 复盘

""".format(type=args.type, dist=args.distance, dur=fmt_duration(sec), pace=pace)

    content = "\n".join(fm) + "\n" + body

    if args.dry_run:
        print(content)
        return 0

    if out_file.exists() and not args.force:
        raise SystemExit(f"{out_file} 已存在，加 --force 覆盖，或换个日期/类型。")

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file.write_text(content, encoding="utf-8")

    print(f"已创建 {out_file.relative_to(ROOT)}")
    print(f"  距离 {args.distance:g} km  ·  用时 {fmt_duration(sec)}  ·  配速 {pace}/km")
    print("下一步：")
    print("  1. 打开上面这个文件，补上「体感」「复盘」")
    print("  2. hugo server 本地预览（http://localhost:1313/）")
    print("  3. git add -A && git commit -m \"记录：{}\" && git push".format(title))
    return 0


if __name__ == "__main__":
    sys.exit(main())
