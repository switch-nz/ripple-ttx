import socket,subprocess,time,json,os,sys,urllib.request,shutil,base64
from playwright.sync_api import sync_playwright
A=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','app')); D='/tmp/rdata'; shutil.rmtree(D,ignore_errors=True)
env=dict(os.environ,PORT='3950',DATA_DIR=D,SLIDESYNQ_KEY='test-key-123'); B='http://127.0.0.1:3950'
def ready(port):  # wait until the server answers, up to 20 seconds
    for _ in range(200):
        try: socket.create_connection(('127.0.0.1',port),1).close(); return
        except OSError: time.sleep(.1)
    raise SystemExit('the server on port %d did not start'%port)
def start():
    p=subprocess.Popen(['node',A+'/server/server.js'],env=env,stdout=open('/tmp/r.log','a'),stderr=subprocess.STDOUT); ready(3950); return p
op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def api(o=None,pl=None,key='test-key-123',ip=None):
    h={'Content-Type':'application/json'}
    if ip: h['X-Real-IP']=ip
    if key: h['Authorization']='Bearer '+key
    r=urllib.request.Request(B+'/api/state',headers=h,data=json.dumps({'op':o,'payload':pl or {}}).encode() if o else None)
    try: x=op.open(r); return x.status,json.load(x)
    except urllib.error.HTTPError as e: return e.code,json.load(e)
ok=bad=0
def t(n,c):
    global ok,bad
    if c: ok+=1
    else: bad+=1; print('FAIL',n)
srv=start()
S,j=api(); pid=j['state']['presentations'][0]['id']; t('seed',j['state']['presentations'][0]['theme']=='midnight')
S,j=api('setTheme',{'id':pid,'theme':'paper'}); s=j['state']['presentations'][0]['slides']; t('paper dark text',s[0]['fg']=='dark' and s[0]['bg']!=s[1]['bg'])
t('proto theme',api('setTheme',{'id':pid,'theme':'constructor'})[0]==400)
t('custom script',api('setTheme',{'id':pid,'theme':'custom','colors':{'bg':'javascript:alert(1)','accent':'#fff'}})[0]==400)
S,j=api('setTheme',{'id':pid,'theme':'custom','colors':{'bg':'#fdf6e3','bgAlt':'#002b36','accent':'#cb4b16'}}); s=j['state']['presentations'][0]['slides']; t('auto tone',s[0]['fg']=='dark' and s[1]['fg']=='light')
s1=dict(s[0],titleColor='red"onload',bodyColor='#123456'); S,j=api('updateSlide',{'id':pid,'slide':s1}); x=j['state']['presentations'][0]['slides'][0]; t('bad colour nulled',x['titleColor'] is None and x['bodyColor']=='#123456')
t('no key op',api('advance',key=None)[0]==401); S,j=api(key=None); t('audience no notes',not any('notes' in s for q in j['state']['presentations'] for s in q['slides'])); t('audience has theme',j['state']['presentations'][0]['slides'][0]['bodyColor']=='#123456')
img='data:image/png;base64,'+'A'*4_400_000
S,j=api('createPresentation',{'name':'big'}); bid=j['state']['activeId']; w=[]
for i in range(8): S,j=api('addSlide',{'id':bid,'slide':{'title':'i%d'%i,'image':img}}); w+=j['warnings']
p=[q for q in j['state']['presentations'] if q['id']==bid][0]; tot=sum(len(q['image'] or '') for q in p['slides']); t('budget',tot<=30_000_000 and len(w)==2)
api('deletePresentation',{'id':bid}); api('selectPresentation',{'id':pid})
pr=[q for q in api()[1]['state']['presentations'] if q['id']==pid][0]
S,j=api('importPresentation',{'presentation':{k:pr[k] for k in ('name','slides','theme','customTheme','transition')}}); t('import custom',j['state']['presentations'][-1]['customTheme']['bg']=='#fdf6e3')
S,j=api('importPresentation',{'presentation':{'name':'v1.4 deck','slides':[{'title':'old','bg':'#0f172a','accent':'#6366f1'}]}}); t('old deck import',j['state']['presentations'][-1]['theme']=='midnight')
api('nav',{'currentIndex':0}); api('advance'); api('advance'); api('advance'); a=[q for q in api()[1]['state']['presentations'] if q['id']==pid][0]
time.sleep(1.6); srv.kill(); srv.wait(); srv=start(); b=[q for q in api()[1]['state']['presentations'] if q['id']==pid][0]
t('restart keeps theme+bullet',(a['theme'],a['customTheme'],a['currentIndex'],a['buildStep'])==(b['theme'],b['customTheme'],b['currentIndex'],b['buildStep']) and a['buildStep']>0)
for i in range(10): api(key='guess',ip='10.0.0.99')
t('wrong guesses lock out the guesser',api(ip='10.0.0.99')[0]==429); t('but not the presenter',api(ip='10.0.0.5')[0]==200)
# an exercise's deck, as the control panel sends it, and what participants can see of it
ex={'id':'ex_test','name':'Exercise','theme':'forest','slides':[{'id':'start','title':'Hello','body':'one\ntwo','notes':'SECRET-NOTE'},{'id':'I01','title':'LATER-TITLE','body':'LATER-ONE\nLATER-TWO'},{'id':'I02','title':'LAST-TITLE'}]}
deck=lambda j:[q for q in j['state']['presentations'] if q['id']=='ex_test'][0]
seen=lambda: json.dumps(api(key=None)[1])
S,j=api('loadPresentation',{'presentation':ex}); t('exercise deck is shown, themed',S==200 and j['state']['activeId']=='ex_test' and deck(j)['slides'][0]['bg']=='#064e3b')
t('participants see the slide','Hello' in seen()); t('but no notes or later slides','SECRET' not in seen() and 'LATER' not in seen() and 'LAST' not in seen())
api('advance'); x=seen(); t('unrevealed bullets stay hidden','LATER-TITLE' in x and 'LATER-ONE' not in x); api('advance'); x=seen(); t('one bullet at a time','LATER-ONE' in x and 'LATER-TWO' not in x)
S,j=api('showSlide',{'id':'ex_test','slideId':'I02'}); t('show a slide by id',S==200 and deck(j)['currentIndex']==2); t('unknown slide',api('showSlide',{'id':'ex_test','slideId':'I99'})[0]==400)
S,j=api('loadPresentation',{'presentation':dict(ex,name='Other')}); t('loading again keeps the deck and place',deck(j)['name']=='Exercise' and deck(j)['currentIndex']==2 and sum(q['id']=='ex_test' for q in j['state']['presentations'])==1)
S,j=api('loadPresentation',{'presentation':ex,'restart':True}); t('restart',deck(j)['currentIndex']==0); t('bad deck id',api('loadPresentation',{'presentation':dict(ex,id='../x')})[0]==400)
api('selectPresentation',{'id':pid}); t("another deck keeps the screen",api('showSlide',{'id':'ex_test','slideId':'I01'})[0]==400)
r=op.open(B+'/audience'); t('headers',r.headers['X-Frame-Options']=='DENY')
with sync_playwright() as pw:
    br=pw.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-proxy-server']); errs=[]; ext=[]
    P=br.new_page(viewport={'width':1280,'height':800}); U=br.new_page(viewport={'width':1000,'height':620}); 
    for g in (P,U):
        g.on('pageerror',lambda e:errs.append(str(e))); g.on('request',lambda r:ext.append(r.url) if not r.url.startswith((B,'data:','ws://127.0.0.1','blob:')) else None)
    P.goto(B+'/presenter'); P.wait_for_selector('#key-input'); t('password prompt',True)
    P.fill('#key-input','wrong'); P.click('#key-confirm'); P.wait_for_function("document.body.innerText.includes('not accepted')")
    P.fill('#key-input','test-key-123'); P.click('#key-confirm'); P.wait_for_timeout(1200); P.screenshot(path='/tmp/ripple-lib.png'); print(P.evaluate('mountedScreen'))
    P.evaluate("sendCmd('selectPresentation',{id:'p_welcome'})"); P.wait_for_timeout(300)
    P.wait_for_selector('#theme-picker'); U.goto(B+'/audience'); U.wait_for_timeout(700)
    lines="[...[...document.querySelectorAll('.slide-layer')].pop().querySelectorAll('.reveal-line')].filter(e=>e.style.opacity==='1').map(e=>e.textContent).join()"
    api('loadPresentation',{'presentation':ex,'restart':True}); U.wait_for_timeout(300); api('advance'); U.wait_for_timeout(700); U.evaluate("window.layer=[...document.querySelectorAll('.slide-layer')].pop()")
    t('browser has no hidden text','LATER-ONE' not in U.evaluate("JSON.stringify(state)+document.body.innerHTML")); api('advance'); U.wait_for_timeout(200); t('bullet appears live, slide not rebuilt',U.evaluate(lines)=='LATER-ONE' and U.evaluate("layer===[...document.querySelectorAll('.slide-layer')].pop()"))
    api('advance'); U.wait_for_timeout(200); t('second bullet',U.evaluate(lines)=='LATER-ONE,LATER-TWO'); api('retreat'); U.wait_for_timeout(200); t('back one bullet',U.evaluate(lines)=='LATER-ONE')
    api('showSlide',{'id':'ex_test','slideId':'I02'}); U.wait_for_timeout(700); t('slide changes live','LAST-TITLE' in U.inner_text('#aud-frame')); api('selectPresentation',{'id':'p_welcome'}); P.wait_for_timeout(300)
    # one normal slide and one with far too much text, on every kind of screen
    fit='''()=>{const t=[...document.querySelectorAll('.slide-text')].pop(),f=document.getElementById('aud-frame').getBoundingClientRect(),z=e=>parseFloat(getComputedStyle(e).fontSize);
      return {text:z(t.lastElementChild),cut:t.scrollHeight>t.clientHeight+1&&t.style.overflowY!=='auto',scrolls:t.style.overflowY==='auto',width:f.width,inside:f.left>=0&&f.right<=innerWidth&&f.bottom<=innerHeight}}'''
    line='Someone has to decide what to tell customers, and when. '
    short={'title':'Short','body':'One line\nTwo lines'}; long={'title':'A long slide','layout':'center','body':'\n'.join([line*2]*9)}
    api('loadPresentation',{'presentation':{'id':'fit','name':'Fit','slides':[short,long]}}); got={}
    for name,w,h in (('projector',1920,1080),('laptop',1366,650),('phone',375,667),('sideways phone',740,340)):
        U.set_viewport_size({'width':w,'height':h})
        for i in (0,1): api('nav',{'currentIndex':i}); U.wait_for_timeout(700); got[name,i]=U.evaluate(fit)
        t('%s: slides fit, nothing cut off %s'%(name,(got[name,0],got[name,1])),all(got[name,i]['inside'] and not got[name,i]['cut'] for i in (0,1)))
    t('text grows with the screen',got['projector',0]['text']>38 and got['projector',0]['width']>1650 and got['laptop',0]['text']>20)
    t('too much text shrinks on a projector',20<got['projector',1]['text']<got['projector',0]['text'] and not got['projector',1]['scrolls'])
    t('and scrolls on a phone, at a readable size',got['phone',1]['scrolls'] and got['phone',1]['text']>=14)
    api('nav',{'currentIndex':0}); api('advance'); U.wait_for_timeout(700); before=U.evaluate(fit)['text']
    for _ in range(9): api('advance'); U.wait_for_timeout(60)
    U.wait_for_timeout(700); t('text keeps its size as bullets appear',U.evaluate(fit)['text']==before); t('a phone scrolls to the newest bullet',U.evaluate("[...document.querySelectorAll('.slide-text')].pop().scrollTop")>0)
    U.set_viewport_size({'width':1920,'height':1080}); U.click('#btn-full'); U.wait_for_timeout(500); t('full screen hides the bars',not U.is_visible('.topbar') and U.evaluate(fit)['width']>=1919); U.evaluate('document.exitFullscreen()')
    U.set_viewport_size({'width':1000,'height':620}); api('deletePresentation',{'id':'fit'}); api('selectPresentation',{'id':'p_welcome'}); U.wait_for_timeout(500)
    P.click('.theme-dot[data-theme=ocean]'); P.wait_for_timeout(700); t('dot active',P.locator('.theme-dot.active').get_attribute('data-theme')=='ocean')
    P.locator('.slide-thumb').first.click(); P.wait_for_timeout(700)
    P.wait_for_function("document.getElementById('save-status').textContent.includes('Saved')",timeout=4000); t('saved shown',True); P.screenshot(path='/tmp/ripple-editor.png')
    col="(()=>{const e=[...document.querySelectorAll('.reveal-title')].pop();return getComputedStyle(e).color})()"
    c0=U.evaluate(col)
    P.click('.theme-dot[data-theme=paper]'); P.wait_for_timeout(700); c1=U.evaluate(col); t('audience text goes dark live %s %s'%(c0,c1),c0=='rgb(248, 250, 252)' and c1=='rgb(15, 23, 42)'); U.screenshot(path='/tmp/ripple-aud.png')
    P.click('.thumb-edit >> nth=0'); P.wait_for_selector('#ed-titlecol-auto'); P.click('#ed-titlecol-auto'); P.evaluate("(()=>{const i=document.getElementById('ed-titlecol-input');i.value='#ff0000';i.dispatchEvent(new Event('input'))})()"); P.screenshot(path='/tmp/ripple-slide.png'); P.click('#btn-save-slide'); P.wait_for_timeout(500); t('per-slide colour live',U.evaluate(col)=='rgb(255, 0, 0)')
    P.click('.thumb-edit >> nth=0'); P.click('[data-type=bg][data-color="#1e1b4b"]'); P.click('#btn-save-slide'); P.wait_for_timeout(400); t('auto follows bg',P.evaluate("getActive().slides[0].fg")=='light')
    n=P.locator('.slide-thumb').count(); P.click('#btn-add'); P.wait_for_timeout(600); 
    if P.locator('#btn-close-modal').count(): P.click('#btn-close-modal')
    t('new slide themed',P.evaluate("(()=>{const s=getActive().slides.at(-1);return s.accent+s.fg})()")=='#2563ebdark' and P.locator('.slide-thumb').count()==n+1)
    P.click('.theme-dot-custom'); P.wait_for_selector('#ct-apply'); P.evaluate("(()=>{for(const [k,v] of [['ct-bg','#10231a'],['ct-bgalt','#1d3b2c'],['ct-accent','#f5b301']]){const i=document.getElementById(k+'-input');i.value=v;i.dispatchEvent(new Event('input'))}})()"); P.screenshot(path='/tmp/ripple-custom.png'); P.click('#ct-apply'); P.wait_for_timeout(700); t('custom applied',P.evaluate("getActive().theme")=='custom' and P.locator('#ct-apply').count()==0)
    P.keyboard.press('ArrowRight'); P.locator('.slide-thumb').nth(1).click(); P.wait_for_timeout(300); P.click('#btn-next'); P.wait_for_timeout(700); t('nav sync',P.evaluate("[getActive().currentIndex,getActive().buildStep].join()")==U.evaluate("[getActive().currentIndex,getActive().buildStep].join()")); 
    with P.expect_download() as d: P.click('#btn-back-library'); P.wait_for_timeout(300); P.click('.pres-export[data-id=p_welcome]')
    e=json.load(open(d.value.path())); t('export has theme',e.get('theme')=='custom' and 'customTheme' in e)
    t('no js errors '+str(errs),not errs); t('no external requests '+str(ext),not ext); br.close()
srv.terminate(); print('passed',ok,'failed',bad)
sys.exit(1 if bad else 0)
