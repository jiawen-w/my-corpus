"""CLI entry point for my-corpus."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dedup import run_directory_dedup
from .syncers import sync_douban, sync_wechat, sync_zhihu


def cmd_dedup(args: argparse.Namespace) -> int:
    data_dir = Path(args.dir)
    if not data_dir.exists():
        print(f"Directory not found: {data_dir}", file=sys.stderr)
        return 1
    summary = run_directory_dedup(data_dir)
    for name, st in summary.items():
        print(f"{name:8s}: {st['before']} -> {st['after']} (-{st['removed']} dups, {st['chars']:,} chars)")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    data_dir = Path(args.dir)
    total_docs = 0
    total_chars = 0
    for fn in sorted(data_dir.glob("*.json")):
        try:
            items = json.loads(fn.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        chars = sum(len(x.get("text", "")) for x in items if isinstance(x, dict))
        total_docs += len(items)
        total_chars += chars
        print(f"{fn.name:28s}: {len(items):4d} docs | {chars:10,d} chars")
    print(f"{'TOTAL':28s}: {total_docs:4d} docs | {total_chars:10,d} chars")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="my-corpus", description="Personal cross-platform writing corpus archiver & deduplicator")
    sub = parser.add_subparsers(dest="command", required=True)

    p_db = sub.add_parser("douban", help="Sync public Douban book reviews")
    p_db.add_argument("--user-id", required=True)
    p_db.add_argument("--out", default="./data")
    p_db.add_argument("--max-pages", type=int, default=50)
    p_db.set_defaults(func=lambda a: sync_douban(a.user_id, Path(a.out), a.max_pages))

    p_zh = sub.add_parser("zhihu", help="Sync personal Zhihu answers & articles via zhihu-cli")
    p_zh.add_argument("--out", default="./data")
    p_zh.add_argument("--cli", default="zhihu-cli")
    p_zh.set_defaults(func=lambda a: sync_zhihu(Path(a.out), a.cli))

    p_wx = sub.add_parser("wechat", help="Sync personal WeChat Official Account articles via official API")
    p_wx.add_argument("--out", default="./data")
    p_wx.set_defaults(func=lambda a: sync_wechat(Path(a.out)))

    p_dedup = sub.add_parser("dedup", help="Run internal + cross-platform deduplication")
    p_dedup.add_argument("--dir", default="./data")
    p_dedup.set_defaults(func=cmd_dedup)

    p_stats = sub.add_parser("stats", help="Show corpus counts and character statistics")
    p_stats.add_argument("--dir", default="./data")
    p_stats.set_defaults(func=cmd_stats)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
