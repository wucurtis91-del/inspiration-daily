"""Offline reading and experiment view. Only bundled, reviewed code is executable."""
import datetime as dt
import html
import json
import re
from pathlib import Path
from discovery import norm_url, load, strings

HERE = Path(__file__).resolve().parent


def esc(value):
    return html.escape(str(value or ''))


def payload(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def link(url, text):
    if norm_url(url):
        return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(text)} ↗</a>'
    return esc(text)


def page(picks, label, past, hist, prefix, portable, pulse, feedback):
    masthead = '灵感加餐' if picks.get('kind') == 'extra' else '灵感日报'
    date = dt.date.fromisoformat(picks['date'])
    items = picks['items']
    glossary, ids = [], {}
    for it in items:
        for t in it['terms']:
            if t['zh'] not in ids:
                ids[t['zh']] = len(glossary)
                glossary.append(dict(t, project=it['project'], day=str(date), original=it['url']))
    today_count = len(glossary)
    if not portable:
        for day, _, it in hist.prior:
            for t in it.get('terms', []):
                if t['zh'] not in ids:
                    ids[t['zh']] = len(glossary)
                    glossary.append(dict(t, project=it['project'], day=day[:10], original=it['url']))
    for t in load(hist.data / '词库.json', []):
        if (strings(t, 'zh en project plain example pitfall prompt') and t['zh'] not in ids
                and (not t.get('url') or norm_url(t['url']))):
            ids[t['zh']] = len(glossary)
            glossary.append(dict(t, day='', original=''))
    # Current terms have priority over older, incidental substring matches.
    matcher = re.compile('|'.join(map(re.escape, sorted(list(ids)[:today_count], key=len, reverse=True))))

    def marked(value, instruction=False):
        parts, cursor = [], 0
        for m in matcher.finditer(value):
            # A quoted control name in an instruction points to a real widget.
            if instruction and m.start() > 0 and value[m.start()-1] == '「' and value[m.end():m.end()+1] == '」':
                continue
            parts.append(esc(value[cursor:m.start()]))
            parts.append(f'<button class="word" data-term="{ids[m[0]]}" aria-haspopup="dialog">{esc(m[0])}</button>')
            cursor = m.end()
        return ''.join(parts) + esc(value[cursor:])

    guide = load(hist.data / '反馈说明.json', {})
    guide = guide if isinstance(guide, dict) else {}

    def project(n, it):
        terms = ''.join(f'<button class="term" data-term="{ids[t["zh"]]}" aria-haspopup="dialog">'
                        f'{esc(t["zh"])} <span lang="en">{esc(t["en"])}</span></button>' for t in it['terms'])
        t = it['terms'][0]
        tag = {1: '熟悉的方向', 2: '相邻领域', 3: '跨界发现'}[it['tier']]
        lab = it.get('lab')
        demo = (f'<div class="lab {esc(lab["kind"])}" data-lab="{n-1}">'
                f'<p class="instruction">{marked(lab["instruction"], instruction=True)}</p>'
                '<div class="mount"></div></div>') if lab else ''
        votes = [('try','想试'),('tried','用上了'),('like','有意思'),('known','已掌握'),
                 ('repeat','太像了'),('dislike','这类别推了')]
        def vote_control(vote, title):
            hint = f' title="{esc(guide[vote])}"' if guide.get(vote) else ''
            return f'<button data-v="{vote}" aria-pressed="false"{hint}>{title}</button>'
        controls = ''.join(vote_control(*v) for v in votes)
        help_text = ''
        if guide.get('title') and all(guide.get(v) for v, _ in votes):
            descriptions = ''.join(f'<dt>{title}</dt><dd>{esc(guide[v])}</dd>' for v, title in votes)
            help_text = (f'<details class="vote-info"><summary>{esc(guide["title"])}</summary>'
                         f'<p>{esc(guide.get("note"))}</p><dl>{descriptions}</dl></details>')
        proof = link(it['proof'], '查看依据') if it['proof'] != it['url'] else ''
        headline = 'h1' if n == 1 else 'h2'
        background = f'<p>{marked(it["background"])}</p>' if it.get('background') else ''
        return f"""
<article id="piece-{n}" class="piece {'lead' if n==1 else ''} {'withLab' if lab else ''}">
 <div class="spread">
  <div class="intro">
    <div class="where">{esc(it['domain'])}<span>{tag}</span></div>
    <{headline}>{marked(it['title'])}</{headline}>
    <p class="what">{marked(it['what'])}</p>
    <div class="words" aria-label="打开术语解释">{terms}</div>
  </div>
  {demo}
  <div class="reading">
   {background}
   <p>{marked(it['inspiration'])}</p>
   <p class="edge">{marked(it['limit'])}</p>
   <div class="project">{link(it['url'], it['project'])}<span>{esc(it['heat'])}</span>{proof}</div>
  </div>
 </div>
 <div class="take">
   <div><b>换个用法</b> {marked(it['action'])}</div>
   <button class="prompt" data-term="{ids[t['zh']]}" data-focus="prompt" aria-haspopup="dialog">怎么跟 AI 说</button>
 </div>
 <div class="fb" data-key="item-{n}">
   <div class="btns">{controls}<button class="addnote" aria-expanded="false">写一句</button></div>
   <textarea hidden class="note" rows="2" aria-label="对{esc(it['project'])}的反馈" placeholder="这个点子让你想到了什么？"></textarea>
   {help_text}
 </div>
</article>"""

    def collection(day, i, it):
        if not re.fullmatch(r'[\w-]+', day):
            return ''
        return (f'<li><a href="{prefix}{esc(day)}.html#piece-{i}">{esc(it["title"])}</a>'
                f'<p>{esc(it.get("action") or it.get("inspiration"))}</p></li>')

    saved = '' if portable else ''.join(collection(*entry) for entry in hist.saved)
    sections = ''.join(project(i, item) for i, item in enumerate(items, 1))
    nav = ''.join(f'<a href="#piece-{i}">{esc(it["project"])}</a>' for i, it in enumerate(items, 1))
    archive = ''.join(f'<a href="{esc(href)}">{esc(title)}</a>' for title, href in past)
    brain = picks.get('brainstorm') or {}
    idea = (f'<details class="more"><summary>今日脑洞　{esc(brain["title"])}</summary>'
            f'<p>{marked(brain["body"])}</p><div class="fb" data-key="brainstorm">'
            '<textarea class="note" rows="2" placeholder="你的改法" aria-label="对脑洞的想法"></textarea>'
            '</div></details>') if brain.get('body') and brain.get('title') else ''
    trend = (f'<details class="more"><summary>30 天风向　{esc(picks["pulse"]["label"])}</summary>{pulse}</details>'
             if pulse else '')
    reason = (f'<p class="reason">{esc(picks.get("response"))}</p>' if picks.get('response') else '')
    reason += (f'<p class="reason">{esc(picks["shortfall"])}</p>' if picks.get('shortfall') else '')
    labs = [it.get('lab') for it in items]
    data = dict(glossary=glossary, labs=labs, current=today_count,
                projects=[{k: it[k] for k in ['project', 'action', 'title']} for it in items])
    logo = '''<svg width="34" height="34" viewBox="0 0 40 40" fill="none" aria-hidden="true">
    <path d="M3 25C3 11 11 4 24 3V12C17 13 13 18 12 25ZM16 37C29 36 37 28 37 15H28C27 22 23 26 16 28Z" fill="currentColor"/>
    <circle cx="20" cy="20" r="4" fill="currentColor"/></svg>'''
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{masthead} · {date.month} 月 {date.day} 日 · {esc(items[0]['title'])}</title>
<style>{(HERE/'studio.css').read_text(encoding='utf8')}</style></head><body>
<header><div class="mast"><div class="brand">{logo}{masthead}</div>
<time datetime="{date}">{date.month} 月 {date.day} 日　星期{'一二三四五六日'[date.weekday()]}</time>
<div class="tools"><button id="savedBtn">想试<span id="nSaved"></span></button>
<button id="indexBtn">查词 <span>{len(glossary)}</span></button></div></div>
<nav>{nav}<span>今天 {today_count} 个词，点词条看解释和 AI 用法</span></nav></header>
<noscript>互动与查词需要 JavaScript，项目原文链接仍可打开。</noscript>
<main>{reason}{sections}{idea}{trend}{feedback}</main>
<footer>{archive}<div>{date.year} 年 · 本地保存的{masthead}</div></footer>
<dialog id="shelf" aria-label="词库与想试清单">
<div class="rail"><button id="back">全部词条</button><button id="close" aria-label="关闭">关闭 ×</button></div>
<div class="pane" id="lookup"><h2>词库</h2>
<input type="search" id="search" placeholder="试试描述效果，比如「等我打完字再搜」" aria-label="查找词条">
<div id="examples" class="suggest"></div><div id="found"></div></div>
<div class="pane" id="entry" hidden></div>
<div class="pane" id="plans" hidden><h2>想试</h2><p>只收你主动留下的点子。</p>
<ul id="todayPlans"></ul><ul id="earlier">{saved}</ul>
<p id="emptyPlans">点项目下方的「想试」，就能在这里重新打开。</p></div></dialog>
<script type="application/json" id="studio-data">{payload(data)}</script>
<script>{(HERE/'studio.js').read_text(encoding='utf8')}</script></body></html>'''
