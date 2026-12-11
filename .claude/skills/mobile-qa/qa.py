"""Mobile visual QA for My Songbook.

Opens index.html from this project in Chrome (Playwright, installed Chrome channel) with touch
emulation and deviceScaleFactor 3 at three phone sizes, fills it with made-up demo data
(no GitHub, nothing is written anywhere), walks through the main screens and modals, runs DOM
checks and saves screenshots plus one contact sheet per size.

Usage (from the project folder):
    python .claude/skills/mobile-qa/qa.py [--out DIR] [--only home,list,...] [--sizes 360x800,...]

Output: DIR/report.json, DIR/<size>/<screen>.png, DIR/sheet-<size>.png  (default DIR: .qa-out)
"""
import argparse, base64, functools, http.server, json, os, socket, sys, threading

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
SIZES = [(360, 800, 'android-small'), (390, 844, 'iphone'), (440, 956, 'iphone-pro-max')]
# safe areas in portrait (top, bottom): emulated in Chrome (CDP Emulation.setSafeAreaInsetsOverride), so env(safe-area-inset-*) is real
SAFE = {'android-small': (0, 0), 'iphone': (47, 34), 'iphone-pro-max': (62, 34)}


def serve():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    h = functools.partial(Quiet, directory=ROOT)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{port}/index.html'


# made-up demo library: titles/artists invented, "lyrics" are placeholders
SEED = r"""
(()=>{
  const L=t=>parseText(t).lines;
  const mk=(title,artist,key,body)=>({id:uid(),title,artist,key,genres:[],rhythm:'',timeSig:'',notes:'',lines:body?L(body):[],fav:false,createdAt:now(),updatedAt:now()});
  const songs=[
    mk('Δοκιμαστικό τραγούδι με πολύ μεγάλο τίτλο που δεν χωράει σε μία γραμμή','Καλλιτέχνης Με Πολύ Μακρύ Ονοματεπώνυμο','Am','[Ρεφρέν]\nAm        Dm\nλα λα λα λα λα λα\nE7          Am\nνα να να να να να'),
    mk('Πρώτο','Α. Δοκιμή','Gm','[Gm]λα λα [Cm]λα λα\n[D7]να να [Gm]να'),
    mk('Δεύτερο','Β. Δοκιμή','D',''),
    mk('Τρίτο','','F#m','F#m  C#7\nλα λα λα'),
    mk('Τέταρτο','Γ. Δοκιμή','Bb',''),
    mk('Πέμπτο','Δ. Δοκιμή','',''),
  ];
  for(let i=0;i<14;i++)songs.push(mk('Τραγούδι '+(i+1),'Ερμηνευτής '+(i%4+1),['Am','Gm','Dm','C','G'][i%5],i%3?'':'Am Dm\nλα λα'));
  const it=s=>({i:uid(),s:s.id});
  const secs=['Ζεϊμπέκικα 1','Ρούμπες 1','Τσιφτετέλια','Τσιφτετέλια 2','Τσιφτετέλια 3','Χασάπικα','Νησιώτικα'];
  const items=[];secs.forEach((n,k)=>{items.push({i:uid(),sec:n.replace(/ \d$/,''),sub:/\d$/.test(n)?n.slice(-1)+'ο ΠΑΚΕΤΟ':undefined});songs.slice(k*2,k*2+3).forEach(s=>items.push(it(s)))});
  const fold={id:uid(),name:'Φάκελος · Χειμώνας 2026–2027',folder:true,items:[],createdAt:now()};
  const big={id:uid(),name:'Βασίλης · Λαϊκό',ordered:true,mode:'cue',parent:fold.id,notes:'',items,createdAt:now()};
  const small={id:uid(),name:'Έναρξη',ordered:true,mode:'cue',parent:fold.id,notes:'Σημείωση προγράμματος',items:songs.slice(0,4).map(it),createdAt:now()};
  const empty={id:uid(),name:'Άδεια λίστα',ordered:true,mode:'cue',parent:fold.id,items:[],createdAt:now()};
  Store._fill({songs,collections:[fold,big,small,empty]});
  window.__qa={big:big.id,small:small.id,song:songs[0].id,song2:songs[1].id};
  closeModal&&closeModal();renderAll();
  const sp=document.getElementById('splash');if(sp)sp.remove(); // the splash has its own check (SCREENS 'splash')
})()
"""

WAIT = 'new Promise(r=>setTimeout(r,350))'
# each screen: JS run on a freshly seeded page (may return a Promise)
SCREENS = {
    'home':        "S.sec='home';renderAll();setPane('list')",
    'list':        "S.sec='col:'+__qa.big;renderAll();setPane('list')",
    'list-edit':   "S.sec='col:'+__qa.big;S.reorder=true;S.sel=new Set();renderAll();setPane('list')",
    'library':     "S.sec='all';renderAll();setPane('list')",
    'song':        "S.sec='col:'+__qa.small;renderAll();openSong(__qa.song,null,null,0);setPane('detail')",
    'song-nolyrics': "S.sec='all';renderAll();openSong(Store.songs.get(__qa.song) && [...Store.songs.values()].find(s=>!s.lines.length).id);setPane('detail')",
    'editor':      "openSong(__qa.song);setPane('detail');document.querySelector('[data-act=edit]').click()",
    'settings':    "A.settings()",
    'item-menu':   "S.sec='col:'+__qa.big;renderAll();setPane('list');document.querySelector('#list [data-act=itemmenu]').click()",
    'key-picker':  "S.sec='col:'+__qa.big;renderAll();setPane('list');document.querySelector('#list .kpick').click()",
    'stage-list':  "S.sec='col:'+__qa.big;renderAll();setPane('list');A.playcol()",
    'stage-song':  "S.sec='col:'+__qa.small;renderAll();A.playcol();setTimeout(()=>{const r=document.querySelector('.cuesheet .row[data-i=\"0\"]');r&&r.click()},200)",
    'stage-aa':    "S.sec='col:'+__qa.small;renderAll();A.playcol();setTimeout(()=>{document.querySelector('.cuesheet .row[data-i=\"0\"]').click();setTimeout(()=>{const b=document.querySelector('[data-act=stagepop][data-sheet=fs]');b&&b.click()},200)},200)",
}

CHECKS = r"""
(safe)=>{
  const W=innerWidth,H=innerHeight,out={hscroll:null,clipped:[],small:[],covered:[],unsafe:[]};
  const de=document.documentElement;
  if(de.scrollWidth>W+1||document.body.scrollWidth>W+1)out.hscroll={doc:de.scrollWidth,body:document.body.scrollWidth,W};
  const vis=e=>{const r=e.getBoundingClientRect();if(r.width<1||r.height<1)return null;const cs=getComputedStyle(e);
    if(cs.visibility==='hidden'||cs.opacity==='0'||cs.display==='none')return null;if(r.bottom<0||r.top>H||r.right<0||r.left>W)return null;return r};
  const name=e=>{const t=(e.getAttribute('aria-label')||e.textContent||'').trim().replace(/\s+/g,' ').slice(0,40);
    return e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(e.className&&typeof e.className==='string'?'.'+e.className.trim().split(/\s+/).slice(0,2).join('.'):'')+(t?' «'+t+'»':'')};
  // elements wider than the screen
  for(const e of document.querySelectorAll('body *')){const r=vis(e);if(!r)continue;
    if(r.right>W+1&&!e.closest('.secjump,.hscroll,[style*=overflow]')){const p=e.parentElement&&getComputedStyle(e.parentElement);if(p&&/auto|scroll|hidden/.test(p.overflowX))continue;out.clipped.push({el:name(e),why:'βγαίνει δεξιά '+Math.round(r.right-W)+'px'})}}
  // text cut without an ellipsis
  for(const e of document.querySelectorAll('button,a,label,h1,h2,h3,h4,.tt,.ar,.mitem b,.chip,.pill,.keyb,.lab,span')){const r=vis(e);if(!r)continue;
    const cs=getComputedStyle(e);if(e.scrollWidth>e.clientWidth+2&&cs.overflow!=='visible'&&cs.textOverflow!=='ellipsis'&&!/auto|scroll/.test(cs.overflowX)&&e.children.length===0)
      out.clipped.push({el:name(e),why:'κομμένο κείμενο'})}
  // touch targets and what covers them
  // only what is on top: an open menu/sheet, else the page
  const layer=(()=>{const cm=document.getElementById('cmenu');if(cm)return cm;const m=document.getElementById('modal');if(m&&!m.hidden)return m.querySelector('.dlg')||m;return document})();
  const tg=[...layer.querySelectorAll('button,a[href],[role=button],input:not([type=hidden]),select,textarea,[data-act]')];
  // the finger area: the element, grown by an invisible ::after hit area if it has one
  const hit=(e,r)=>{const a=getComputedStyle(e,'::after');if(a.content==='none'||a.position!=='absolute')return r;
    const px=v=>parseFloat(v)||0;return {width:r.width-px(a.left)-px(a.right),height:r.height-px(a.top)-px(a.bottom)}};
  const BARS='#tabbar,.pbar,#pbar,.selbar,.edfoot,.dtop,.stagehead,.secjump,.listhead,.lhead,#toast';
  for(const e of tg){const r=vis(e);if(!r)continue;if(e.disabled)continue;
    if(e.closest('.sheet .ln, .chord'))continue;
    const hr=hit(e,r);
    if((hr.width<44||hr.height<40)&&!e.matches('input[type=checkbox],input[type=radio],.scrim')){
      // a small target is fine if a padded parent with the same action is big enough
      out.small.push({el:name(e),w:Math.round(hr.width),h:Math.round(hr.height)})}
    const cx=Math.min(W-1,Math.max(0,r.left+r.width/2)),cy=Math.min(H-1,Math.max(0,r.top+r.height/2));
    const top=document.elementFromPoint(cx,cy);
    // a row scrolled under a fixed/sticky bar is normal scrolling, not a bug
    if(top&&top!==e&&!e.contains(top)&&!top.contains(e)&&!(top.closest&&top.closest(BARS)&&!e.closest(BARS))&&!(top.closest&&top.closest('label')===e.closest('label')&&e.closest('label')))
      out.covered.push({el:name(e),by:name(top)});
    if(safe&&(r.top<safe[0]||r.bottom>H-safe[1])&&(()=>{for(let x=e;x&&x!==document.body;x=x.parentElement){const p=getComputedStyle(x).position;if(p==='fixed'||p==='sticky')return true}return false})()&&!e.matches('.scrim'))out.unsafe.push({el:name(e),top:Math.round(r.top),bottom:Math.round(H-r.bottom)})}
  const dedupe=a=>{const m=new Map();for(const x of a){const k=JSON.stringify(x);m.set(k,(m.get(k)||0)+1)}return [...m].map(([k,n])=>Object.assign(JSON.parse(k),n>1?{n}:{}))};
  out.clipped=dedupe(out.clipped);out.small=dedupe(out.small);out.covered=dedupe(out.covered);out.unsafe=dedupe(out.unsafe);
  return out}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, '.qa-out'))
    ap.add_argument('--only', default='')
    ap.add_argument('--sizes', default='')
    a = ap.parse_args()
    only = [x for x in a.only.split(',') if x]
    sizes = SIZES
    if a.sizes:
        want = a.sizes.split(','); sizes = [s for s in SIZES if f'{s[0]}x{s[1]}' in want]
    srv, url = serve()
    os.makedirs(a.out, exist_ok=True)
    report = {}
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel='chrome', headless=True)
        for w, h, tag in sizes:
            ctx = br.new_context(viewport={'width': w, 'height': h}, device_scale_factor=3, is_mobile=True, has_touch=True,
                                 service_workers='block', color_scheme='dark', locale='el-GR',
                                 user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1')
            ctx.add_init_script("try{localStorage.clear()}catch(e){}")
            d = os.path.join(a.out, f'{w}x{h}'); os.makedirs(d, exist_ok=True)
            shots = []
            for name, js in SCREENS.items():
                if only and name not in only: continue
                pg = ctx.new_page(); errs = []
                t_, b_ = SAFE[tag]
                ctx.new_cdp_session(pg).send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': t_, 'bottom': b_, 'left': 0, 'right': 0}})
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.on('console', lambda m: m.type == 'error' and errs.append(m.text))
                pg.goto(url, wait_until='networkidle')
                pg.wait_for_function('typeof Store!=="undefined"&&Store.mode==="setup"', timeout=15000)
                pg.evaluate(SEED); pg.evaluate(WAIT)
                try:
                    pg.evaluate(js); pg.evaluate('new Promise(r=>setTimeout(r,700))')
                except Exception as e:
                    errs.append('screen script: ' + str(e).splitlines()[0])
                res = pg.evaluate(CHECKS, list(SAFE[tag]))
                res['errors'] = errs
                f = os.path.join(d, f'{name}.png')
                pg.screenshot(path=f, scale='css')
                shots.append((name, f))
                report.setdefault(f'{w}x{h}', {})[name] = res
                pg.close()
            # one contact sheet per size, to look at everything in one image
            tiles = ''.join(f'<figure><img src="data:image/png;base64,{base64.b64encode(open(p, "rb").read()).decode()}"><figcaption>{n}</figcaption></figure>' for n, p in shots)
            sheet = ctx.new_page(); sheet.set_viewport_size({'width': 1600, 'height': 900})
            sheet.set_content(f'<style>body{{margin:0;background:#888;font:14px sans-serif;display:flex;flex-wrap:wrap;gap:10px;padding:10px}}figure{{margin:0;width:{w // 2}px}}img{{width:100%;display:block;outline:1px solid #000}}figcaption{{text-align:center;padding:2px;background:#fff}}</style>{tiles}')
            sheet.wait_for_timeout(300)
            sheet.screenshot(path=os.path.join(a.out, f'sheet-{w}x{h}.png'), full_page=True, scale='css')
            ctx.close()
        br.close()
    srv.shutdown()
    with open(os.path.join(a.out, 'report.json'), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    # short summary
    for size, screens in report.items():
        for name, r in screens.items():
            bits = []
            if r['hscroll']: bits.append('ΟΡΙΖΟΝΤΙΟ SCROLL')
            if r['errors']: bits.append(f"{len(r['errors'])} σφάλματα")
            if r['clipped']: bits.append(f"{len(r['clipped'])} κομμένα/εκτός")
            if r['covered']: bits.append(f"{len(r['covered'])} σκεπασμένα")
            if r['unsafe']: bits.append(f"{len(r['unsafe'])} σε safe area")
            if r['small']: bits.append(f"{len(r['small'])} μικρά <44")
            print(f'{size:9} {name:14} ' + (', '.join(bits) or 'ok'))
    print('report:', os.path.join(a.out, 'report.json'))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
