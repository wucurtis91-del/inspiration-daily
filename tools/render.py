#!/usr/bin/env python3
"""灵感日报：把挑好的条目（picks JSON）做成页面，并记进「已推过」清单。

用法：python3 render.py <picks.json> [--home 资料夹] [--dry-run]

探索版 version=2 见 references/edition.md。以下兼容旧版和加餐：
{
  "date": "2026-10-28",
  "kind": "daily",            （日报 daily，默认；加餐 extra）
  "page": "2026-10-28-加餐",   （可选，只有改已生成的加餐页时才填，填 render 上次打印的页名）
  "intro": "一两句今日概览",
  "items": [
    {"tier": 1, "domain": "PCB 设计", "title": "...", "url": "...", "source": "GitHub Trending",
     "heat": "★754", "what": "它是什么", "background": "（新领域必填）领域背景",
     "inspiration": "灵感点", "discussion": "（可选）讨论页链接"}
  ],
  "brainstorm": {"title": "...", "body": "...", "uses": [2, 7]},
  "pulse": {                  （可选：30 天风向，用 last30days 查一个话题最近 30 天的讨论）
    "topic": "Home Assistant Zigbee", （实际拿去查的话题）
    "label": "智能家居的 Zigbee",    （页面上显示的中文名）
    "why": "为什么今天看这个，一句",
    "summary": "这 30 天大家主要在聊什么，一两句",
    "points": [{"text": "要点", "url": "原帖链接", "source": "Reddit r/homeassistant"}],  （2–6 条）
    "quote": {"text": "一句原话或译文", "who": "谁说的", "url": "链接"},   （可选）
    "coverage": "Reddit 14 帖 · HN 6 · YouTube 3",
    "gaps": "（可选）哪些来源这次没查到或没查"
  }
}
tier：1 = 密切相关，2 = 有一点相关，3 = 新领域。
日报：10–20 条，三档按 30/30/40 分，brainstorm 必填；更新「最新日报.html」并存进「往期」。
加餐：1–20 条，三档不限，brainstorm 可选；只存进「往期/<日期>-加餐N.html」，不动最新日报。
--dry-run 只检查，不发布。--preview 文件名 在指定位置生成独立示例，不写档案或反馈口令。
"""
import datetime as dt
import html
import json
import os
import sys
import re
from pathlib import Path
from discovery import (History, daily_page, dump, load, norm_url, read, save,
                       validate_edition)
import studio



def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


ROOT = os.path.expanduser(arg("--home") or os.environ.get("INSPIRATION_DAILY_HOME")
                          or "~/Desktop/灵感日报")
DATA = os.path.join(ROOT, ".data")
ARCHIVE = os.path.join(ROOT, "往期")
LATEST = os.path.join(ROOT, "最新日报.html")
SEEN = os.path.join(DATA, "seen.json")

TIERS = {
    1: ("密切相关", "跟你正在做的事直接有关"),
    2: ("有一点相关", "你熟悉领域的邻居"),
    3: ("新领域", "你还没碰过的方向"),
}
WEEKDAYS = "一二三四五六日"
counts_by_source = {}  # 各来源候选数，main() 从 candidates 文件读进来


def expected_split(n):
    t1 = int(n * 0.3 + 0.5)
    return t1, t1, n - 2 * t1


def validate(picks, seen, page, hist=None):
    errs, warns = [], []
    day = dt.date.fromisoformat(picks["date"])
    daily = picks.get("kind", "daily") == "daily"
    items = picks.get("items") or []
    n = len(items)
    edition = picks.get("version") == 2
    if edition:
        errs.extend(validate_edition(picks, hist or History(DATA, day, page, seen=seen)))
    elif daily:
        if not 10 <= n <= 20:
            errs.append(f"条目数 {n}，日报应在 10 到 20 之间")
        want = 20 if day.isoweekday() >= 6 else 10
        if n != want:
            warns.append(f"{'周末' if want == 20 else '工作日'}默认 {want} 条，现在 {n} 条")
        counts = tuple(sum(1 for it in items if it.get("tier") == t) for t in (1, 2, 3))
        if counts != expected_split(n):
            errs.append(f"三档比例应为 {expected_split(n)}，现在 {counts}")
    elif not 1 <= n <= 20:
        errs.append(f"条目数 {n}，加餐应在 1 到 20 之间")
    urls = set()
    for i, it in enumerate(items, 1):
        for k in ("tier", "title", "url", "source", "what", "inspiration", "domain"):
            if not it.get(k):
                errs.append(f"第 {i} 条缺 {k}")
        if it.get("tier") not in (1, 2, 3):
            errs.append(f"第 {i} 条 tier 应为 1、2 或 3")
        if it.get("tier") == 3 and not it.get("background"):
            errs.append(f"第 {i} 条是新领域，缺 background")
        key = norm_url(it.get("url", ""))
        if not key or (it.get("discussion") and not norm_url(it["discussion"])):
            errs.append(f"第 {i} 条链接无效")
        if key in urls:
            errs.append(f"第 {i} 条和前面重复：{it.get('url')}")
        urls.add(key)
        old = seen.get(key)
        if old and old.get("page", old.get("date")) != page:
            errs.append(f"第 {i} 条 {old.get('date')} 已经推过：{it.get('title')}")
    far = [it.get("domain") for it in items if it.get("tier") == 3]
    if len(set(far)) < len(far):
        warns.append("新领域里有重复的领域，最好每条换一个")
    b = picks.get("brainstorm") or {}
    if daily and not edition and not (b.get("title") and b.get("body")):
        errs.append("缺 brainstorm（今日脑洞）的 title 或 body")
    if b and (not b.get('body') or not b.get('title') or
              any(type(n) is not int or n < 1 or n > len(items) for n in b.get('uses', []))):
        errs.append('脑洞缺标题、正文或引用了错误的编号')
    p = picks.get("pulse")
    if p:
        for k in ("topic", "label", "summary", "coverage"):
            if not p.get(k):
                errs.append(f"pulse（30 天风向）缺 {k}")
        points = p.get("points") or []
        if not 2 <= len(points) <= 6:
            errs.append(f"pulse 要点 {len(points)} 条，应在 2 到 6 之间")
        for i, pt in enumerate(points, 1):
            if not pt.get("text"):
                errs.append(f"pulse 第 {i} 个要点缺 text")
            if not norm_url(pt.get("url")):
                errs.append(f"pulse 第 {i} 个要点缺原帖链接 url")
        q = p.get("quote")
        if q and not (q.get("text") and norm_url(q.get("url"))):
            errs.append("pulse 的 quote 要有 text 和 url，没有就别填")
    return errs, warns


def esc(s):
    return html.escape(str(s or ""))


CSS = """
:root{--bg:#f5f1e8;--paper:#fffcf6;--ink:#211d17;--muted:#6f675b;--faint:#9a9284;--line:#e3dbcb;
--t1:#b8460f;--t1bg:#fbeadf;--t2:#0e6f66;--t2bg:#dff1ed;--t3:#5b3fc4;--t3bg:#ebe5fb;--idea:#fff6d9;}
@media (prefers-color-scheme:dark){:root{--bg:#15130f;--paper:#1e1b16;--ink:#ece5d8;--muted:#a69d8e;
--faint:#7b7366;--line:#38322a;--t1:#f39a5c;--t1bg:#36231a;--t2:#5fd3c3;--t2bg:#142e2a;--t3:#b9a8f5;
--t3bg:#272040;--idea:#2d2817;}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.7;
font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Helvetica Neue",sans-serif;font-size:16px}
a{color:inherit}
.wrap{max-width:820px;margin:0 auto;padding:56px 20px 88px}
.kicker{font-size:13px;letter-spacing:.18em;color:var(--muted)}
h1{font-family:"Songti SC","STSong",Georgia,serif;font-weight:700;font-size:44px;line-height:1.15;margin:6px 0 4px}
.date{color:var(--muted);font-size:15px}
.intro{font-size:17px;margin:22px 0 26px;max-width:40em}
.mix{display:flex;height:10px;border-radius:5px;overflow:hidden;margin:0 0 10px}
.mix span{display:block}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--muted);margin-bottom:8px}
.legend b{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px;vertical-align:1px}
section{margin-top:46px}
.sec-head{display:flex;align-items:baseline;gap:12px;border-bottom:1px solid var(--line);padding-bottom:8px}
.sec-head h2{font-family:"Songti SC","STSong",Georgia,serif;font-size:26px;margin:0}
.sec-head p{margin:0;color:var(--muted);font-size:14px}
.card{background:var(--paper);border:1px solid var(--line);border-radius:14px;padding:20px 22px 18px;margin:16px 0}
.top{display:flex;gap:14px;align-items:flex-start}
.num{font-family:Georgia,serif;font-size:15px;color:var(--faint);min-width:22px;padding-top:3px}
.card h3{font-size:19px;line-height:1.4;margin:0;word-break:break-word}
.card h3 a{text-decoration:none;background-image:linear-gradient(currentColor,currentColor);
background-size:0 1px;background-repeat:no-repeat;background-position:0 100%;transition:background-size .2s}
.card h3 a:hover{background-size:100% 1px}
.meta{display:flex;flex-wrap:wrap;gap:6px 10px;margin-top:6px;font-size:13px;color:var(--muted)}
.chip{border-radius:999px;padding:1px 9px;font-size:12px}
.t1 .chip.dom{background:var(--t1bg);color:var(--t1)}
.t2 .chip.dom{background:var(--t2bg);color:var(--t2)}
.t3 .chip.dom{background:var(--t3bg);color:var(--t3)}
.chip.src{border:1px solid var(--line)}
.body{margin-left:36px}
.body p{margin:10px 0 0}
.lbl{font-size:12px;letter-spacing:.08em;color:var(--faint);margin-right:6px}
.idea{background:var(--idea);border-radius:10px;padding:10px 14px;margin-top:12px}
.t1 h2{color:var(--t1)}.t2 h2{color:var(--t2)}.t3 h2{color:var(--t3)}
.brain{margin-top:52px;border:1.5px dashed var(--faint);border-radius:16px;padding:22px 24px}
.brain .kicker{margin-bottom:4px}
.brain h2{font-family:"Songti SC","STSong",Georgia,serif;font-size:24px;margin:0 0 8px}
.brain .uses{font-size:13px;color:var(--muted);margin-top:10px}
.pulse{margin-top:52px;background:var(--paper);border:1px solid var(--line);border-left:4px solid var(--t2);
border-radius:16px;padding:22px 24px}
.pulse h2{font-family:"Songti SC","STSong",Georgia,serif;font-size:24px;margin:2px 0 4px}
.pulse .why{color:var(--muted);font-size:14px;margin:0 0 10px}
.pulse ol{margin:12px 0 0;padding-left:1.4em}
.pulse li{margin:8px 0}
.pulse li .src{font-size:12px;color:var(--faint);margin-left:6px;white-space:nowrap}
.pulse blockquote{margin:14px 0 0;padding:8px 14px;border-left:3px solid var(--line);color:var(--muted)}
.pulse blockquote cite{display:block;font-size:12px;font-style:normal;margin-top:4px}
.pulse .cov{font-size:12px;color:var(--faint);margin-top:12px}
.pulse .fb{margin-left:0}
footer{margin-top:56px;padding-top:16px;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
footer .past{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px}
footer .past a{text-decoration:none;border-bottom:1px solid var(--line)}
.fb{margin:14px 0 0 36px;padding-top:12px;border-top:1px dashed var(--line)}
.fb .btns{display:flex;flex-wrap:wrap;gap:8px}
.fb button,.savebar button,.general button{font:inherit;font-size:13px;color:var(--muted);background:transparent;
border:1px solid var(--line);border-radius:999px;padding:3px 12px;cursor:pointer}
.fb button[aria-pressed=true][data-v=like]{background:var(--t2bg);color:var(--t2);border-color:var(--t2)}
.fb button[aria-pressed=true][data-v=dislike]{background:var(--t1bg);color:var(--t1);border-color:var(--t1)}
textarea.note{display:block;width:100%;margin-top:8px;min-height:2.6em;resize:vertical;font:inherit;font-size:14px;
color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:8px 10px}
textarea.note:focus{outline:2px solid var(--faint);outline-offset:1px}
.brain textarea.note{background:var(--paper)}
.general{margin-top:40px;background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:20px 22px}
.general h2{font-family:"Songti SC","STSong",Georgia,serif;font-size:22px;margin:0 0 4px}
.general p{margin:0;color:var(--muted);font-size:14px}
.general .row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-top:12px}
.general button.save,.savebar button{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.status{font-size:13px;color:var(--muted)}
.savebar{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);display:none;align-items:center;gap:12px;
background:var(--paper);border:1px solid var(--line);border-radius:999px;padding:8px 10px 8px 18px;
box-shadow:0 6px 24px rgba(0,0,0,.12);font-size:14px;max-width:calc(100% - 32px)}
.savebar.show{display:flex}
@media (max-width:560px){h1{font-size:34px}.body{margin-left:0}.fb{margin-left:0}.card{padding:16px}}
"""


def render(picks, counts, past_links, generated_at, page):
    day = dt.date.fromisoformat(picks["date"])
    daily = picks.get("kind", "daily") == "daily"
    name_cn, name_en = ("灵感日报", "INSPIRATION DAILY") if daily else ("灵感加餐", "INSPIRATION EXTRA")
    items = picks["items"]
    total = len(items)
    numbered = list(enumerate(items, 1))
    title_of = {i: it["title"] for i, it in numbered}

    mix = "".join(f'<span style="width:{c / total * 100:.1f}%;background:var(--t{t})"></span>'
                  for t, c in zip((1, 2, 3), counts) if c)
    legend = "".join(f'<span><b style="background:var(--t{t})"></b>{TIERS[t][0]} {c} 条</span>'
                     for t, c in zip((1, 2, 3), counts))

    sections = []
    for t in (1, 2, 3):
        if not any(it["tier"] == t for it in items):
            continue
        cards = []
        for i, it in numbered:
            if it["tier"] != t:
                continue
            extra = []
            if it.get("background"):
                extra.append(f'<p><span class="lbl">背景</span>{esc(it["background"])}</p>')
            meta = [f'<span class="chip dom">{esc(it["domain"])}</span>',
                    f'<span class="chip src">{esc(it["source"])}</span>']
            if it.get("heat"):
                meta.append(f"<span>{esc(it['heat'])}</span>")
            if it.get("discussion"):
                meta.append(f'<a href="{esc(it["discussion"])}">讨论</a>')
            cards.append(f"""
<article class="card">
  <div class="top"><div class="num">{i:02d}</div><div>
    <h3><a href="{esc(it['url'])}">{esc(it['title'])}</a></h3>
    <div class="meta">{''.join(meta)}</div></div></div>
  <div class="body">
    <p><span class="lbl">是什么</span>{esc(it['what'])}</p>
    {''.join(extra)}
    <p class="idea"><span class="lbl">灵感点</span>{esc(it['inspiration'])}</p>
  </div>
  <div class="fb" data-key="item-{i}">
    <div class="btns"><button type="button" data-v="like" aria-pressed="false">有意思</button>
    <button type="button" data-v="dislike" aria-pressed="false">这类别推了</button></div>
    <textarea class="note" rows="1" placeholder="想说点什么（可选）"></textarea>
  </div>
</article>""")
        name, sub = TIERS[t]
        sections.append(f"""
<section class="t{t}">
  <div class="sec-head"><h2>{name}</h2><p>{sub}</p></div>
  {''.join(cards)}
</section>""")

    b = picks.get("brainstorm") or {}
    uses = [u for u in b.get("uses") or [] if u in title_of]
    uses_html = ("<div class='uses'>由 " + " + ".join(f"{u:02d} {esc(title_of[u])}" for u in uses)
                 + " 拼出来</div>") if uses else ""
    brain = f"""<div class="brain">
  <div class="kicker">今日脑洞</div>
  <h2>{esc(b['title'])}</h2>
  <p>{esc(b['body'])}</p>
  {uses_html}
  <div class="fb" data-key="brainstorm" style="margin-left:0">
    <textarea class="note" rows="2" placeholder="对这个脑洞的想法：想做吗、怎么改、还能拼什么"></textarea>
  </div>
</div>""" if b.get("title") and b.get("body") else ""

    src_counts = "，".join(f"{k} {v.split('/')[0]}" for k, v in counts_by_source.items()) \
        if counts_by_source else ""
    past = "".join(f'<a href="{href}">{label}</a>' for label, href in past_links)

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name_cn} · {day.month}月{day.day}日</title>
<style>{CSS}</style></head>
<body><div class="wrap">
<header>
  <div class="kicker">{name_en}</div>
  <h1>{name_cn}</h1>
  <div class="date">{day.year} 年 {day.month} 月 {day.day} 日 · 周{WEEKDAYS[day.weekday()]} · {total} 条</div>
  <p class="intro">{esc(picks.get('intro'))}</p>
  <div class="mix">{mix}</div>
  <div class="legend">{legend}</div>
</header>
{''.join(sections)}
{pulse_html(picks.get("pulse"))}
{brain}
{feedback_html(picks, page)}
<footer>
  <div>生成于 {generated_at}。{('候选来源：' + src_counts + '。') if src_counts else ''}兴趣是按你的 AI 记忆整理的，放在「兴趣档案.md」；想调整直接改，或者跟 AI 说一声。</div>
  {('<div class="past">往期：' + past + '</div>') if past else ''}
</footer>
</div></body></html>
"""


def pulse_html(p):
    """30 天风向：last30days 查到的某个话题最近 30 天的讨论。没有就不显示。"""
    if not p:
        return ""
    points = "".join(
        f'<li><a href="{esc(pt["url"])}">{esc(pt["text"])}</a>'
        + (f'<span class="src">{esc(pt["source"])}</span>' if pt.get("source") else "") + "</li>"
        for pt in p.get("points") or [])
    q = p.get("quote") or {}
    quote = (f'<blockquote>{esc(q["text"])}<cite><a href="{esc(q["url"])}">{esc(q.get("who") or "原帖")}</a>'
             f'</cite></blockquote>') if q.get("text") and q.get("url") else ""
    cov = "最近 30 天 · " + esc(p.get("coverage")) + (f"。{esc(p['gaps'])}" if p.get("gaps") else "")
    return f"""<div class="pulse">
  <div class="kicker">30 天风向</div>
  <h2>{esc(p['label'])}</h2>
  {f'<p class="why">{esc(p["why"])}</p>' if p.get("why") else ''}
  <p>{esc(p['summary'])}</p>
  <ol>{points}</ol>
  {quote}
  <div class="cov">{cov}</div>
  <div class="fb" data-key="pulse">
    <div class="btns"><button type="button" data-v="like" aria-pressed="false">有意思</button>
    <button type="button" data-v="dislike" aria-pressed="false">这个话题别看了</button></div>
    <textarea class="note" rows="1" placeholder="想追哪个话题、这块有没有用（可选）"></textarea>
  </div>
</div>"""


FEEDBACK_JS = r"""
(function(){
  var meta = JSON.parse(document.getElementById('fb-meta').textContent);
  var KEY = 'inspiration-daily-feedback:' + meta.page;
  var state = {}, dirty = false;
  try { state = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { state = {}; }
  if (state._ids && JSON.stringify(state._ids) !== JSON.stringify(meta.items.map(function(x){return x.url;}))) state = {};
  state._ids = meta.items.map(function(x){return x.url;});
  var saved = state._saved || '';
  dirty = !!state._dirty;
  var auto = false, timer = null, rev = 0;  // auto：本机的反馈服务收到了，不用下载文件
  var bar = document.querySelector('.savebar'), status = document.querySelector('.general .status');
  function count(){ var n = 0; for (var k in state) if (k[0] !== '_' && (state[k].vote || (state[k].note || '').trim())) n++; return n; }
  function show(){
    window.dispatchEvent(new CustomEvent('inspiration-state', {detail: state}));
    var n = count();
    bar.classList.toggle('show', dirty && !auto);
    bar.querySelector('span').textContent = n ? '写了 ' + n + ' 条反馈，还没保存' : '反馈已撤销，尚未保存';
    status.textContent = dirty ? (n && !auto ? '有改动还没保存' : '') : (saved ? (auto ? '已自动存好（' : '已保存（') + saved + '），下次生成日报时会读到' : '');
    document.querySelectorAll('button.save').forEach(function(b){ b.style.display = auto ? 'none' : ''; });
  }
  function persist(){ dirty = true; state._dirty = true; rev++; try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} show(); clearTimeout(timer); timer = setTimeout(send, 700); }
  function markSaved(){
    dirty = false; state._dirty = false; saved = new Date().toLocaleString('zh-CN', {hour12: false});
    state._saved = saved; try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
    show();
  }
  window.addEventListener("inspiration-read", show);
  function send(){
    if (!meta.endpoint || !window.fetch) return;
    var r0 = rev, body = JSON.stringify(Object.assign(collect(), {token: meta.token}));
    fetch(meta.endpoint, {method: 'POST', headers: {'Content-Type': 'text/plain'}, body: body, keepalive: true})
      .then(function(r){ return r.ok ? r.json() : Promise.reject(); })
      .then(function(){ auto = true; if (r0 === rev) markSaved(); else show(); })
      .catch(function(){ auto = false; show(); });
  }
  document.querySelectorAll('[data-key]').forEach(function(box){
    var k = box.getAttribute('data-key'); var st = state[k] = state[k] || {};
    var ta = box.querySelector('textarea');
    if (ta) { ta.value = st.note || ''; ta.addEventListener('input', function(){ st.note = ta.value; persist(); }); }
    box.querySelectorAll('button[data-v]').forEach(function(btn){
      var v = btn.getAttribute('data-v');
      btn.setAttribute('aria-pressed', st.vote === v ? 'true' : 'false');
      btn.addEventListener('click', function(){
        st.vote = st.vote === v ? '' : v;
        box.querySelectorAll('button[data-v]').forEach(function(b){ b.setAttribute('aria-pressed', st.vote === b.getAttribute('data-v') ? 'true' : 'false'); });
        persist();
      });
    });
  });
  function collect(){
    var out = {format: 'inspiration-daily-feedback/1', page: meta.page, date: meta.date,
               saved_at: new Date().toISOString(), items: [], brainstorm: null, general: ''};
    meta.items.forEach(function(it){
      var st = state['item-' + it.n] || {};
      if (st.vote || (st.note || '').trim()) out.items.push(Object.assign({}, it, {vote: st.vote || '', note: (st.note || '').trim()}));
    });
    var b = state.brainstorm || {};
    if ((b.note || '').trim()) out.brainstorm = {title: meta.brainstorm, note: b.note.trim()};
    var p = state.pulse || {};
    if (meta.pulse && (p.vote || (p.note || '').trim()))
      out.pulse = Object.assign({}, meta.pulse, {vote: p.vote || '', note: (p.note || '').trim()});
    out.general = ((state.general || {}).note || '').trim();
    return out;
  }
  function save(){
    var out = collect();
    var blob = new Blob([JSON.stringify(out, null, 1)], {type: 'application/json'});
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = '灵感日报反馈-' + meta.page + '.json';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function(){ URL.revokeObjectURL(a.href); }, 2000);
    markSaved();
  }
  document.querySelectorAll('button.save').forEach(function(b){ b.addEventListener('click', save); });
  window.addEventListener('beforeunload', function(e){ if (dirty && !auto) { e.preventDefault(); e.returnValue = ''; } });
  window.addEventListener('pagehide', function(){ if (dirty) { clearTimeout(timer); send(); } });
  show();
  if (dirty || (count() && !saved)) send(); else if (meta.endpoint && window.fetch) fetch(meta.endpoint).then(function(r){ if (r.ok) { auto = true; show(); } }).catch(function(){});
})();
"""


def feedback_html(picks, page, portable=False):
    meta = {"page": page, "date": picks["date"],
            "brainstorm": (picks.get("brainstorm") or {}).get("title", ""),
            "items": [{"n": i, "title": it["title"], "url": it["url"], "tier": it["tier"],
                       "domain": it["domain"]} for i, it in enumerate(picks["items"], 1)]}
    if picks.get("pulse"):
        meta["pulse"] = {"topic": picks["pulse"].get("topic", ""), "label": picks["pulse"].get("label", "")}
    try:  # 本机有反馈服务（feedback_server.py 生成过口令）才让页面自动发
        import feedback_server as fs
        if not portable and os.path.exists(fs.TOKEN_FILE):
            meta["endpoint"] = f"http://127.0.0.1:{fs.PORT}/feedback"
            meta["token"] = read(fs.TOKEN_FILE).strip()
    except (ImportError, OSError):
        pass
    data = json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")
    return f"""<div class="general">
  <h2>明天想换个方向吗？</h2>
  <p>只记录主动点选和留言。连上本机服务后自动保存。若出现「保存反馈」，点一次下载，下期会读取。</p>
  <div class="fb" data-key="general" style="margin-left:0;border-top:0;padding-top:0">
    <textarea class="note" rows="3" placeholder="整体反馈（可选）"></textarea>
  </div>
  <div class="row"><button type="button" class="save">保存反馈</button><span class="status"></span></div>
</div>
<div class="savebar" role="status"><span></span><button type="button" class="save">保存反馈</button></div>
<script type="application/json" id="fb-meta">{data}</script>
<script>{FEEDBACK_JS}</script>"""


def page_label(page):
    """2026-10-28 → 10月28日；2026-10-28-加餐2 → 10月28日 加餐2。"""
    x = dt.date.fromisoformat(page[:10])
    return f"{x.month}月{x.day}日" + (" " + page[11:] if len(page) > 10 else "")


def verify_writer(profile, picks):
    """Optional local editorial preference. This validates attribution, not identity."""
    rule = re.search(r'(?m)^- 正文作者[：:][ \t]*(.+)$', profile)
    if not rule:
        return
    allowed = {name.strip().casefold() for name in re.split('[,，、]', rule[1]) if name.strip()}
    receipt = picks.get('editor') or {}
    if not isinstance(receipt, dict):
        raise ValueError('正文作者记录不完整')
    target = str(receipt.get('target') or '').casefold()
    model = str(receipt.get('model') or '').casefold()
    if not target or not any(key in allowed for key in (target, target + '/' + model)):
        raise ValueError('正文作者与兴趣档案不符，请由指定作者完成后再发布。内部选题不能代替正文。')


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file')
    parser.add_argument('--home', default=ROOT)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--preview', metavar='FILE')
    args = parser.parse_args()
    picks = load(args.file)
    root = Path(args.home).expanduser().resolve()
    data, archive = root / '.data', root / '往期'
    day = dt.date.fromisoformat(picks['date'])
    if picks.get('kind') == 'plan':
        raise ValueError('这是内部选题，需要由正文作者写成日报')
    if picks.get('kind', 'daily') not in ('daily', 'extra') or not isinstance(picks.get('items'), list):
        raise ValueError('kind 需为 daily / extra，items 需为数组')
    daily = picks.get('kind', 'daily') == 'daily'
    if day.isoformat() != picks['date']:
        raise ValueError('日期须为 YYYY-MM-DD')
    edition = picks.get('version') == 2
    profile = read(root / '兴趣档案.md', '')
    verify_writer(profile, picks)
    page = str(day)
    if daily and edition:
        page = daily_page(data, page)
    elif daily and '日报模式：探索版' in profile and not (args.dry_run or args.preview):
        raise ValueError('当前档案启用探索版，日报需要 version=2。旧日报可用 --preview 查看')
    elif not daily:
        page = picks.get('page')
        if not page:
            n = 1
            while (archive / f"{day}-加餐{'' if n == 1 else n}.html").exists():
                n += 1
            page = f"{day}-加餐{'' if n == 1 else n}"
        if not re.fullmatch(str(day) + r'-加餐\d*', page):
            raise ValueError('加餐页名无效')
    seen = load(data / 'seen.json', {})
    hist = History(data, day, page, profile, seen)
    errs, warns = validate(picks, seen, page, hist)
    if not edition and not (data / ('picks-' + page + '.json')).exists():
        for it in picks['items']:
            old = hist.duplicate(it)
            if old:
                errs.append(f"项目已在 {old} 出现：{it.get('title')}")
    for w in warns:
        print(f"⚠ {w}")
    if errs:
        raise ValueError('\n✗ '.join(errs))

    cand = data / f"candidates-{day}{'' if daily else '-extra'}.json"
    counts_by_source.update(load(cand, {}).get("counts", {}))
    items = picks['items']
    counts = tuple(sum(it['tier'] == t for it in items) for t in (1, 2, 3))
    pages = sorted((p.stem for p in archive.glob('*.html')
                    if re.fullmatch(r'\d{4}-\d{2}-\d{2}(-加餐\d*|-探索)?', p.stem) and p.stem != page),
                   reverse=True)[:14]
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(prefix='', portable=False):
        past = [] if portable else [(page_label(p), prefix + p + '.html') for p in pages]
        if edition:
            return studio.page(picks, page, past, hist, prefix, portable,
                               pulse_html(picks.get('pulse')), feedback_html(picks, page, portable))
        result = render(picks, counts, past, now, page)
        if portable:
            result = result.replace(feedback_html(picks, page), feedback_html(picks, page, True))
        return result

    if args.preview:
        dest = Path(args.preview).resolve()
        if dest == root / '最新日报.html' or data in dest.parents or archive in dest.parents:
            raise ValueError('预览不能覆盖正式页面或存档')
        save(dest, build(portable=True))
        print('离线预览：', dest)
        return
    out = archive / (page + '.html')
    latest = root / '最新日报.html'
    html_page = build()
    html_latest = build('往期/') if daily else None
    if args.dry_run:
        print('已通过，未写入：', page)
        return
    if not daily:
        picks['page'] = page
    for it in items:
        seen[norm_url(it['url'])] = {k: it[k] for k in ('title', 'tier', 'domain', 'project', 'aliases') if k in it}
        seen[norm_url(it['url'])].update(date=str(day), page=page)
    save(out, html_page)
    dump(data / ('picks-' + page + '.json'), picks)
    dump(data / 'seen.json', seen)
    if daily:
        save(latest, html_latest)
        print('页面：', latest)
    print('存档：', out)
    print('页名：', page)
    print('已推过清单：', len(seen), '条')


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, AttributeError, ValueError, TypeError) as e:
        sys.exit(f'✗ {e}')
