"""10-gram shingle deduplication engine for cross-platform Chinese writing corpora."""

from __future__ import annotations

import json
import re
from pathlib import Path


def norm_title(title: str) -> str:
    return re.sub(r"[\W_]+", "", (title or "").lower())


def text_shingles(text: str, k: int = 10, stride: int = 2) -> set[str]:
    cleaned = re.sub(r"https?://\S+", "", text or "")
    cleaned = re.sub(r"[\W_]+", "", cleaned.lower())
    if len(cleaned) < k:
        return set()
    return {cleaned[i : i + k] for i in range(0, len(cleaned) - k + 1, stride)}


def overlap_score(
    title_a: str,
    shingles_a: set[str],
    title_b: str,
    shingles_b: set[str],
) -> tuple[float, str]:
    inter = len(shingles_a & shingles_b) if (shingles_a and shingles_b) else 0
    denom = max(1, min(len(shingles_a), len(shingles_b)))
    sim = inter / denom

    nta, ntb = norm_title(title_a), norm_title(title_b)
    if nta and ntb and len(nta) >= 6 and (nta == ntb or nta in ntb or ntb in nta):
        if nta == ntb or sim >= 0.15:
            return (max(sim, 0.85) if nta == ntb else sim, f"标题匹配+正文重合 {sim:.0%}")

    if inter >= 20:
        return (sim, f"正文重合 {sim:.0%}")

    return (0.0, "")


def dedup_internal(records: list[dict], threshold: float = 0.50) -> tuple[list[dict], list[dict]]:
    """Remove near-duplicate items within a single platform (keeps the longer text)."""
    sh = [text_shingles(r.get("text", "")) for r in records]
    dropped: set[int] = set()
    audit: list[dict] = []

    for i in range(len(records)):
        if i in dropped or not sh[i]:
            continue
        for j in range(i + 1, len(records)):
            if j in dropped or not sh[j]:
                continue
            inter = len(sh[i] & sh[j])
            if inter < 20:
                continue
            sim = inter / min(len(sh[i]), len(sh[j]))
            if sim >= threshold:
                loser, winner = (i, j) if len(records[i].get("text", "")) < len(records[j].get("text", "")) else (j, i)
                dropped.add(loser)
                audit.append(
                    {
                        "dropped_title": records[loser].get("title", ""),
                        "kept_title": records[winner].get("title", ""),
                        "reason": f"同平台正文重合 {sim:.0%}",
                    }
                )

    kept = [r for idx, r in enumerate(records) if idx not in dropped]
    return kept, audit


def dedup_against(
    targets: list[dict],
    references: list[dict],
    threshold: float = 0.30,
) -> tuple[list[dict], list[dict]]:
    """Remove items in `targets` that duplicate any item in `references`."""
    ref_sh = [text_shingles(r.get("text", "")) for r in references]
    kept: list[dict] = []
    audit: list[dict] = []

    for item in targets:
        item_sh = text_shingles(item.get("text", ""))
        best_score = 0.0
        best_ref = None
        best_reason = ""
        for idx, ref in enumerate(references):
            score, reason = overlap_score(item.get("title", ""), item_sh, ref.get("title", ""), ref_sh[idx])
            if score > best_score:
                best_score = score
                best_ref = ref
                best_reason = reason

        if best_ref is not None and best_score >= threshold:
            audit.append(
                {
                    "dropped_title": item.get("title", ""),
                    "kept_title": best_ref.get("title", ""),
                    "reason": best_reason,
                }
            )
        else:
            kept.append(item)

    return kept, audit


def run_directory_dedup(data_dir: Path) -> dict:
    """Run ordered deduplication across Douban > Zhihu > WeChat JSON files in `data_dir`."""
    files = [
        ("douban", data_dir / "douban_reviews.json"),
        ("zhihu", data_dir / "zhihu_creations.json"),
        ("wechat", data_dir / "wechat_articles.json"),
    ]
    loaded: dict[str, list[dict]] = {}
    for name, path in files:
        if path.exists():
            loaded[name] = json.loads(path.read_text(encoding="utf-8"))

    all_audit: list[dict] = []
    accepted_refs: list[dict] = []
    summary: dict[str, dict] = {}

    for name, path in files:
        if name not in loaded:
            continue
        raw = loaded[name]
        step1, a1 = dedup_internal(raw, threshold=0.50)
        for row in a1:
            row["stage"] = f"{name} 内部去重"
        all_audit.extend(a1)

        step2, a2 = dedup_against(step1, accepted_refs, threshold=0.30) if accepted_refs else (step1, [])
        for row in a2:
            row["stage"] = f"{name} 跨平台去重"
        all_audit.extend(a2)

        for idx, rec in enumerate(step2, 1):
            rec["num"] = idx
        path.write_text(json.dumps(step2, ensure_ascii=False, indent=2), encoding="utf-8")
        accepted_refs.extend(step2)
        summary[name] = {
            "before": len(raw),
            "after": len(step2),
            "removed": len(raw) - len(step2),
            "chars": sum(len(r.get("text", "")) for r in step2),
        }

    # Write audit report
    lines = [
        "# 跨平台去重审计报告",
        "",
        f"- 共剔除重复篇目：{len(all_audit)} 篇",
        "",
        "| 序号 | 阶段 | 已剔除标题 | 保留对应标题 | 判定依据 |",
        "|---:|---|---|---|---|",
    ]
    for i, a in enumerate(all_audit, 1):
        dt = a["dropped_title"].replace("|", "/")
        kt = a["kept_title"].replace("|", "/")
        lines.append(f"| {i} | {a['stage']} | {dt} | {kt} | {a['reason']} |")
    (data_dir / "dedup_removed.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary
