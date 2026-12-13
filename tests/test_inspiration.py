"""Offline, synthetic fixtures. No requests, desktop files or real feedback."""
import copy
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
import discovery as d
import editor
import fetch
import render

DAY = dt.date(2026, 6, 24)


def edition(day=DAY, offset=0):
    items = []
    for n in range(1, 4):
        s = str(n+offset)
        project = 'Example' + s
        url = 'https://sample' + s + '.invalid/demo'
        terms = [dict(zh='示例概念'+s, en='Technique '+s, plain='简单解释',
                      example='具体例子', pitfall='容易混淆', hints='日常用语',
                      prompt='请用示例概念'+s+'展示两个输入的差异，列明参数，并用具体数字验收结果。')]
        lab = dict(kind='choice', instruction='选一种', options=[
            dict(label='试验', result='改变条件'),dict(label='对照', result='保持条件')])
        items.append(dict(project=project, title='为什么'+s, tier=n, domain='方向'+s,
                          url=url, proof=url, source='示例', event=str(day), heat='发布',
                          concept='technique'+s, use='场景'+s, follow=['test-'+s],
                          what='项目'+s, background='背景', inspiration='想法'+s,
                          action='换一种用法', limit='限制', terms=terms, lab=lab))
    return dict(version=2, kind='daily', date=str(day), items=items)


class TestDaily(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.data = self.home / '.data'
        self.p = edition()
        self.it = self.p['items'][0]
        self.page = str(DAY)
        self.old = str(DAY-dt.timedelta(days=1))
        self.previous = edition(DAY-dt.timedelta(days=1),10)

    def history(self, profile=''):
        return d.History(self.data,DAY,self.page,profile)

    def previous_day(self):
        d.dump(self.data / ('picks-'+self.old+'.json'),self.previous)

    def script(self, *args, ok=True):
        draft = self.home / 'draft.json'
        d.dump(draft, self.p)
        cmd=[sys.executable, str(TOOLS/'render.py'), str(draft), '--home', str(self.home)] + list(args)
        r=subprocess.run(cmd,text=True,capture_output=True,env={**__import__('os').environ,'HOME':str(self.home)})
        self.assertEqual(r.returncode==0,ok,r.stdout+r.stderr)
        return r.stdout+r.stderr

    def validate(self):
        return '\n'.join(render.validate(self.p,{},self.page,self.history())[0])

    def test_url_identity(self):
        self.assertEqual(d.norm_url('http://www.GitHub.com/Foo/Bar.git/?x=1'),'https://github.com/foo/bar')
        self.assertEqual(d.norm_url('https://github.com/foo/BAR/tree/main#readme'),'https://github.com/foo/bar')
        for u in ['javascript:bad()', '//host', 'https://bad@host/', 'https://[', 'file:///foo']:
            self.assertFalse(d.norm_url(u))
        self.assertNotEqual(*(d.norm_url(f'https://news.ycombinator.com/item?id={n}') for n in [1,2]))
        self.assertEqual(d.norm_url('https://x.invalid/p?utm_source=a&key=1#word'),'https://x.invalid/p?key=1')

    def test_mirror_and_demo(self):
        a=d.identities({'url':'https://examplepaint.app'})
        self.assertTrue(a & d.identities({'url':'https://github.com/sample/Example-Paint'}))
        self.assertTrue(a & d.identities({'url':'https://huggingface.co/spaces/other/examplepaint'}))
        self.assertTrue(a & d.identities({'url':'https://new.invalid/','aliases':['Example Paint']}))
        self.assertTrue(d.identities(dict(url='https://x.invalid',proof='https://github.com/o/x')) &
                        d.identities(dict(url='https://github.com/o/x')))

    def test_old_history_anchor_and_synonyms(self):
        self.previous['items'][0].update(inspiration='搬进旧应用试试看',domain='软件无线电')
        self.previous_day()
        h=self.history('- 少牵强关联：旧应用\n- 同类归并：旧应用|前代产品')
        self.it.update(what='给前代产品再做一遍',concept='SDR')
        self.assertEqual(len(list(h.conflicts(self.it))),2)

    def test_cooldowns_and_format(self):
        self.previous_day()
        self.assertIn('撞型',self.validate())
        self.it['lab']=dict(kind='wait',instruction='改变间隔')
        self.assertFalse(self.validate())
        self.it.update(domain='方向11',use='场景12',concept='technique13')
        errors=self.validate()
        for msg in ['领域','原理','用途']:
            self.assertIn(msg,errors)
        later=d.History(self.data,DAY+dt.timedelta(days=61))
        self.assertFalse(list(later.conflicts(self.it)))
        self.assertTrue(later.duplicate(self.previous['items'][0]))

    def test_unrelated_yesterday_is_ok(self):
        self.previous_day()
        h=self.history()
        self.assertFalse(h.duplicate(self.it))
        self.assertEqual(h.duplicate(self.previous['items'][1]),self.old)

    def test_light_rewrite(self):
        self.previous['items'][0]['inspiration']='换个场景把所有重复操作删掉，再用一段短动画展示这个过程。'
        self.previous_day()
        self.it['inspiration']='换个方向把所有重复操作删掉，再用一段短动画展示这个过程。'
        self.assertIn('高度相似',self.validate())

    def test_active_reaction_and_withdrawal(self):
        self.previous_day()
        item=self.previous['items'][0]
        f=dict(format='inspiration-daily-feedback/1',page=self.old,saved_at=self.old+'T09:00:00Z',
               items=[dict(url=item['url'],vote='try')])
        d.dump(self.data/'feedback/a.json',f)
        h=self.history()
        self.assertEqual(len(h.saved),1)
        with patch.object(fetch,'QUERY_LOG',str(self.data/'query.json')):
            chosen=fetch.pick_queries({'far':['birding']}, DAY, history=h)
            self.assertEqual(chosen['feedback'],['test-11'])
        f.update(items=[],saved_at=self.old+'T10:00:00Z')
        d.dump(self.data/'feedback/b.json',f)
        self.assertFalse(self.history().topics)
        self.assertFalse(self.history().saved)

    def test_repeat_and_known(self):
        self.previous_day()
        a,b=self.previous['items'][:2]
        f=dict(format='inspiration-daily-feedback/1',page=self.old,saved_at=self.old+'T01:00:00Z',
               items=[dict(url=a['url'],vote='repeat'),dict(url=b['url'],vote='known')])
        d.dump(self.data/'feedback/a.json',f)
        later=d.History(self.data,DAY+dt.timedelta(days=24))
        self.assertTrue(list(later.conflicts(dict(use=a['use']))))
        self.assertFalse(list(later.conflicts(dict(use=b['use']))))
        much_later=d.History(self.data,DAY+dt.timedelta(days=115))
        self.assertTrue(list(much_later.conflicts(dict(concept=b['concept']))))

    def test_age_and_sources(self):
        self.assertFalse(self.validate())
        for n,it in enumerate(self.p['items']):
            it.update(event=str(DAY-dt.timedelta(days=50)), url=f'https://same.invalid/{n}',tier=1)
        for msg in ['45','两个不同站点','陌生领域','直接关联']:
            self.assertIn(msg,self.validate())

    def test_dont_publish_empty_or_legacy(self):
        d.save(self.home/'兴趣档案.md','- 日报模式：探索版')
        self.p.pop('version')
        self.assertIn('需要 version',self.script(ok=False))
        self.p.update(items=[],version=2)
        self.script(ok=False)
        self.assertFalse((self.home/'最新日报.html').exists())

    def test_dry_run_and_portable(self):
        self.script('--dry-run')
        self.assertFalse(self.data.exists())
        self.assertFalse((self.home/'往期').exists())
        path=self.home/'preview.html'
        token=self.home/'Library/Application Support/inspiration-daily/feedback-token'
        d.save(token,'sentinel')
        self.script('--preview',str(path))
        self.assertNotIn('sentinel',d.read(path))
        self.assertFalse(self.data.exists())
        self.script('--preview',str(self.home/'最新日报.html'),ok=False)

    def test_publication_preserves_legacy_and_reruns(self):
        d.dump(self.data/('picks-'+self.page+'.json'),{'date':self.page,'items':[]})
        old=self.home/'往期'/(self.page+'.html')
        d.save(old,'original')
        self.script()
        self.script()
        self.assertEqual(d.read(old),'original')
        self.assertEqual(len(d.load(self.data/'seen.json')),3)
        self.assertEqual(d.read(self.home/'最新日报.html').count('class="piece '),3)
        self.assertTrue((self.home/'往期'/(self.page+'-探索.html')).exists())
        before=d.read(self.home/'最新日报.html')
        self.it['url']='javascript:alert(1)'
        self.script(ok=False)
        self.assertEqual(d.read(self.home/'最新日报.html'),before)

    def test_prior_glossary_and_link(self):
        self.previous_day()
        self.it['lab']=dict(kind='wait',instruction='改变间隔')
        self.script()
        out=d.read(self.home/'最新日报.html')
        self.assertIn('示例概念11',out)
        self.assertIn('data-term="0"',out)

    def test_archive_only_extra(self):
        self.p.update(kind='extra',items=[self.it])
        self.script()
        self.assertFalse((self.home/'最新日报.html').exists())
        self.assertIn('灵感加餐',d.read(self.home/'往期'/(self.page+'-加餐.html')))
        self.p.update(page='../bad')
        self.script(ok=False)

    def test_corrupt_seen_not_silently_reset(self):
        d.save(self.data/'seen.json','truncated')
        self.script(ok=False)
        self.assertEqual(d.read(self.data/'seen.json'),'truncated')

    def test_bad_terms_and_unsafe_links(self):
        for key in ['example','en','hints','plain','pitfall','prompt']:
            with self.subTest(key=key):
                t=self.it['terms'][0]
                v=t.pop(key)
                self.assertIn('词条',self.validate())
                t[key]=v
        t['url']='javascript:alert(1)'
        self.assertIn('词条',self.validate())

    def test_untrusted_text_is_data(self):
        payload='</script><script>unexpected()</script>'
        self.it.update(what=payload)
        self.it['terms'][0]['example']=payload
        self.script()
        self.assertNotIn(payload,d.read(self.home/'最新日报.html'))

    def test_lab_types(self):
        for lab in [dict(kind='sweep',axis='试',metric='量',basis='计算',
                         rows=[dict(label=str(i),value=i,note='说明') for i in range(3)]),
                    dict(kind='prune',steps=['甲','乙','丙'],keep=[2],result='对'),
                    dict(kind='order',steps=['甲','乙','丙'],result='对'),
                    dict(kind='budget',steps=['甲','乙','丙'],result='理由',unit='分',basis='估计',costs=[2,3,5],cap=6),
                    dict(kind='dither'),dict(kind='wait'), self.it['lab']]:
            self.assertFalse(d.lab_problem(dict(lab,instruction='试')))
        for lab in [dict(kind='script'),dict(kind='sweep',rows=[]),dict(kind='choice',options=[]),
                    dict(kind='prune',steps=['甲','乙','丙'],keep=[0,1],result='对')]:
            self.assertTrue(d.lab_problem(dict(lab,instruction='试')))

    def test_history_pool_and_diversity(self):
        self.previous_day()
        def source():
            return [dict(it,query='far:test') for it in (self.it,self.previous['items'][0],self.it)]
        pool,counts,reasons,short=fetch.ranked_pool([('demo',source)],self.history())
        self.assertEqual(len(pool),1)
        self.assertEqual(counts['demo'],'1/3')
        self.assertEqual(short,[1])

    def test_feeds_offline(self):
        xml="""<rss><channel><item><title>Test</title><link>https://test.invalid/</link>
        <pubDate>Tue, 23 Jun 2026 16:15:03 +0000</pubDate><description>hello</description></item>
        </channel></rss>"""
        with patch.object(fetch,'get',return_value=xml):
            self.assertEqual(len(fetch.field_notes('ESA',DAY)),1)
            self.assertFalse(fetch.field_notes('ESA',DAY+dt.timedelta(days=75)))

    def test_editor_receipt_and_source_integrity(self):
        brief=dict(date=str(DAY),candidates=[dict(i,facts='verified') for i in self.p['items']],private='secret')
        self.assertNotIn('secret',editor.packet(brief))
        row=dict(ok=True,model='test',target='test',answer=json.dumps(self.p))
        self.assertEqual(editor.answer(dict(answers=[row]),brief)['editor']['model'],'test')
        brief['candidates'][0]['project']='not available'
        with self.assertRaises(ValueError):
            editor.answer(dict(answers=[row]),brief)
        brief['interests']=['/Users/demo/private']
        with self.assertRaises(ValueError):
            editor.packet(brief)

    def test_select_without_copy(self):
        brief = dict(date=self.page, candidates=[dict(i,facts='verified') for i in self.p['items']])
        text = editor.packet(brief, True)
        self.assertIn('内部选题', text)
        self.assertNotIn('目标标题', text)
        self.assertNotIn('请用示例概念', text)
        pick = dict(index=2, concept='a', lab='order', evidence='b', check='c', risk='d',
                    url='https://unverified.invalid', title='unused', terms=['not allowed'])
        plan = dict(date=self.page, kind='plan', picks=[pick], items=['not allowed'])
        receipt = dict(target='checker', model='test', ok=True, answer=json.dumps(plan))
        result = editor.answer(dict(answers=[receipt]),brief,True)
        self.assertEqual(result['planner']['target'], 'checker')
        self.assertEqual(result['picks'][0]['url'], brief['candidates'][1]['url'])
        self.assertNotIn('title',result['picks'][0])
        self.assertNotIn('items',result)
        self.assertNotIn('editor',result)
        self.p=result
        self.assertIn('内部选题',self.script(ok=False))
        self.assertFalse((self.home/'最新日报.html').exists())

    def test_reject_unusable_plan(self):
        brief = dict(date=self.page, candidates=[self.it],last_labs=['wait'])
        pick = dict(index=1, concept='a', lab='order', evidence='b', check='c', risk='d')
        for entries in [[],[pick,pick],[dict(pick,index=True)],[dict(pick,index=2)],
                        [dict(pick,lab='wait')],[dict(pick,lab='none')],[dict(pick,risk='')]]:
            with self.assertRaises(ValueError):
                editor.parse_plan(dict(date=self.page,kind='plan',picks=entries),brief,{})

    def test_writer_preference_only_on_configured_profiles(self):
        self.script('--dry-run')
        (self.home/'兴趣档案.md').write_text('- 正文作者：writer-a，writer-b/model-b\n')
        for value in [None, 'string', {'target':'checker'}, {'target':'writer-b','model':'other'}]:
            self.p['editor']=value
            self.assertIn('正文作者',self.script('--dry-run',ok=False))
        self.p['editor']=dict(target='writer-a',mode='host')
        self.p['planner']=dict(target='checker')
        self.script('--dry-run')
        self.p['editor']=dict(target='writer-b',model='model-b')
        self.script()
        self.assertTrue((self.home/'最新日报.html').is_file())
        self.assertNotIn('writer-b',(self.home/'最新日报.html').read_text())

    def test_quoted_widget_label_does_not_open_glossary(self):
        self.it['lab']['instruction']='点「示例概念1」后看看示例概念2。'
        self.script()
        body=(self.home/'最新日报.html').read_text()
        self.assertIn('点「示例概念1」后看看<button class="word" data-term="1"',body)

    def test_vote_explanations_are_optional_and_escaped(self):
        self.script()
        self.assertNotIn('<details class="vote-info">',(self.home/'最新日报.html').read_text())
        labels = {k:'<b>提示</b>' for k in ['like','known','try','tried','repeat','dislike']}
        d.dump(self.data/'反馈说明.json',dict(labels,title='帮助',note='操作提示'))
        self.script()
        body=(self.home/'最新日报.html').read_text()
        self.assertEqual(body.count('<details class="vote-info">'),3)
        self.assertEqual(body.count('<dd>&lt;b&gt;提示&lt;/b&gt;</dd>'),18)
        self.assertNotIn('<b>提示</b>',body)

    def test_rotation(self):
        with patch.object(fetch,'QUERY_LOG',str(self.data/'log.json')):
            words={'close':['alpha','beta','gamma','delta','epsilon','zeta']}
            first=fetch.pick_queries(words,DAY)
            self.assertEqual(first,fetch.pick_queries(words,DAY))
            second=fetch.pick_queries(words,DAY+dt.timedelta(days=1))
            self.assertFalse(set(first['close']) & set(second['close']))


if __name__=='__main__':
    unittest.main()
