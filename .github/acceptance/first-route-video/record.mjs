import assert from 'node:assert/strict'
import { createHash, randomBytes, randomUUID } from 'node:crypto'
import { execFile, spawn } from 'node:child_process'
import { lookup } from 'node:dns/promises'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer as httpServer } from 'node:http'
import { createServer } from 'node:net'
import { dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { chromium } from 'playwright'

assert.equal(process.platform, 'win32')
assert.equal(process.env.RUNNER_ENVIRONMENT, 'github-hosted')
const run = promisify(execFile)
const root = mkdtempSync(join(process.env.RUNNER_TEMP, 'waarp-film-'))
const out = resolve('out/first-route-video')
mkdirSync(out, { recursive: true })
const sha = data => createHash('sha256').update(data).digest('hex')
const exe = join(process.env.RUNNER_TEMP,'Waarp-1.0.0-portable.exe')
const binary = sha(readFileSync(exe))
assert.equal(binary,'7bf6d41fec29da36ba8a23544a0653607d8b1a1a611bfe8eb43df0163f7b92c9')
const evidence = { tag:'preview-2026-11-22-r2', exeSha256:binary, run:process.env.GITHUB_RUN_ID, steps:[], passed:false }
const note = step => { evidence.steps.push(step); console.log(step) }
async function until(label, action, ms=45000) {
  const end = Date.now()+ms
  while(Date.now()<end) { const value=await action(); if(value)return value; await sleep(220) }
  throw Error('Timed out: '+label)
}
async function listen(server) {
  await new Promise((ok, bad)=>server.once('error',bad).listen(0,'127.0.0.1',ok))
  return server.address().port
}
async function freePort() {
  const s=createServer(), p=await listen(s)
  await new Promise(ok=>s.close(ok))
  return p
}
const ips=['185.199.108.153','185.199.109.153','185.199.110.153','185.199.111.153']
const approved=(await lookup('innvoices.github.io',{family:4,all:true})).map(x=>x.address).find(ip=>ips.includes(ip))
assert(approved,'Expected a documented GitHub Pages address')
const marker='WAARP-LOCAL-'+randomBytes(12).toString('hex')
const probePath='/waarp/first-route-check-'+randomBytes(8).toString('hex')
const url='http://'+approved+probePath
const markerCount={ hits:0 }
const origin=httpServer((req,res)=>{
  if(req.url!==probePath) {res.writeHead(404);res.end();return}
  markerCount.hits++;res.writeHead(200,{'Content-Type':'text/plain','Cache-Control':'no-store'});res.end(marker)
})
const originPort=await listen(origin)
const control=async () => {
  const f=join(root,'curl.txt')
  const {stdout}=await run('curl.exe',['--noproxy','*','-sS','--max-time','12','-H','Host: innvoices.github.io','-o',f,'-w','%{http_code}',url])
  const body=readFileSync(f)
  assert(!body.includes(marker));assert(/^[234]\d\d$/.test(stdout),'No independent HTTP response: '+stdout)
  return {status:+stdout,sha256:sha(body),containsLocalMarker:false}
}
const directBefore=await control()
const chrome=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--no-proxy-server','--disable-quic']})
const appPort=await freePort(), vlessPort=await freePort()
const id=randomUUID(), profile='Demo local peer'
const app=spawn(exe,['--lang=en-US','--remote-debugging-address=127.0.0.1','--remote-debugging-port='+appPort,'--user-data-dir='+join(root,'data')],{env:{...process.env,TMP:root,TEMP:root},stdio:'ignore'})
let gui, page, peer, recording, active=false, stage='', frames=0
const timeline=[]
async function capture() {
  while(active) {
    const now=Date.now(), key=stage, n=frames++
    await page.screenshot({path:join(out,String(n).padStart(5,'0')+'.jpg'),type:'jpeg',quality:80,timeout:3500})
    timeline.push({file:String(n).padStart(5,'0')+'.jpg',at:now,key})
    await sleep(100)
  }
}
async function scene(key,action,pause=1800) {
  stage=key;note(key)
  if(action) await action()
  await sleep(pause)
}
let peerErrors=''
try {
  gui=await until('packaged app debugger',()=>chromium.connectOverCDP('http://127.0.0.1:'+appPort,{timeout:800}).catch(()=>null))
  page=await until('file renderer',()=>gui.contexts().flatMap(c=>c.pages()).find(p=>p.url().startsWith('file:')))
  const renderer=fileURLToPath(page.url()), rel=relative(root,renderer)
  assert(!isAbsolute(rel)&&!rel.startsWith('..')&&/resources[\\/]app\.asar[\\/]out[\\/]renderer[\\/]index\.html$/i.test(renderer))
  const resources=renderer.substring(0,renderer.lastIndexOf('app.asar')-1)
  const engine=join(resources,'engine','sing-box.exe')
  assert(existsSync(engine));assert.equal(sha(readFileSync(engine)),'1bf6c329963fbb6e4e80079f28e2079c0a6c3a860e8bdecf9a4dfc7f5bfa6b0f')
  const config=join(root,'peer.json')
  writeFileSync(config,JSON.stringify({
    log:{level:'info'},inbounds:[{type:'vless',tag:'test-profile',listen:'127.0.0.1',listen_port:vlessPort,users:[{uuid:id}]}],
    outbounds:[{type:'direct',tag:'direct'}],
    route:{rules:[{ip_cidr:[approved+'/32'],port:80,action:'route',outbound:'direct',override_address:'127.0.0.1',override_port:originPort},{port:443,action:'route',outbound:'direct'},{action:'reject'}]}
  }))
  await run(engine,['check','-c',config])
  peer=spawn(engine,['run','-c',config],{stdio:['ignore','pipe','pipe']})
  for(const stream of [peer.stdout,peer.stderr]) stream.on('data',d=>{peerErrors=(peerErrors+d.toString()).slice(-7500)})
  await until('local peer',()=>new Promise(ok=>import('node:net').then(({connect})=>{const s=connect(vlessPort,'127.0.0.1');s.once('connect',()=>{s.destroy();ok(true)});s.once('error',()=>ok(false))})),10000)
  const cdp=await page.context().newCDPSession(page)
  const {windowId}=await cdp.send('Browser.getWindowForTarget')
  await cdp.send('Browser.setWindowBounds',{windowId,bounds:{width:1216,height:812}})
  await page.locator('.shell').waitFor()
  const locale=await page.locator('html').getAttribute('lang')
  assert(['en','ru'].includes(locale))
  evidence.locale=locale
  const strings=JSON.parse(readFileSync(locale==='ru'?'src/shared/strings/ru.json':'src/shared/strings/locales/en.json'))
  const state=()=>page.evaluate(()=>window.api.snapshot())
  const start=await until('startup readiness',async()=>{const s=await state();return s.status.startup==='ready'&&s})
  assert.equal(start.admin,true);assert.equal(start.settings.rest,'direct');assert.equal(start.profiles.length,0)
  const link='vless://'+id+'@127.0.0.1:'+vlessPort+'?type=tcp&security=none&encryption=none#'+encodeURIComponent(profile)
  const d=page.getByRole('dialog',{name:strings['add.title'],exact:true})
  await d.getByText(strings['add.manual'],{exact:true}).click();await d.locator('textarea').fill(link)
  await d.getByRole('button',{name:strings['imp.add'],exact:true}).click()
  await d.waitFor({state:'hidden'})
  const p=await until('profile persisted',async()=>(await state()).profiles.find(x=>x.name===profile))
  await page.getByRole('button',{name:strings['nav.lib'],exact:true}).click()
  const add=page.locator('.page.lib').getByRole('button',{name:strings['route.add'],exact:true})
  await add.waitFor()
  active=true;stage='library';recording=capture();recording.catch(()=>{})
  await scene('library',undefined,2200)
  await scene('catalog',()=>add.click(),1100)
  const search=page.getByPlaceholder(strings['apps.search'])
  await search.fill('Chrome')
  const tile=page.locator('.tile').filter({has:page.locator('.t-n',{hasText:'Chrome'})}).first()
  await tile.waitFor({timeout:60000})
  await scene('choose-browser',undefined,1800)
  await scene('choose-profile',()=>tile.click(),1200)
  const row=page.locator('.server-row').filter({hasText:profile}).first()
  await row.locator('.server-row-action').waitFor()
  await scene('save-profile',()=>row.locator('.server-row-action').click(),1200)
  const route=await until('Chrome rule saved',async()=>(await state()).settings.routes.find(r=>r.kind==='app'&&r.on&&r.via===p.id&&/chrome\.exe$/i.test(r.exe)))
  await scene('master',()=>page.locator('button.master').click(),800)
  const connected=await until('active tunnel',async()=>{const s=await state();return s.status.phase==='on'&&s},50000)
  assert.equal(connected.settings.rest,'direct');assert.equal(connected.settings.routes.find(x=>x.id===route.id).via,p.id)
  await scene('tunnel-on',undefined,1700)
  const browserTab=await chrome.newPage()
  const response=await browserTab.goto(url,{waitUntil:'domcontentloaded',timeout:25000})
  assert.equal(response?.status(),200)
  assert.equal((await browserTab.locator('body').innerText()).trim(),marker)
  assert.equal(markerCount.hits,1)
  const directAfter=await control()
  assert.equal(directAfter.status,directBefore.status)
  assert.equal(markerCount.hits,1,'Unassigned curl must not reach the profile peer')
  evidence.traffic={browser:'Google Chrome',matchedBrowserImage:'chrome.exe',browserReachedLoopbackPeer:true,control:'curl.exe',sameDestination:true,controlBefore:directBefore,controlDuring:directAfter,requestsSeenByProfilePeer:markerCount.hits,defaultRoute:'direct',selectedRouteSaved:true}
  await scene('measured',undefined,2400)
  await page.getByRole('button',{name:strings['nav.lib'],exact:true}).click()
  await scene('summary',undefined,2800)
  await scene('stop',()=>page.locator('button.master').click(),1100)
  await until('ordinary VPN disconnect',async()=>(await state()).status.phase==='off')
  await scene('closed',undefined,900)
  evidence.passed=true
} catch(e) {
  evidence.error=String(e);console.error(String(e))
  if(page){console.log((await page.locator('body').innerText().catch(()=>'' )).slice(-3500));evidence.lastState=await page.evaluate(async()=>{const s=await window.api.snapshot();return {phase:s.status.phase,routeCount:s.settings.routes.length,notices:s.notices.map(n=>n.title),last:s.status.error}}).catch(()=>null)}
  // Show only error classes and stage; an entire peer log may contain unrelated destinations.
  console.error('Test peer process exit',peer?.exitCode, 'peer logs bytes',peerErrors.length)
  process.exitCode=1
} finally {
  active=false;await recording?.catch(e=>{evidence.captureError=String(e);process.exitCode=1})
  writeFileSync(join(out,'timeline.json'),JSON.stringify(timeline))
  writeFileSync(join(out,'evidence.json'),JSON.stringify(evidence,null,2))
  if(page){try{const s=await page.evaluate(()=>window.api.snapshot());if(s.status.phase==='on')await page.locator('button.master').click({timeout:4000})}catch{}}
  await gui?.close().catch(()=>{});await chrome.close().catch(()=>{});peer?.kill();app.kill()
  origin.closeAllConnections();origin.close()
}
