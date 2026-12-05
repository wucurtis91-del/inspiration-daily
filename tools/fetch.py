#!/usr/bin/env python3
"""灵感日报：从各来源抓候选项目，去掉推过的，写到 <资料夹>/.data/candidates-<日期>.json。

用法：python3 fetch.py [--home 资料夹] [--date YYYY-MM-DD] [--extra] [--topics a,b,c]
  --home    资料夹，默认环境变量 INSPIRATION_DAILY_HOME，再默认 ~/Desktop/灵感日报
  --extra   加餐：连今天日报推过的也排除，候选写到 candidates-<日期>-extra.json
  --topics  只按这些 GitHub topic 搜（代替兴趣档案里的轮换搜索词），用于"专门找 X"
"""
import datetime as dt
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from xml.etree import ElementTree as ET



def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


ROOT = os.path.expanduser(arg("--home") or os.environ.get("INSPIRATION_DAILY_HOME")
                          or "~/Desktop/灵感日报")
DATA = os.path.join(ROOT, ".data")
PROFILE = os.path.join(ROOT, "兴趣档案.md")
SEEN = os.path.join(DATA, "seen.json")
QUERY_LOG = os.path.join(DATA, "query-log.json")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")

# 每天每档轮换搜几个 GitHub topic
QUERIES_PER_TIER = {"close": 5, "near": 4, "far": 8}
TIER_HEADINGS = {"密切": "close", "有一点": "near", "新领域": "far"}

errors = []


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def norm_url(url):
    p = urllib.parse.urlsplit(url.strip())
    return f"{p.scheme}://{p.netloc.lower()}{p.path.rstrip('/')}"


def clip(text, n=220):
    text = re.sub(r"\s+", " ", html.unescape(text or "")).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def profile_queries():
    """读兴趣档案里每档的「GitHub 搜索词」。"""
    tiers, cur = {}, None
    try:
        lines = open(PROFILE, encoding="utf-8").read().splitlines()
    except OSError as e:
        errors.append(f"读不到兴趣档案：{e}")
        return tiers
    for line in lines:
        if line.startswith("## "):
            cur = next((v for k, v in TIER_HEADINGS.items() if k in line), None)
        m = re.match(r"GitHub 搜索词[：:](.*)", line.strip())
        if cur and m:
            tiers[cur] = [w.strip() for w in m.group(1).split(",") if w.strip()]
    return tiers


def pick_queries(tiers, today, extra=False):
    """按日期打乱，优先选最近 3 天没搜过的词。加餐换一个随机种子，也不记日志。"""
    log = load_json(QUERY_LOG, {})
    recent = set()
    for d, qs in log.items():
        if 0 < (today - dt.date.fromisoformat(d)).days <= 3:
            recent.update(qs)
    rng = random.Random(today.isoformat() + ("-extra" if extra else ""))
    chosen = {}
    for tier, words in tiers.items():
        words = words[:]
        rng.shuffle(words)
        fresh = [w for w in words if w not in recent]
        stale = [w for w in words if w in recent]
        chosen[tier] = (fresh + stale)[: QUERIES_PER_TIER.get(tier, 4)]
    if extra:
        return chosen
    log[today.isoformat()] = sum(chosen.values(), [])
    cutoff = today - dt.timedelta(days=30)
    log = {d: q for d, q in log.items() if dt.date.fromisoformat(d) >= cutoff}
    save_json(QUERY_LOG, log)
    return chosen


def gh_search(q, per_page=8):
    path = "search/repositories?" + urllib.parse.urlencode(
        {"q": q, "sort": "stars", "order": "desc", "per_page": per_page})
    if shutil.which("gh"):
        out = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=40)
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip()[:200])
        data = json.loads(out.stdout)
    else:
        data = json.loads(get("https://api.github.com/" + path))
    return data.get("items", [])


def repo_item(r, source, tag):
    return {
        "source": source,
        "title": r["full_name"],
        "url": r["html_url"],
        "desc": clip(r.get("description")),
        "heat": f"★{r.get('stargazers_count', 0):,}",
        "lang": r.get("language") or "",
        "topics": (r.get("topics") or [])[:8],
        "created": (r.get("created_at") or "")[:10],
        "query": tag,
    }


def github_new_hot(today):
    since = (today - dt.timedelta(days=14)).isoformat()
    return [repo_item(r, "GitHub 新晋热门", "new-hot")
            for r in gh_search(f"created:>{since} stars:>150", per_page=30)]


def github_topics(chosen, today):
    since = (today - dt.timedelta(days=365)).isoformat()
    items = []
    for tier, words in chosen.items():
        for w in words:
            try:
                for r in gh_search(f"topic:{w} created:>{since} stars:>20"):
                    items.append(repo_item(r, "GitHub 主题搜索", f"{tier}:{w}"))
            except Exception as e:  # noqa: BLE001
                errors.append(f"GitHub 搜 {w} 失败：{e}")
    return items


def github_trending(since):
    page = get(f"https://github.com/trending?since={since}")
    items = []
    for art in re.findall(r'<article class="Box-row">(.*?)</article>', page, re.S):
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="/([^"]+)"', art)
        if not m:
            continue
        name = m.group(1).strip()
        desc = re.search(r'<p class="[^"]*col-9[^"]*">(.*?)</p>', art, re.S)
        gain = re.search(r"([\d,]+) stars (today|this week)", art)
        total = re.search(r'href="/[^"]+/stargazers"[^>]*>.*?([\d,]+)\s*</a>', art, re.S)
        lang = re.search(r'itemprop="programmingLanguage">([^<]+)<', art)
        heat = " · ".join(x for x in [
            f"★{total.group(1)}" if total else "",
            f"+{gain.group(1)} {'今天' if gain and gain.group(2) == 'today' else '本周'}" if gain else "",
        ] if x)
        items.append({
            "source": "GitHub Trending",
            "title": name,
            "url": f"https://github.com/{name}",
            "desc": clip(re.sub(r"<[^>]+>", "", desc.group(1)) if desc else ""),
            "heat": heat,
            "lang": lang.group(1).strip() if lang else "",
            "query": f"trending-{since}",
        })
    return items


def show_hn():
    since = int(dt.datetime.now().timestamp()) - 3 * 86400
    url = ("https://hn.algolia.com/api/v1/search?tags=show_hn&hitsPerPage=60"
           f"&numericFilters=points%3E40,created_at_i%3E{since}")
    hits = json.loads(get(url)).get("hits", [])
    hits.sort(key=lambda h: h.get("points", 0), reverse=True)
    return [{
        "source": "Show HN",
        "title": clip(h.get("title", "").removeprefix("Show HN:").strip(), 120),
        "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
        "discussion": f"https://news.ycombinator.com/item?id={h['objectID']}",
        "desc": clip(h.get("story_text") or ""),
        "heat": f"▲{h.get('points', 0)} · {h.get('num_comments', 0)} 条评论",
        "query": "show-hn",
    } for h in hits[:30]]


def product_hunt():
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(get("https://www.producthunt.com/feed"))
    items = []
    for e in root.findall("a:entry", ns)[:30]:
        link = e.find("a:link", ns)
        content = e.findtext("a:content", "", ns)
        tagline = re.search(r"<p>\s*(.*?)\s*</p>", html.unescape(content), re.S)
        items.append({
            "source": "Product Hunt",
            "title": e.findtext("a:title", "", ns),
            "url": link.get("href") if link is not None else "",
            "desc": clip(tagline.group(1) if tagline else ""),
            "heat": "Product Hunt 近日上榜",
            "query": "producthunt",
        })
    return items


def hugging_face():
    items = []
    for m in json.loads(get("https://huggingface.co/api/models?sort=trendingScore&limit=15")):
        items.append({
            "source": "Hugging Face 模型",
            "title": m["id"],
            "url": f"https://huggingface.co/{m['id']}",
            "desc": m.get("pipeline_tag") or "",
            "heat": f"♥{m.get('likes', 0):,} · 下载 {m.get('downloads', 0):,}",
            "query": "hf-models",
        })
    for s in json.loads(get("https://huggingface.co/api/spaces?sort=trendingScore&limit=15&full=true")):
        card = s.get("cardData") or {}
        items.append({
            "source": "Hugging Face Space",
            "title": card.get("title") or s["id"],
            "url": f"https://huggingface.co/spaces/{s['id']}",
            "desc": clip(card.get("short_description") or ""),
            "heat": f"♥{s.get('likes', 0):,}",
            "query": "hf-spaces",
        })
    return items


def hackaday():
    root = ET.fromstring(get("https://hackaday.com/blog/feed/"))
    items = []
    for it in root.iter("item"):
        desc = re.sub(r"<[^>]+>", " ", it.findtext("description", ""))
        items.append({
            "source": "Hackaday",
            "title": clip(it.findtext("title", ""), 140),
            "url": it.findtext("link", ""),
            "desc": clip(desc, 260),
            "heat": "Hackaday 本周文章",
            "tags": [c.text for c in it.findall("category") if c.text][:6],
            "query": "hackaday",
        })
    return items


def recent_pulse_topics(today, days=14):
    """最近几天日报的「30 天风向」看过哪些话题：[(日期, 中文名（话题）)]，新的在前。"""
    out = []
    for f in os.listdir(DATA) if os.path.isdir(DATA) else []:
        m = re.match(r"picks-(\d{4}-\d{2}-\d{2})\.json$", f)
        if not m or not 0 < (today - dt.date.fromisoformat(m.group(1))).days <= days:
            continue
        p = load_json(os.path.join(DATA, f), {}).get("pulse") or {}
        if p.get("topic"):
            out.append((m.group(1), f"{p.get('label') or p['topic']}（{p['topic']}）"))
    return sorted(out, reverse=True)


def main():
    today = dt.date.fromisoformat(arg("--date") or dt.date.today().isoformat())
    extra = "--extra" in sys.argv
    topics = [t.strip() for t in (arg("--topics") or "").split(",") if t.strip()]
    if not os.path.exists(PROFILE) and not topics:
        print(f"还没有兴趣档案：{PROFILE}\n先按 SKILL.md「整理兴趣」建一个，再抓候选。")
        sys.exit(2)
    seen = load_json(SEEN, {})
    # 日报重跑时，当天日报自己推的不算重复；加餐要连今天日报的也排除
    seen_urls = {u for u, v in seen.items()
                 if extra or v.get("page", v.get("date")) != today.isoformat()}
    chosen = {"ask": topics} if topics else pick_queries(profile_queries(), today, extra)

    sources = [
        ("GitHub Trending 今日", lambda: github_trending("daily")),
        ("GitHub Trending 本周", lambda: github_trending("weekly")),
        ("GitHub 新晋热门", lambda: github_new_hot(today)),
        ("GitHub 主题搜索", lambda: github_topics(chosen, today)),
        ("Show HN", show_hn),
        ("Product Hunt", product_hunt),
        ("Hugging Face", hugging_face),
        ("Hackaday", hackaday),
    ]
    pool, counts, keys = [], {}, set()
    for name, fn in sources:
        try:
            got = fn()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name} 抓取失败：{e}")
            got = []
        kept = 0
        for it in got:
            if not it.get("url"):
                continue
            key = norm_url(it["url"])
            if key in keys or key in seen_urls:
                continue
            keys.add(key)
            pool.append(it)
            kept += 1
        counts[name] = f"{kept}/{len(got)}"

    for i, it in enumerate(pool, 1):
        it["id"] = i

    recent_far = sorted({v.get("domain", "") for v in seen.values()
                         if v.get("tier") == 3 and v.get("domain")
                         and 0 < (today - dt.date.fromisoformat(v["date"])).days <= 7})
    recent_pulse = recent_pulse_topics(today)
    out = {
        "date": today.isoformat(),
        "weekday": today.isoweekday(),
        "queries": chosen,
        "counts": counts,
        "errors": errors,
        "recent_far_domains": recent_far,
        "recent_pulse_topics": recent_pulse,
        "seen_total": len(seen),
        "candidates": pool,
    }
    path = os.path.join(DATA, f"candidates-{today.isoformat()}{'-extra' if extra else ''}.json")
    save_json(path, out)

    print(f"候选写到：{path}")
    print(f"共 {len(pool)} 条（已去掉推过的 {len(seen_urls)} 条记录里的重复）")
    for k, v in counts.items():
        print(f"  {k}: 留下/抓到 {v}")
    for tier, ws in chosen.items():
        print(f"  今日搜索词 {tier}: {', '.join(ws)}")
    if recent_far:
        print(f"  最近 7 天新领域已用过：{', '.join(recent_far)}")
    if recent_pulse:
        print("  最近 14 天 30 天风向已看过：" + "；".join(f"{d} {t}" for d, t in recent_pulse))
    for e in errors:
        print(f"  ⚠ {e}")
    # 旧候选文件只留 14 天
    for f in os.listdir(DATA):
        m = re.match(r"candidates-(\d{4}-\d{2}-\d{2})(-extra)?\.json$", f)
        if m and (today - dt.date.fromisoformat(m.group(1))).days > 14:
            os.remove(os.path.join(DATA, f))


if __name__ == "__main__":
    main()
