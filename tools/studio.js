(() => {
  'use strict';
  const data = JSON.parse(document.querySelector('#studio-data').textContent);
  const $ = s => document.querySelector(s);
  function tag(name, cls, value) {
    const e = document.createElement(name);
    if (cls) e.className = cls;
    if (value !== undefined) e.textContent = value;
    return e;
  }
  function button(title, fn, cls='') {
    const b = tag('button', cls, title);
    b.addEventListener('click', fn);
    return b;
  }
  function slider(label, min, max, value, fn, step=1) {
    const i = tag('input');
    Object.assign(i, {type:'range', min, max, step, value});
    i.setAttribute('aria-label', label);
    i.addEventListener('input', fn);
    return i;
  }
  function resultBox() {
    const el = tag('div','result');
    el.setAttribute('aria-live','polite');
    return el;
  }
  function press(b, on) { b.setAttribute('aria-pressed', String(on)); }
  const shelf = $('#shelf'), search = $('#search');
  function openPane(id) {
    for (const el of shelf.querySelectorAll('.pane')) el.hidden = el.id !== id;
    if (!shelf.open) shelf.showModal();
    $('#back').style.visibility = id === 'lookup' ? 'hidden' : 'visible';
    $('#close').focus({preventScroll:true});
    shelf.scrollTop = 0;
  }
  function source(parent, href, label) {
    if (!href || !/^https?:\/\//i.test(href)) return;
    const a = tag('a','',label+' ↗');
    a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer';
    parent.append(a);
  }
  async function copy(text, b, elem) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      const range = document.createRange();
      range.selectNodeContents(elem);
      const sel = window.getSelection();
      sel.removeAllRanges(); sel.addRange(range);
      try {
        if (!document.execCommand('copy')) throw new Error();
      } catch (_) {
        b.textContent = '已选中，按 ⌘C 或 Ctrl+C'; return;
      }
    }
    b.textContent = '已复制';
    setTimeout(() => b.textContent = '复制给 AI', 2000);
  }
  function showTerm(id, focusPrompt=false) {
    const t = data.glossary[id], e = $('#entry');
    const promptBox = tag('div','promptbox'), prompt = tag('p','',t.prompt);
    const copyBtn = button('复制给 AI', () => copy(t.prompt, copyBtn, prompt), 'copy');
    promptBox.append(tag('h3','','可以这样提要求'), prompt, copyBtn);
    const ref = tag('p','small',(t.day?t.day+'　':'')+t.project+'　·　本地讲解　');
    source(ref, t.url||t.original, t.url ? '进一步阅读' : '项目原文');
    e.replaceChildren(tag('h2','',t.zh), tag('p','english',t.en), tag('p','',t.plain),
      tag('h3','','举个例子'), tag('p','',t.example), tag('h3','','容易混淆的地方'),
      tag('p','',t.pitfall), promptBox, ref);
    openPane('entry');
    if (focusPrompt) {
      promptBox.scrollIntoView({block:'center'});
      copyBtn.focus({preventScroll:true});
    }
  }
  function listTerms() {
    const q = search.value.trim().toLowerCase(), found = $('#found');
    found.replaceChildren();
    const norm=s=>s.toLowerCase().normalize('NFKC').replace(/[^a-z0-9一-鿿]/g,'');
    const query=norm(q);
    const parts=Array.from({length:Math.max(0,query.length-1)},(_,i)=>query.slice(i,i+2));
    const ranked=data.glossary.map((t,i)=>{
      const name=norm(t.zh+' '+t.en), hints=norm(t.hints||'');
      const main=norm([t.plain,t.example,t.prompt,t.project,t.pitfall].join(' '));
      let score=0;
      if(query){
        if(name.includes(query)) score=120;
        else if(hints.includes(query)) score=105;
        else if(main.includes(query)) score=95;
        else if(parts.length>=2){
          const n=parts.filter(x=>hints.includes(x)||name.includes(x)||main.includes(x)).length;
          if(n>=Math.max(2,parts.length*.32)) score=80*n/parts.length;
        }
      }
      return {i,t,score};
    }).filter(x=>!query||x.score).sort((a,b)=>b.score-a.score);
    let last = '';
    $('#examples').hidden=!!query;
    ranked.forEach(({t,i}) => {
      const date = query ? '找到 '+ranked.length+' 个词' : i < data.current ? '今天' : t.day||t.project;
      if (date !== last) found.append(tag('h3','',date));
      const b = button(t.zh + '　' + t.en, () => showTerm(i));
      b.append(tag('small','',t.project+' · '+t.plain.slice(0,38)+(t.plain.length>38?'…':'')));
      found.append(b);
      last = date;
    });
    if (!found.childElementCount) found.append(tag('p','small','没有找到这个词，试试英文或关键词。'));
  }
  const examples=data.glossary.filter(t=>t.hints && !t.day);
  const tips=examples.length ? examples : data.glossary.filter(t=>t.hints);
  const groups=new Set();
  for (const t of tips) {
    if (groups.has(t.project)) continue;
    groups.add(t.project);
    const phrase=t.hints.trim().split(/\s+/)[0];
    $('#examples').append(button(phrase,()=>{search.value=phrase;listTerms();},'light'));
    if (groups.size>=4) break;
  }
  document.addEventListener('keydown',e=>{
    if(e.key==='/'&&!shelf.open&&!e.metaKey&&!e.ctrlKey&&!/INPUT|TEXTAREA/.test(e.target.tagName)){
      e.preventDefault(); search.value=''; lookup();
    }
  });
  function lookup() { openPane('lookup'); listTerms(); search.focus(); }
  $('#indexBtn').onclick = () => { search.value=''; lookup(); };
  $('#back').onclick = lookup;
  $('#close').onclick = () => shelf.close();
  shelf.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !e.isComposing) {
      e.preventDefault();
      shelf.close();
    }
  });
  shelf.addEventListener('click', e => {
    if (e.target === shelf && e.clientX < shelf.getBoundingClientRect().left) shelf.close();
  });
  search.addEventListener('input', listTerms);
  document.querySelectorAll('[data-term]').forEach(b => {
    b.onclick = () => showTerm(+b.dataset.term, b.dataset.focus === 'prompt');
  });
  document.querySelectorAll('.addnote').forEach(b => {
    const t = b.closest('.fb').querySelector('textarea');
    if (t.value) { t.hidden = false; b.setAttribute('aria-expanded','true'); }
    b.onclick = () => {
      t.hidden = !t.hidden; b.setAttribute('aria-expanded', String(!t.hidden));
      if (!t.hidden) t.focus();
    };
  });
  $('#savedBtn').onclick = () => openPane('plans');
  window.addEventListener('inspiration-state', e => {
    const ol = $('#todayPlans');
    ol.replaceChildren();
    data.projects.forEach((p,i) => {
      if (e.detail['item-'+(i+1)]?.vote !== 'try') return;
      const li = tag('li'), a = tag('a','',p.title);
      a.href = '#piece-'+(i+1); a.onclick = () => shelf.close();
      li.append(a, tag('p','',p.action)); ol.append(li);
    });
    const count = ol.childElementCount + $('#earlier').childElementCount;
    $('#nSaved').textContent = count ? ' '+count : '';
    $('#emptyPlans').hidden = !!count;
  });
  window.dispatchEvent(new Event('inspiration-read'));

  // An original landscape synthesized as a luminance field. No remote assets.
  function landscape(w,h) {
    const values = new Float32Array(w*h);
    let seed = 68413;
    function rand(){ seed = (Math.imul(1664525,seed)+1013904223)>>>0; return seed/4294967296; }
    const {sin,cos,hypot,exp,pow} = Math;
    const mountains = [[.57,.20,.35,.78],[.62,.12,.61,.59],[.67,.12,.09,.39],[.73,.11,.89,.21]];
    const ridge = mountains.map(([base,height,c],j) => Array.from({length:w},(_,i) => {
      const x=i/w;
      return base-height*exp(-((x-c)**2)*52)+.045*sin(11*x+2.3*j)
        +.018*sin(33*x+7*j)+.008*cos(81*x+2*j)+.004*sin(145*x)+.005*rand();
    }));
    const shore=x=>.824+.44*x+.078*Math.sin(x*5-1)+.02*Math.cos(x*31)+.009*Math.sin(x*85);
    for (let i=0;i<w;i++) {
      const x=i/w;
      for (let j=0;j<h;j++) {
        const y=j/h, d=hypot((x-.683)*w/h,y-.327);
        let v=.035+.78*pow(y,1.45)+.32*exp(-6*d);
        if(y<.46 && rand()<.0018) v=.92;
        if(d<.149) v=.985;
        for(let k=0;k<ridge.length;k++) if(y>ridge[k][i]){
          v=mountains[k][3]-.16+.85*(y-ridge[k][i])+.028*sin(x*20+y*15);
        }
        if(y>.735){
          const t=(y-.735)/.265;
          v=.57-.42*t+.09*sin(j*13)+.04*sin(45*x+j*2);
          if(Math.abs(x-.683+.052*sin(4*j)) < (.06+.07*rand())*(1-.45*t)) v=.92-.25*t;
          if(rand()<.12) v+=.23;
        }
        if (y>shore(x)) v=.025;
        values[j*w+i]=Math.min(1,Math.max(0,v));
      }
    }
    for (let n=0;n<75;n++){
      const x=Math.floor(rand()**1.8*w*.31), root=Math.round(shore(x/w)*h)+4;
      const size=Math.floor((.11+rand()*.27)*h*(1-x/(w*.33)));
      for (let y=0;y<size;y++) {
        const width=Math.floor(y*(.058+.075*((y%10)/10)+rand()*.05));
        for (let u=Math.max(0,x-width);u<=x+width;u++) values[(root-size+y)*w+u]=0;
      }
    }
    return values;
  }
  function dither(m) {
    const scene=tag('div','scene'), canvas=tag('canvas');
    const w=canvas.width=480,h=canvas.height=260, ctx=canvas.getContext('2d');
    canvas.setAttribute('role','img');
    canvas.setAttribute('aria-label','用同一片山湖月影比较灰阶、统一阈值与有序抖动');
    const base=landscape(w,h), frame=ctx.createImageData(w,h);
    const modes=tag('div','tabs'), tile=tag('div','tile'), top=tag('div','ctrl');
    const thresholds=[1,5,7,3];
    const panel=tag('div','panel'), info=tag('div','barrow'), ctrl=tag('div','ctrl');
    const value=tag('b'), ratio=tag('span'), beats=tag('div','beats'), pattern=tag('span');
    const bright=slider('样本亮度（八分之几）',0,8,4,paint);
    let mode=2, audio=null, clock=null, patternBits=[], starting=false;
    const labels=['灰阶','统一阈值','有序抖动'];
    labels.forEach((l,i)=>modes.append(button(l,()=>{mode=i;paint();})));
    for(let i=0;i<4;i++){ tile.append(tag('i')); beats.append(tag('i','beat')); }
    const play=button('听四拍',listen), exportBtn=button('存图',()=>{
      const a=tag('a'); a.download='山月-'+labels[mode]+'-'+bright.value+'.png';
      a.href=canvas.toDataURL('image/png'); a.click();
    });
    top.append(modes,exportBtn);scene.append(canvas,top,tile);
    info.append(value,ratio);ctrl.append(beats,pattern,play);
    panel.append(info,bright,ctrl); m.append(scene,panel);
    function paint(){
      const n=+bright.value;
      [...modes.children].forEach((b,i)=>press(b,i===mode));
      patternBits=thresholds.map(t=>+(n>t));
      for(let i=0;i<4;i++){
        beats.children[i].classList.toggle('on',!!patternBits[i]);
        tile.children[i].classList.toggle('on',mode===1?n>4:!!patternBits[i]);
        tile.children[i].style.background=mode===0?'rgb('+Array(3).fill(n*255/8).join(',')+')':'';
      }
      const amount=patternBits.reduce((a,b)=>a+b,0);
      value.textContent='灰块亮度　'+n+'/8';
      ratio.textContent=mode===0?'保留灰阶':'灰块白点　'+(mode===1?(n>4?4:0):amount)+'/4';
      pattern.textContent='点阵鼓谱　'+patternBits.join('');
      for(let j=0,k=0;j<h;j++) for(let i=0;i<w;i++,k++){
        const v=Math.max(0,Math.min(1,base[k]+(n-4)*.082));
        const l=mode===0?v:+(v>(mode===1?.5:thresholds[(j%2)*2+i%2]/8));
        const p=k*4; frame.data[p]=11+l*235;frame.data[p+1]=31+l*218;
        frame.data[p+2]=76+l*179;frame.data[p+3]=255;
      }
      ctx.putImageData(frame,0,0);
    }
    function stop(){
      clearInterval(clock);clock=null;
      [...beats.children].forEach(e=>e.classList.remove('active'));
      play.textContent='听四拍';
    }
    async function listen(){
      if(clock){stop();return;}
      if(starting) return;
      starting=true;
      try {
        audio ||= new (window.AudioContext||window.webkitAudioContext)();
        await audio.resume();
      }catch(_){ play.textContent='仅看节拍'; }
      starting=false;
      let step=0;
      play.textContent='停止';
      function tick(){
        if(step===4){stop();return;}
        [...beats.children].forEach((e,i)=>e.classList.toggle('active',i===step));
        if(patternBits[step] && audio){
          const t=audio.currentTime, osc=audio.createOscillator(), gain=audio.createGain();
          osc.frequency.setValueAtTime(188,t);osc.frequency.exponentialRampToValueAtTime(53,t+.12);
          gain.gain.setValueAtTime(.001,t);gain.gain.exponentialRampToValueAtTime(.18,t+.004);
          gain.gain.exponentialRampToValueAtTime(.0001,t+.21);
          osc.connect(gain);gain.connect(audio.destination);osc.start(t);osc.stop(t+.22);
        }
        step++;
      }
      tick();clock=setInterval(tick,405);
    }
    window.addEventListener('pagehide',stop);
    paint();
  }
  function wait(m) {
    const line=tag('div','track'), a=tag('div','segment'), b=tag('div','segment');
    line.append(a,b);
    const out=resultBox(), metric=tag('div','metric'), desc=tag('p');
    const row=tag('div','ctrl'), label=tag('b'), other=tag('b');
    const gap=slider('中间一班的发车时刻',1,19,2,update);
    const arrival=slider('你到站的时刻',.5,19.5,3,update,.5);
    const demo=tag('div','ctrl');
    demo.append(button('等间隔',()=>{gap.value=10;update();}),
      button('提前 8 分钟',()=>{gap.value=2;update();}));
    const show=button('揭晓全体平均',()=>{out.hidden=false;show.hidden=true;},'primary');
    row.append(label,demo);
    out.append(metric,desc); out.hidden=true;
    const person=tag('p');
    m.append(row,line,gap,tag('p','', '拖动你到站的时刻，看看谁会错过这班车。'),arrival,other,person,show,out);
    function update() {
      const x=+gap.value,y=20-x,t=+arrival.value;
      a.style.width=x*5+'%'; b.style.width=y*5+'%';
      a.textContent=x; b.textContent=y;
      label.textContent='发车　0、'+x+'、20 分';
      const now=(t<=x?x:20)-t, before=(t<=10?10:20)-t;
      other.textContent='第 '+t+' 分钟到站　等 '+now+' 分钟';
      person.textContent='均匀发车时你等 '+before+' 分钟。'+(before===now?'这次一样。':
        '这次'+(now>before?'多等了 ':'少等了 ')+Math.abs(now-before)+' 分钟。');
      person.style.marginBottom='12px';
      const mean=(x*x+y*y)/40;
      metric.textContent='平均等 '+Number(mean.toFixed(2))+' 分钟';
      desc.textContent='有 '+(x*5)+'% 的人落在第一段，平均等 '+x/2+' 分钟。其余 '+(y*5)+'% 平均等 '+y/2+' 分钟。'+
        (x===10?'两段均匀，平均等待最短。':'比均匀发车多等 '+Number(((mean/5-1)*100).toFixed(1))+'%。');
    }
    update();
  }
  function trace(m,lab) {
    const budget=lab.kind==='budget', active=lab.steps.map(()=>!budget);
    const group=tag('div','trace'), row=tag('div','ctrl'), line=tag('b');
    const message=resultBox();
    row.append(line,button('重置',()=>{active.fill(!budget); update();}));
    lab.steps.forEach((s,i)=>group.append(button((i+1)+'. '+s+(budget?'　'+lab.costs[i]+lab.unit:''),
      ()=>{active[i]=!active[i];update();})));
    m.append(row,group,message);
    if (budget) m.append(tag('p','',lab.basis));
    function update(){
      [...group.children].forEach((b,i)=>press(b,active[i]));
      const left=active.filter(Boolean).length;
      if(budget){
        const sum=lab.costs.reduce((a,c,i)=>a+(active[i]?c:0),0);
        line.textContent='已用 '+sum+' / '+lab.cap+' '+lab.unit;
        message.textContent=sum>lab.cap?'超出 '+(sum-lab.cap)+' '+lab.unit+'。试着换一种组合。':
          '还剩 '+(lab.cap-sum)+' '+lab.unit+'。'+(sum?lab.result:'');
      } else {
        const ok=lab.keep.every(n=>active[n-1]);
        line.textContent='保留 '+left+' / '+active.length+' 步';
        message.textContent=!ok?'现象消失了。点回必要步骤再试。':left===lab.keep.length?
          lab.result:'现象仍在。还可以删掉哪些步骤？';
      }
    }
    update();
  }
  function sweep(m,lab) {
    const out=resultBox(), bars=tag('div','bars'), metric=tag('b','metric'), note=tag('p');
    const max=Math.max(1,...lab.rows.map(r=>r.value));
    lab.rows.forEach(r=>{
      const bar=tag('i');
      bar.style.height=(r.value/max*100)+'%';bars.append(bar);
    });
    const range=slider(lab.axis,0,lab.rows.length-1,0,update);
    const title=tag('b');out.append(metric,note);
    m.append(title,bars,range,out,tag('p','',lab.basis));
    function update(){
      const n=+range.value,r=lab.rows[n];
      [...bars.children].forEach((b,i)=>b.classList.toggle('active',i===n));
      title.textContent=lab.axis+'　'+r.label;
      metric.textContent=lab.metric+'　'+r.value;note.textContent=r.note;
    }
    update();
  }
  function choice(m,lab) {
    const group=tag('div','options'), out=resultBox();
    out.hidden=true;
    lab.options.forEach(o=> {
      const b=button(o.label,()=>{
        [...group.children].forEach(e=>press(e,e===b));
        out.hidden=false;out.textContent=o.result;
      });
      group.append(b);
    });
    m.append(group,out);
  }
  function order(m,lab){
    const group=tag('div','sequence'),out=resultBox();
    const ids=lab.steps.map((_,i)=>i);
    ids.push(ids.shift());
    function draw(){
      group.replaceChildren();out.hidden=true;
      ids.forEach((id,i)=>{
        const row=tag('div','barrow'),buttons=tag('div','tabs');
        for(const d of [-1,1]){
          const b=button(d===-1?'上移':'下移',()=>{
            [ids[i],ids[i+d]]=[ids[i+d],ids[i]];
            draw(); group.children[i+d].querySelector('button:not(:disabled)').focus();
          });
          b.disabled=i+d<0||i+d>=ids.length; buttons.append(b);
        }
        row.append(tag('b','',lab.steps[id]),buttons);group.append(row);
      });
    }
    const check=button('核对顺序',()=>{
      const i=ids.findIndex((k,j)=>k!==j);
      out.textContent=i===-1?lab.result:'从第 '+(i+1)+' 步开始，再想想先后关系。';out.hidden=false;
    },'primary');
    m.append(group,check,out);draw();
  }
  const widgets={dither,wait,prune:trace,budget:trace,choice,sweep,order};
  document.querySelectorAll('[data-lab]').forEach(el=>{
    const lab=data.labs[+el.dataset.lab];
    widgets[lab.kind](el.querySelector('.mount'), lab);
  });
})();
