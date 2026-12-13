"""Local history, project identities and editorial cooldowns. Python 3.9+."""
import datetime as dt
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

TRACKING = {'fbclid', 'gclid', 'mc_eid', 'mc_cid', 'ref_src'}
GENERIC = set('github gitlab index default project projects home readme demo docs tools app '
              'website blog news dashboard editor studio open source static model api '
              'main examples public unknown about releases research archive'.split())
REPO_HOSTS = {'github.com', 'gitlab.com', 'codeberg.org'}
COMMON = {'youtube.com', 'youtu.be', 'news.ycombinator.com', 'producthunt.com',
          'huggingface.co', 'reddit.com', 'medium.com', 'hackaday.com', 'arxiv.org'}
# Optional user-defined groups in the profile extend these illustrative synonyms.
FAMILIES = (
    'ai编程助手|编程agent|ai coding assistant|coding agent|ai编程代理',
    '电路模拟|电路仿真|circuit simulation|circuit simulator|电路模拟器',
    '软件无线电|software defined radio|sdr',
    '远程桌面|远程控制桌面|remote desktop',
    '间隔重复|间隔复习|spaced repetition',
    '误差扩散|error diffusion|floyd steinberg',
    '反例缩减|反例收缩|counterexample shrinking|shrinking',
    '有序抖动|有序抖色|ordered dithering|bayer dithering',
    '地理配准|地图配准|georeferencing',
    '等待时间悖论|等车悖论|检查悖论|inspection paradox|waiting time paradox',
)


def read(path, default=None):
    try:
        return Path(path).read_text(encoding='utf-8')
    except FileNotFoundError:
        return default


def load(path, default=None):
    data = read(path)
    return default if data is None else json.loads(data)


def save(path, text):
    """Never leave a half-written history, archive or HTML page."""
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, encoding='utf8', delete=False) as tmp:
        tmp.write(text)
    os.replace(tmp.name, path)


def dump(path, data):
    save(path, json.dumps(data, indent=1, ensure_ascii=False) + '\n')


def slug(s):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', str(s or '')).casefold())


def norm_url(url):
    """Canonical project URL. Preserve identifiers in query strings, e.g. HN."""
    if not isinstance(url, str) or re.search(r'[\s\\\x00-\x1f]', url):
        return ''
    try:
        p = urlsplit(url)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            return ''
        host = p.hostname.removeprefix('www.')
        if p.port and p.port not in (80, 443):
            host += ':' + str(p.port)
    except ValueError:
        return ''
    path = p.path.rstrip('/')
    query = sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                   if k.lower() not in TRACKING and not k.lower().startswith('utm_'))
    if host in REPO_HOSTS:
        parts = path.strip('/').split('/')
        if len(parts) >= 2 and parts[0] not in ('orgs', 'topics', 'search', 'users'):
            if host == 'github.com':
                parts = parts[:2]
            path = '/' + '/'.join(parts).lower().removesuffix('.git')
            query = []
    if host == 'huggingface.co':
        parts = path.strip('/').split('/')
        depth = 3 if parts[0] in ('spaces', 'datasets') else 2
        path = '/' + '/'.join(parts[:depth])
        query = []
    return 'https://' + host + path + (('?' + urlencode(query)) if query else '')


def identities(it):
    """Join explicit aliases, distinctive product names, site roots and repo slugs."""
    keys = set()
    url = norm_url(it.get('url'))
    if not url:
        return keys
    keys.add('url:' + url)
    # A repository backing a web demo is the same project. Articles may share a proof.
    proof = norm_url(it.get('proof'))
    if proof and urlsplit(proof).hostname in REPO_HOSTS:
        keys.add('url:' + proof)
    p = urlsplit(url)
    host, path = p.hostname, p.path.strip('/').split('/')
    names = []
    if host in REPO_HOSTS or host == 'huggingface.co' or host.endswith('.github.io'):
        names.append(path[-1] or host.split('.')[0])
    elif host == 'producthunt.com' and path[0] in ('products', 'posts'):
        names.append(path[-1])
    elif host not in COMMON and not p.path and not p.query:
        names.append(host.split('.')[0])
    for key in ['project', 'title']:
        label = str(it.get(key) or '')
        name = re.split(r'[:：|（(]|\s+[–—-]\s+', label)[0].split('/')[-1].strip()
        if re.fullmatch(r'[a-zA-Z0-9._ +\-]{4,38}', name):
            names.append(name)
    names.extend(it.get('aliases') if isinstance(it.get('aliases'), list) else [])
    for name in names:
        k = slug(name)
        if len(k) >= 5 and k not in GENERIC and not k.isnumeric():
            keys.add('name:' + k)
    return keys


def settings(profile):
    groups = list(FAMILIES)
    anchors = []
    for line in profile.splitlines():
        if line.startswith('- 同类归并：'):
            groups.append(line.split('：', 1)[1])
        if line.startswith('- 少牵强关联：'):
            anchors.extend(s.strip() for s in re.split('[,，、]', line.split('：', 1)[1]) if s.strip())
    synonyms = {}
    for line in groups:
        terms = [slug(x) for x in line.split('|') if slug(x)]
        if terms:
            key = next((synonyms[x] for x in terms if x in synonyms), terms[0])
            synonyms.update(dict.fromkeys(terms, key))
    return synonyms, anchors


def shingles(text):
    cleaned = slug(text)
    return {cleaned[i:i+2] for i in range(len(cleaned)-1)}


def too_close(a, b):
    # Dice overlap catches lightly reworded paragraphs without an embedding service.
    return min(len(a),len(b)) >= 12 and 2*len(a & b) >= .72*(len(a)+len(b))


def newest_feedback(data):
    """Only the newest complete snapshot for each page counts, including withdrawals."""
    latest = {}
    for path in sorted((Path(data) / 'feedback').glob('*.json')):
        try:
            f = load(path)
            if not isinstance(f, dict) or f.get('format') != 'inspiration-daily-feedback/1':
                continue
            page = f['page']
            if str(f.get('saved_at', '')) >= str(latest.get(page, {}).get('saved_at', '')):
                latest[page] = f
        except (KeyError, ValueError, TypeError):
            continue
    return latest


def daily_page(data, day):
    # A migrated issue must not replace the original or inherit its feedback.
    old = load(Path(data) / ('picks-' + day + '.json'), {})
    return day + '-探索' if old and old.get('version') != 2 else day


class History:
    def __init__(self, data, today, page='', profile='', seen=None):
        self.data = Path(data)
        self.today = today
        self.syn, self.anchors = settings(profile)
        self.anchor_words = {a:self.variants(a) for a in self.anchors}
        self.recent_text = []
        self.keys, self.cool, self.prior = {}, {}, []
        self.recent, self.saved, self.signals, self.pulses = [], [], [], []
        self.topics, self.blocks = Counter(), set()
        self.hits = Counter()
        self.leads = []
        self.feedback = newest_feedback(data)
        for path in sorted(self.data.glob('picks-*.json'), reverse=True):
            label = path.stem[6:]
            if label == page:
                continue
            d = load(path)
            age = (today - dt.date.fromisoformat(d['date'])).days
            if age < 0:
                continue
            pulse = d.get('pulse') or {}
            if age <= 14 and pulse.get('topic'):
                self.pulses.append((d['date'], pulse['topic']))
            items = d.get('items') or []
            if items and d.get('version') == 2 and d.get('kind') != 'extra':
                self.leads.append((label, (items[0].get('lab') or {}).get('kind')))
            votes = self.feedback.get(label, {})
            by_url = {norm_url(i.get('url')): i for i in votes.get('items', []) if isinstance(i, dict)}
            for i, it in enumerate(items, 1):
                self.record(it, label, age)
                if age <= 14:
                    self.recent.append((label, it))
                    self.recent_text.append((label, shingles(it.get('inspiration'))))
                if it.get('terms'):
                    self.prior.append((label, i, it))
                vote = by_url.get(norm_url(it.get('url')), {}).get('vote')
                if vote:
                    self.react(label, i, it, votes, vote, age)
            if (votes.get('pulse') or {}).get('vote') == 'dislike' and pulse.get('topic'):
                self.blocks.add(self.key(pulse['topic']))
        if seen is None:
            seen = load(self.data / 'seen.json', {})
        for url, it in seen.items():
            label = it.get('page', it.get('date'))
            if label != page and it.get('date', '') <= today.isoformat():
                for k in identities(dict(it, url=url)):
                    self.keys.setdefault(k, label)
        for path in sorted(self.data.glob('candidates-????-??-??.json'))[-15:]:
            if path.stem[11:] >= today.isoformat():
                continue
            try:
                self.hits.update(set(norm_url(i['url']) for i in load(path)['candidates']))
            except (ValueError, KeyError, TypeError):
                pass

    def key(self, s):
        k = slug(s)
        return self.syn.get(k, k)

    def variants(self, anchor):
        return {slug(anchor)} | {k for k, v in self.syn.items() if v == self.key(anchor)}

    def concepts(self, it):
        terms = [it.get('concept')]
        entries = it.get('terms')
        if isinstance(entries, list) and entries and isinstance(entries[0], dict):
            terms += [entries[0].get('zh'), entries[0].get('en')]
        return {self.key(t) for t in terms if t}

    def mark(self, kind, name, period, age, label):
        key = (kind, self.key(name))
        left = period - age
        if key[1] and left >= 0 and left >= self.cool.get(key, (-1, ''))[0]:
            self.cool[key] = (left, label)

    def record(self, it, label, age):
        for k in identities(it):
            self.keys.setdefault(k, label)
        for name in self.concepts(it):
            self.mark('原理', name, 60, age, label)
        for t in it.get('terms', [])[1:]:
            for term in (t['zh'], t['en']):
                self.mark('原理', term, 30, age, label)
        # Bridge older issues which have only a domain and free text.
        domain = self.key(it.get('domain'))
        self.mark('领域', domain, 7, age, label)
        self.mark('原理', domain, 14, age, label)
        self.mark('用途', it.get('use'), 14, age, label)
        if age <= 14:
            overview = slug(' '.join(it.get(k, '') for k in ('title', 'domain', 'what')))
            for word in self.syn:
                if len(word) >= 3 and word in overview:
                    self.mark('原理', word, 14, age, label)
            for anchor in self.anchors:
                if any(k in slug(it.get('inspiration')) for k in self.anchor_words[anchor]):
                    self.mark('关联', anchor, 7, age, label)

    def react(self, label, i, it, votes, vote, age):
        try:
            age = max(0, (self.today - dt.date.fromisoformat(votes['saved_at'][:10])).days)
        except (KeyError, TypeError, ValueError):
            pass
        if vote in ('like', 'try', 'tried') and age <= 14:
            for topic in it.get('follow', []):
                self.topics[topic] += 2 if vote != 'like' else 1
        if vote == 'try':
            self.saved.append((label, i, it))
        if vote in ('repeat', 'dislike', 'known'):
            period = {'dislike': 36500, 'repeat': 30, 'known': 180}[vote]
            if vote != 'known':
                self.mark('领域', it.get('domain'), period, age, label)
                self.mark('用途', it.get('use'), period, age, label)
                if age <= period:
                    self.blocks.update(self.key(t) for t in it.get('follow', []))
            for name in self.concepts(it):
                self.mark('原理', name, period, age, label)
        if age <= 14:
            self.signals.append([label, vote, it.get('concept') or it.get('domain'), it.get('use')])

    def duplicate(self, it):
        return next((self.keys[k] for k in sorted(identities(it)) if k in self.keys), None)

    def conflicts(self, it):
        checks = [('原理', t) for t in self.concepts(it)]
        checks += [('领域', it.get('domain')), ('用途', it.get('use'))]
        prose = slug(' '.join(str(it.get(k, '')) for k in ('title', 'what', 'inspiration', 'action')))
        checks += [('关联', x) for x in self.anchors if any(k in prose for k in self.anchor_words[x])]
        for kind, term in checks:
            match = self.cool.get((kind, self.key(term)))
            if match:
                yield f'{kind}「{term}」和 {match[1]} 重复'
        words = shingles(it.get('inspiration'))
        for day, old in self.recent_text:
            if too_close(words, old):
                yield f'建议与 {day} 的表达高度相似，请换一个实际用途'
                break
        if self.key(it.get('domain')) in self.blocks:
            yield '命中用户已屏蔽的方向'

    def brief(self):
        return {
            '最近两期主互动': self.leads[:2],
            '冷却中': {kind: sorted(k for group, k in self.cool if group == kind)
                     for kind in ('原理', '用途', '领域', '关联')},
            '反馈': self.signals[:16], '屏蔽搜索词': sorted(self.blocks),
            '可探索相邻词': [x for x, _ in self.topics.most_common() if self.key(x) not in self.blocks],
            '近期灵感摘录': [[d, i['title'][:36], i['inspiration'][:56]] for d, i in self.recent[:24]],
        }


def strings(d, keys):
    return isinstance(d, dict) and all(isinstance(d.get(k), str) and d[k].strip() for k in keys.split())


def lab_problem(lab):
    """The editor supplies data only. No expressions, raw HTML or generated JS."""
    if not strings(lab, 'kind instruction'):
        return '需要互动类型 kind 和操作说明 instruction'
    k = lab['kind']
    if k in ('dither', 'wait'):
        return ''
    if k == 'sweep':
        rows = lab.get('rows')
        if (not strings(lab, 'axis metric basis') or not isinstance(rows, list)
                or not 3 <= len(rows) <= 30 or not all(
                    strings(r, 'label note') and type(r.get('value')) in (int, float)
                    and 0 <= r['value'] < 1e15 for r in rows)):
            return 'sweep 需 axis、metric、basis 和 3–30 个带 label、非负 value、note 的 rows'
        return ''
    if k == 'choice':
        options = lab.get('options')
        if (not isinstance(options, list) or not 2 <= len(options) <= 5
                or not all(strings(o, 'label result') for o in options)
                or len({o['label'] for o in options}) != len(options)):
            return 'choice 需 2–5 个不同的 label、result 选项'
        return ''
    steps = lab.get('steps')
    if k not in ('prune', 'order', 'budget'):
        return '未知互动类型'
    if (not isinstance(steps, list) or not 3 <= len(steps) <= 8
            or not all(isinstance(x, str) and x.strip() for x in steps)
            or len(set(steps)) != len(steps) or not strings(lab, 'result')):
        return '需 3–8 个不同步骤 steps 和解释 result'
    if k == 'prune':
        keep = lab.get('keep')
        if (not isinstance(keep, list) or not keep or
                not all(type(i) == int and 1 <= i <= len(steps) for i in keep)
                or not len(set(keep)) == len(keep) < len(steps)):
            return 'prune 需指定必须保留的步骤编号 keep（从 1 起）并有冗余步骤'
    if k == 'budget':
        costs, cap = lab.get('costs'), lab.get('cap')
        if (not isinstance(costs, list) or len(costs) != len(steps)
                or not strings(lab, 'unit basis') or type(cap) != int or cap <= 0
                or not all(type(x) == int and 0 < x <= cap for x in costs) or sum(costs) <= cap):
            return 'budget 需 unit、basis、正整数 costs 和不足以全选的上限 cap'
    return ''


def validate_edition(picks, hist):
    errors = []
    items = picks.get('items') or []
    daily = picks.get('kind', 'daily') == 'daily'
    if not daily and not 1 <= len(items) <= 20:
        errors.append('加餐可选 1–20 项')
    if daily and (not 1 <= len(items) <= 3 or (len(items) < 3 and not strings(picks, 'shortfall'))):
        errors.append('探索版每天 3 个项目，缺少好材料时可少选并写明 shortfall')
    if not items:
        return errors
    if daily and not any(it.get('tier') == 3 for it in items) and (len(items) >= 3 or not picks.get('shortfall')):
        errors.append('给陌生领域至少留一个位置')
    if daily and sum(it.get('tier') == 1 for it in items) > 1:
        errors.append('直接关联项最多一条')
    keys, concepts, uses, domains, hosts = set(), set(), set(), set(), set()
    fresh = False
    topics = set()
    suggestions = []
    for n, it in enumerate(items, 1):
        pre = f'第 {n} 条：'
        if not strings(it, 'project title domain source what inspiration action limit heat use concept'):
            errors.append(pre + '缺项目、标题、领域、来源、介绍、启发、行动、边界、时间依据、用途或原理')
        follow = it.get('follow')
        if (not isinstance(follow, list) or not 1 <= len(follow) <= 3 or
                not all(isinstance(x, str) and re.fullmatch('[a-z0-9][a-z0-9-]{1,48}', x) for x in follow)):
            errors.append(pre + 'follow 填 1–3 个可延伸的英文 topic')
        for field in ('url', 'proof'):
            if not norm_url(it.get(field)):
                errors.append(pre + '无效来源 ' + field)
        host = urlsplit(norm_url(it.get('url'))).hostname
        if host:
            hosts.add(host)
        try:
            age = (hist.today - dt.date.fromisoformat(it.get('event', ''))).days
            if age < 0 or age > 365:
                errors.append(pre + '需有近一年的发布、制作或活跃证据')
            fresh |= 0 <= age <= 45
        except (ValueError, TypeError):
            errors.append(pre + 'event 需为实际发布或活跃日期 YYYY-MM-DD')
        dup = hist.duplicate(it)
        if dup:
            errors.append(pre + '项目已在 ' + str(dup) + ' 出现')
        if daily:
            errors.extend(pre + msg for msg in hist.conflicts(it))
        parts = shingles(it.get('inspiration'))
        if any(too_close(parts, prev) for prev in suggestions):
            errors.append(pre + '同一期的建议过于相似')
        suggestions.append(parts)
        for group, now, old in (
                ('项目', identities(it), keys), ('原理', hist.concepts(it), concepts),
                ('用途', {hist.key(it.get('use'))}, uses),
                ('领域', {hist.key(it.get('domain'))}, domains)):
            if now & old and (daily or group in ('项目', '原理')):
                errors.append(pre + '本期' + group + '重复')
            old.update(now)
        terms = it.get('terms')
        if not isinstance(terms, list) or not 1 <= len(terms) <= 8:
            errors.append(pre + '请提供 1–8 个可打开的词条 terms')
        else:
            for t in terms:
                if (not strings(t, 'zh en plain example pitfall prompt')
                        or not re.search('[a-zA-Z]', t['en']) or not re.search('[一-鿿]', t['zh'])
                        or not strings(t, 'hints') or len(t['prompt']) < 24 or (t['zh'] not in t['prompt'] and
                                                  t['en'].lower() not in t['prompt'].lower())
                        or (t.get('url') and not norm_url(t['url']))):
                    errors.append(pre + '词条需中英名、解释、例子、误区、口语检索词 hints 和含该词的具体 AI 要求，来源需有效')
                    break
                if slug(t['zh']) in topics:
                    errors.append(pre + '本期术语重复 ' + t['zh'])
                topics.add(slug(t['zh']))
        if n == 1 or 'lab' in it:
            problem = lab_problem(it.get('lab'))
            if problem:
                errors.append(pre + problem)
            elif daily and n == 1 and it['lab']['kind'] in [k for _, k in hist.leads[:2]]:
                errors.append(pre + '主互动与最近两期撞型，换一种玩法')
    if daily and not fresh:
        errors.append('至少一项需有近 45 天的更新或新发布证据')
    if daily and len(items) > 1 and len(hosts) < 2:
        errors.append('至少两个不同站点，直接链接原项目或演示页')
    pulse = picks.get('pulse') or {}
    if pulse and hist.key(pulse.get('topic')) in hist.blocks | {
            hist.key(topic) for date, topic in hist.pulses if date != picks['date']}:
        errors.append('风向话题重复或已屏蔽')
    return errors
