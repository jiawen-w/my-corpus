"""Clean, parameterized platform syncers for Douban reviews, Zhihu CLI, and WeChat Official Account API."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def _html_to_text(html: str) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    for block in soup.find_all(["br", "p", "h1", "h2", "h3", "h4", "section", "li", "blockquote", "div"]):
        block.append("\n")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in soup.get_text().splitlines()]
    return "\n".join(ln for ln in lines if ln)


def sync_douban(user_id: str, out_dir: Path, max_pages: int = 50, delay: float = 0.6) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "douban_reviews.json"
    by_id: dict[str, dict] = {}
    if out_json.exists():
        for r in json.loads(out_json.read_text(encoding="utf-8")):
            if r.get("id"):
                by_id[str(r["id"])] = r

    for page in range(1, max_pages + 1):
        start = (page - 1) * 10
        page_url = f"https://www.douban.com/people/{user_id}/reviews?start={start}"
        try:
            req = urllib.request.Request(page_url, headers=BROWSER_HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
                if "sec.douban.com" in resp.geturl() or "检测到有异常请求" in html:
                    print("Stopped: Douban verification required.")
                    break
        except Exception as e:
            print(f"Stopped on page {page}: {e}")
            break

        soup = BeautifulSoup(html, "html.parser")
        items = soup.select(".review-item")
        if not items:
            break

        for it in items:
            rid = (it.get("id") or "").strip()
            if not rid or (rid in by_id and len(by_id[rid].get("text", "")) > 40):
                continue
            img = it.select_one(".subject-img img")
            book = (img.get("title") or img.get("alt") or "").strip() if img else ""
            a = it.select_one(".main-bd h2 a")
            title = a.get_text(strip=True) if a else ""
            rurl = a.get("href", "").strip() if a else f"https://book.douban.com/review/{rid}/"
            date = it.select_one(".main-meta").get_text(strip=True) if it.select_one(".main-meta") else ""
            try:
                req2 = urllib.request.Request(
                    f"https://www.douban.com/j/review/{rid}/full",
                    headers={**BROWSER_HEADERS, "Referer": page_url},
                )
                body = json.loads(urllib.request.urlopen(req2, timeout=20).read().decode("utf-8")).get("body", "")
                text = _html_to_text(body)
            except Exception:
                text = ""
            by_id[rid] = {"id": rid, "book": book, "title": title, "date": date, "url": rurl, "text": text}
            time.sleep(0.2)

        ordered = sorted(by_id.values(), key=lambda x: x.get("date", ""), reverse=True)
        out_json.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[douban] page {page}: total saved {len(ordered)}", flush=True)
        time.sleep(delay)
    return 0


def sync_wechat(out_dir: Path, min_chars: int = 80) -> int:
    appid = os.environ.get("WX_APPID", "").strip()
    secret = os.environ.get("WX_APPSECRET", "").strip()
    if not appid or not secret:
        raise RuntimeError("Please set WX_APPID and WX_APPSECRET environment variables.")

    tok_url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    tok_data = json.loads(urllib.request.urlopen(tok_url, timeout=20).read().decode("utf-8"))
    if "access_token" not in tok_data:
        raise RuntimeError(f"WeChat token error: {tok_data.get('errcode')} {tok_data.get('errmsg')}")
    token = tok_data["access_token"]

    def post(path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            f"https://api.weixin.qq.com{path}?access_token={token}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))

    records: list[dict] = []
    endpoints = [
        ("/cgi-bin/freepublish/batchget", {"no_content": 0}, "已发布"),
        ("/cgi-bin/material/batchget_material", {"type": "news"}, "历史素材"),
        ("/cgi-bin/draft/batchget", {"no_content": 0}, "草稿箱"),
    ]
    for path, base, label in endpoints:
        offset = 0
        while True:
            data = post(path, {**base, "offset": offset, "count": 20})
            if data.get("errcode"):
                print(f"[wechat/{label}] skipped (errcode={data.get('errcode')})")
                break
            items = data.get("item") or []
            total = data.get("total_count", 0)
            if not items:
                break
            for it in items:
                ts = it.get("update_time", 0)
                date_str = dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else ""
                for n in (it.get("content") or {}).get("news_item") or []:
                    title = (n.get("title") or "").strip()
                    text = _html_to_text(n.get("content") or "")
                    if title and len(text) >= min_chars:
                        records.append(
                            {
                                "source": label,
                                "title": title,
                                "author": (n.get("author") or "").strip(),
                                "url": (n.get("url") or "").strip(),
                                "date": date_str,
                                "text": text,
                            }
                        )
            offset += len(items)
            if offset >= total or len(items) < 20:
                break
            time.sleep(0.25)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "wechat_articles.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[wechat] saved {len(records)} articles to {out_dir / 'wechat_articles.json'}")
    return 0


def sync_zhihu(out_dir: Path, cli_path: str = "zhihu-cli", delay: float = 1.05) -> int:
    def run_cli(args: list[str]) -> dict:
        res = subprocess.run([cli_path, *args], capture_output=True, text=True, timeout=30)
        return json.loads(res.stdout.strip() or res.stderr.strip())

    all_items: list[dict] = []
    for ctype in ("answer", "article"):
        offset = "0"
        while True:
            resp = run_cli(["me", "contents", "--type", ctype, "--sort", "ts", "--order", "desc", "--offset", offset, "--limit", "20"])
            if resp.get("Code") != 0:
                raise RuntimeError(f"zhihu-cli error: {resp}")
            data = resp.get("Data") or {}
            all_items.extend(data.get("Items") or [])
            paging = data.get("Paging") or {}
            if paging.get("IsEnd", True) or not paging.get("NextOffset"):
                break
            offset = str(paging["NextOffset"])
            time.sleep(0.8)

    kept = []
    for it in all_items:
        title = (it.get("Title") or "").strip()
        if it.get("ContentType") == "answer" and re.search(r"(网站|网址|宝藏网站|免费网站|实用网站)", title):
            continue
        url = it.get("Url", "")
        resp = run_cli(["me", "content", "--content-url", url])
        body = _html_to_text(((resp.get("Data") or {}).get("Body") or "")) if resp.get("Code") == 0 else (it.get("Summary") or "")
        ts = it.get("CreatedAt", 0)
        kept.append(
            {
                "type": it.get("ContentType", "answer"),
                "title": title,
                "url": url,
                "date": dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else "",
                "likes": it.get("LikeCount", 0),
                "text": body,
            }
        )
        time.sleep(delay)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "zhihu_creations.json").write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[zhihu] saved {len(kept)} creations to {out_dir / 'zhihu_creations.json'}")
    return 0
