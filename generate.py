import json, re, os, sys, socket, feedparser
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

CST = timezone(timedelta(hours=8))
UA = "TodayTenBot/1.0"
socket.setdefaulttimeout(20)

WEIGHTS = {"人民网": 1.5, "纽约时报中文": 1.4, "FT中文网": 1.4, "DW中文": 1.3,
           "36氪": 1.1, "IT之家": 1.0, "Solidot": 1.0, "少数派": 0.9, "新浪新闻": 1.2}
KW = ["发布", "决定", "政策", "央行", "国务院", "事故", "判决", "制裁",
      "协议", "峰会", "突破", "发射", "辞职", "选举", "战争", "停火", "经济", "股市", "关税"]

def fetch(src):
    try:
        feed = feedparser.parse(src["url"], agent=UA)
        if feed.bozo and not feed.entries:
            return []
        out = []
        for e in feed.entries[:40]:
            t, l = (e.get("title") or "").strip(), (e.get("link") or "").strip()
            if not t or not l:
                continue
            p = e.get("published_parsed") or e.get("updated_parsed")
            ts = datetime(*p[:6], tzinfo=timezone.utc) if p else None
            out.append({"title": t, "link": l, "source": src["name"], "ts": ts,
                        "weight": WEIGHTS.get(src["name"], 1.0)})
        return out
    except Exception:
        return []

def score(it, now):
    s = it["weight"]
    for k in KW:
        if k in it["title"]:
            s += 2.0
            break
    if it["ts"]:
        age = (now - it["ts"]).total_seconds() / 3600
        s += 1.5 if age <= 24 else (0.8 if age <= 48 else (-1.0 if age > 96 else 0))
    return s

def dedupe(items):
    seen = {}
    for it in items:
        k = re.sub(r"[\s\W]+", "", it["title"])[:50]
        if k and (k not in seen or it["weight"] > seen[k]["weight"]):
            seen[k] = it
    return list(seen.values())

def html(items, date):
    cards = "".join(
        f'<article class="item"><span class="num">{i:02d}</span><div class="body">'
        f'<a href="{it["link"]}" target="_blank" rel="noopener">'
        f'{it["title"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")}</a>'
        f'<div class="meta">{it["source"]}</div></div></article>'
        for i, it in enumerate(items, 1)
    )
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="generated-at" content="{date}"><title>今日十条 · {date}</title>
<style>body{{font-family:-apple-system,"PingFang SC",sans-serif;max-width:720px;margin:0 auto;padding:24px 16px;background:#fafafa}}
h1{{font-size:22px;margin:0 0 4px}}.date{{color:#666;font-size:14px;margin-bottom:24px}}
.item{{display:flex;gap:14px;padding:14px 0;border-bottom:1px solid #eaeaea}}
.num{{font-size:20px;font-weight:700;color:#bbb;min-width:32px}}
.body a{{font-size:16px;line-height:1.5;color:#1a1a1a;text-decoration:none}}
.meta{{font-size:12px;color:#888;margin-top:4px}}</style></head><body>
<h1>今日十条</h1><div class="date">{date} · 每天 18:00 更新</div>{cards}
<footer style="margin-top:32px;font-size:12px;color:#aaa">由 GitHub Actions 自动生成</footer>
</body></html>"""

def main():
    with open("sources.json", encoding="utf-8") as f:
        sources = json.load(f)
    now = datetime.now(timezone.utc)
    all_items = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for fut in as_completed([pool.submit(fetch, s) for s in sources]):
            all_items.extend(fut.result())
    print(f"抓取到 {len(all_items)} 条原始条目")
    items = dedupe(all_items)
    for it in items:
        it["score"] = score(it, now)
    items.sort(key=lambda x: x["score"], reverse=True)
    top10 = items[:10]
    if len(top10) < 10:
        sys.exit(f"有效条目不足 10 条（实际 {len(top10)} 条），拒绝发布")
    os.makedirs("public", exist_ok=True)
    date = datetime.now(CST).strftime("%Y-%m-%d")
    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(html(top10, date))
    print(f"已生成 {date} 的今日十条")
    for it in top10:
        print(f"  - [{it['source']}] {it['title']}")

if __name__ == "__main__":
    main()
