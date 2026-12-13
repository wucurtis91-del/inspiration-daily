#!/usr/bin/env python3
"""灵感日报：从各来源抓候选项目，去掉推过的，写到 <资料夹>/.data/candidates-<日期>.json。

用法：python3 fetch.py [--home 资料夹] [--date YYYY-MM-DD] [--extra] [--topics a,b,c]
  --home    资料夹，默认环境变量 INSPIRATION_DAILY_HOME，再默认 ~/Desktop/灵感日报
  --extra   加餐：连今天日报推过的也排除，候选写到 candidates-<日期>-extra.json
  --topics  只按这些 GitHub topic 搜（代替兴趣档案里的轮换搜索词），用于"专门找 X"
"""
import datetime as dt
import html
from email.utils import parsedate_to_datetime
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from discovery import History, daily_page, dump, identities, norm_url, read, load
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
QUERIES_PER_TIER = {"close": 3, "near": 4, "far": 9}
TIER_HEADINGS = {"密切": "close", "有一点": "near", "新领域": "far"}

errors = []


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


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
        lines = read(PROFILE, "").splitlines()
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


def pick_queries(tiers, today, extra=False, history=None):
    """Least recently searched first. Reserve one optional slot for explicit interest."""
    log = load_json(QUERY_LOG, {})
    last = {q: date for date in sorted(log) if date < today.isoformat() for q in log[date]}
    rng = random.Random(today.isoformat() + ("-extra" if extra else ""))
    chosen, used = {}, set()
    if history:
        fresh = [q for q, _ in history.topics.most_common()
                 if history.key(q) not in history.blocks and
                 re.fullmatch('[a-z0-9][a-z0-9-]{1,48}', q) and
                 last.get(q, '') < (today - dt.timedelta(days=5)).isoformat()]
        if fresh:
            chosen["feedback"] = fresh[:1]
            used.update(fresh[:1])
    for tier, words in tiers.items():
        words = [q for q in dict.fromkeys(words) if q not in used
                 and (not history or history.key(q) not in history.blocks)]
        rng.shuffle(words)
        words.sort(key=lambda w: last.get(w, ''))
        chosen[tier] = words[:QUERIES_PER_TIER.get(tier, 4)]
        used.update(chosen[tier])
    if not extra:
        log[today.isoformat()] = sum(chosen.values(), [])
        cutoff = (today - dt.timedelta(days=60)).isoformat()
        dump(QUERY_LOG, {d: q for d, q in log.items() if d >= cutoff})
    return chosen


def gh_search(q, per_page=8, sort="stars"):
    path = "search/repositories?" + urllib.parse.urlencode(
        {"q": q, "sort": sort, "order": "desc", "per_page": per_page})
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
        "updated": (r.get("pushed_at") or "")[:10],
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
        for idx, w in enumerate(words):
            try:
                # Recent, small experiments and mature projects with substantive updates.
                mode = (idx + today.toordinal()) % 3
                active = (today - dt.timedelta(days=60)).isoformat()
                new = (today - dt.timedelta(days=75)).isoformat()
                q = [f"created:>{since} stars:>9", f"pushed:>{active} stars:>20",
                     f"created:>{new} stars:>1"][mode]
                for r in gh_search(f"topic:{w} {q} archived:false fork:false",
                                   sort="updated" if mode == 1 else "stars"):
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


FEEDS = {
    'The Pudding': 'https://pudding.cool/feed/index.xml',
    'Public Domain Review': 'https://publicdomainreview.org/rss.xml',
    'Colossal': 'https://www.thisiscolossal.com/feed/',
    'FlowingData': 'https://flowingdata.com/feed/',
    'Quanta Magazine': 'https://www.quantamagazine.org/feed/',
    'Raspberry Pi': 'https://www.raspberrypi.com/feed/',
    'ESA': 'https://www.esa.int/rssfeed/Our_Activities/Space_Science',
}


def field_notes(name, today):
    """These feeds are leads, not automatic endorsements or the primary source."""
    root = ET.fromstring(get(FEEDS[name], timeout=12))
    out = []
    for it in root.iter('item'):
        try:
            published = parsedate_to_datetime(it.findtext('pubDate', '')).date()
        except (ValueError, TypeError):
            continue
        if not 0 <= (today - published).days <= 60:
            continue
        desc = re.sub(r'<[^>]+>', ' ', html.unescape(it.findtext('description', '')))
        out.append(dict(source=name, title=clip(it.findtext('title', ''), 130),
                        url=it.findtext('link', '').strip(), desc=clip(desc), query='field:' + name,
                        published=str(published), heat=f'{published} 刊出'))
    return out[:6]


def ranked_pool(sources, history):
    pool, counts, keys, reasons = [], {}, set(), Counter()

    def fetch(source):
        name, fn = source
        try:
            return name, fn()
        except Exception as e:
            errors.append(f"{name} 抓取失败：{e}")
            return name, []

    with ThreadPoolExecutor(max_workers=5) as workers:
        for name, got in workers.map(fetch, sources):
            kept = 0
            for it in got:
                url = norm_url(it.get('url'))
                ids = identities(it)
                if not url or ids & keys or history.duplicate(it):
                    reasons['相同项目或链接'] += 1
                    continue
                tags = [it['query'].split(':')[-1]] + (it.get('topics') or [])
                if any(history.key(t) in history.blocks for t in tags):
                    reasons['反馈屏蔽'] += 1
                    continue
                text = it['title'] + ' ' + it.get('desc', '')
                if re.search(r'\b(nsfw|hentai|jailbreak|ransomware|malware|uncensored|pentesting|penetration testing|offensive security|cheats?|red team|hardware obfuscation)\b|破解|外挂|绕过付费', text, re.I):
                    reasons['排除类目'] += 1
                    continue
                keys.update(ids)
                hits = history.hits[url]
                date = it.get('created') or it.get('published') or ''
                new = date >= (history.today - dt.timedelta(days=45)).isoformat()
                score = 5 * new + 4 * (it['query'].startswith(('far:', 'field:'))) - min(12, hits * 2)
                score += 6 * it['query'].startswith('feedback:') + 2 * bool(it.get('desc'))
                score -= 5 * bool(re.search(r'\b(agent[s]?|llms?|copilot|mcp)\b', text, re.I))
                it.update(prior_appearances=hits, score=score)
                pool.append(it)
                kept += 1
            counts[name] = f"{kept}/{len(got)}"

    pool.sort(key=lambda x: -x['score'])
    for i, it in enumerate(pool, 1):
        it['id'] = i
    # Mix discovery channels in the reading queue. Keep the full pool available.
    limits, shortlist = Counter(), []
    for it in pool:
        lane = it['query'].split(':')[0]
        lane = it['source'] if lane == 'field' else lane
        if limits[lane] < (5 if lane in ('far', 'close', 'near') else 2):
            shortlist.append(it['id'])
            limits[lane] += 1
    return pool, counts, reasons, shortlist


def main():
    today = dt.date.fromisoformat(arg("--date") or dt.date.today().isoformat())
    extra = "--extra" in sys.argv
    topics = [t.strip() for t in (arg("--topics") or "").split(",") if t.strip()]
    if not os.path.exists(PROFILE) and not topics:
        print(f"还没有兴趣档案：{PROFILE}\n先按 SKILL.md「整理兴趣」建一个，再抓候选。")
        sys.exit(2)
    seen = load(SEEN, {})
    page = '' if extra else daily_page(DATA, today.isoformat())
    hist = History(DATA, today, page, read(PROFILE, ''), seen)
    chosen = {"ask": topics} if topics else pick_queries(profile_queries(), today, extra, hist)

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
    if not topics:
        sources.extend((name, lambda n=name: field_notes(n, today)) for name in FEEDS)
    pool, counts, reasons, shortlist = ranked_pool(sources, hist)

    recent_far = sorted({v.get("domain", "") for v in seen.values()
                         if v.get("tier") == 3 and v.get("domain")
                         and 0 < (today - dt.date.fromisoformat(v["date"])).days <= 7})
    recent_pulse = hist.pulses
    out = {
        "date": today.isoformat(),
        "weekday": today.isoweekday(),
        "queries": chosen,
        "counts": counts,
        "errors": errors,
        "recent_far_domains": recent_far,
        "recent_pulse_topics": recent_pulse,
        "seen_total": len(seen),
        "history": hist.brief(), "shortlist": shortlist, "filtered": reasons,
        "candidates": pool,
    }
    path = os.path.join(DATA, f"candidates-{today.isoformat()}{'-extra' if extra else ''}.json")
    dump(path, out)

    print(f"候选写到：{path}")
    print(f"共 {len(pool)} 条（已去掉推过的 {len(seen)} 条记录里的重复）")
    print("过滤统计：", dict(reasons))
    print("选题前请看 history，含近两期互动、冷却的原理/用途、用户主动反馈。")
    print("先看这些候选编号：", shortlist)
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
