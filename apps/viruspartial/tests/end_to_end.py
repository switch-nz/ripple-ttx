import json,os,hashlib,sys,shutil,socket,subprocess,tempfile,time
from playwright.sync_api import sync_playwright
R=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..','..'))+'/'; W=R+'apps/control-panel/src/exercises/water-ot-dosing/files/'; F=W+'kestrel_remote_update.exe.quarantine'; h=hashlib.sha256(open(F,'rb').read()).hexdigest(); m=hashlib.md5(open(F,'rb').read()).hexdigest()
# Served from a copy under its real name, because browsers treat http://<name> differently from localhost
T=tempfile.mkdtemp(); shutil.copytree(R+'apps/viruspartial/site',T+'/site')
def ready(port):  # wait until the server answers, up to 20 seconds
    for _ in range(200):
        try: socket.create_connection(('127.0.0.1',port),1).close(); return
        except OSError: time.sleep(.1)
    raise SystemExit('the server on port %d did not start'%port)
srv=subprocess.Popen([sys.executable,'-m','http.server','3990','--bind','127.0.0.1','--directory',T+'/site'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); ready(3990)
B='http://viruspartial.rpl:3990/'; ok=bad=0
def t(n,c):
    global ok,bad
    if c: ok+=1
    else: bad+=1; print('FAIL',n)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-proxy-server','--host-resolver-rules=MAP viruspartial.rpl 127.0.0.1']); g=b.new_page(viewport={'width':1280,'height':860}); errs=[]; req=[]
    g.on('pageerror',lambda e:errs.append(str(e))); g.on('console',lambda c:errs.append(c.text) if c.type=='error' and '404' not in c.text else None); g.on('request',lambda r:req.append((r.method,r.url)))
    g.goto(B); t('insecure context',g.evaluate('!window.isSecureContext && !crypto.subtle')); g.screenshot(path='/tmp/viruspartial-1.png')
    g.set_input_files('#file',F); g.wait_for_selector('.verdict'); t('verdict '+g.inner_text('.verdict'),g.inner_text('.verdict')=='22 of 27 engines flag this file'); t('hash in url',g.url.endswith(h)); g.screenshot(path='/tmp/viruspartial-2.png',full_page=True)
    t('ip shown','203.0.113.77' in g.inner_text('main')); g.click('.copy >> nth=0'); t('copy',g.inner_text('.copy >> nth=0')=='Copied')
    t('nothing uploaded',all(x[0]=='GET' for x in req)); t('only this site',all(x[1].startswith(B) for x in req))
    g.click('.again'); g.wait_for_selector('#hash'); g.fill('#hash',m.upper()); g.press('#hash','Enter'); g.wait_for_selector('.verdict'); t('md5 lookup',g.inner_text('h1')=='kestrel_remote_update.exe')
    g.go_back(); g.wait_for_selector('#hash'); g.fill('#hash','abc'); g.press('#hash','Enter'); t('bad hash msg','has 3 characters' in g.inner_text('#hash-help'))
    g.set_input_files('#file',{'name':'holiday.txt','mimeType':'text/plain','buffer':b'hello'}); g.wait_for_selector('h1:has-text("No results")'); g.screenshot(path='/tmp/viruspartial-3.png'); t('unknown',hashlib.sha256(b'hello').hexdigest() in g.inner_text('main'))
    g.click('.again'); g.set_input_files('#file',{'name':'empty','mimeType':'text/plain','buffer':b''}); g.wait_for_selector('h1:has-text("No results")'); t('empty file',True)
    g.click('.again'); g.set_input_files('#file',W+'kestrel_viewer_setup.msi.quarantine'); g.wait_for_selector('.verdict'); t('decoy '+g.inner_text('.verdict'),g.inner_text('.verdict')=='1 of 28 engines flag this file')
    g.goto(B+'#'+h); g.reload(); g.wait_for_selector('.verdict'); t('direct link',True)
    # hostile data stays text
    x='a'*64; open(T+'/site/results/%s.json'%x,'w').write(json.dumps({'sha256':x,'name':'<img src=x onerror=alert(1)>','engines':[{'name':'<b>x</b>','verdict':'evil'}],'summary':'<script>1</script>'})); g.goto(B+'#'+x); g.wait_for_selector('.verdict'); t('markup inert',g.locator('main img,main b,main script').count()==0 and '<img' in g.inner_text('h1')); os.remove(T+'/site/results/%s.json'%x)
    g.evaluate("location.hash=''"); g.wait_for_selector('.tray'); g.evaluate("""()=>{const d=new DataTransfer();d.items.add(new File(['hello'],'d.txt'));for(const k of ['dragenter','dragover'])dispatchEvent(new DragEvent(k,{dataTransfer:d,bubbles:true,cancelable:true}))}"""); t('drop screen',g.locator('.dropping').is_visible()); g.evaluate("""()=>{const d=new DataTransfer();d.items.add(new File(['hello'],'d.txt'));dispatchEvent(new DragEvent('drop',{dataTransfer:d,bubbles:true,cancelable:true}))}"""); g.wait_for_selector('h1:has-text("No results")'); t('drop',not g.locator('.dropping').is_visible())
    q=b.new_page(viewport={'width':375,'height':740}); q.goto(B); t('phone home',q.evaluate('document.documentElement.scrollWidth<=375')); q.screenshot(path='/tmp/viruspartial-4.png'); q.goto(B+'#'+h); q.wait_for_selector('.verdict'); t('phone report',q.evaluate('document.documentElement.scrollWidth<=375')); q.screenshot(path='/tmp/viruspartial-5.png')
    t('errors '+str(errs),not errs); b.close()
print('passed',ok,'failed',bad)
srv.terminate(); shutil.rmtree(T); sys.exit(1 if bad else 0)
