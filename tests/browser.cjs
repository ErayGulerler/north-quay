const {chromium}=require('playwright');
const {spawn,execFileSync}=require('node:child_process');
const readline=require('node:readline');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const assert=require('node:assert/strict');

(async()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'quay-browser-'));
 const env={...process.env,QUAY_DATA:dir,DATABASE_URL:'',QUAY_MODE:'offline',QUAY_DEMO:'1',QUAY_PROVIDER:'local-services'};
 const cmd=process.env.PYTHON||'python';
 const live=process.env.QUAY_BROWSER_COMPOSE==='1';
 const origin=live?'http://127.0.0.1:8765/':'http://quay.test/';
 const compose=(...args)=>execFileSync('docker',['compose','-p','quay-browser-test','-f','compose.yaml','-f','compose.acceptance.yaml',...args],{stdio:'pipe'});
 const cycleWorker=()=>{
   if(live){compose('stop','worker');compose('run','--rm','--no-deps','worker','python','worker.py','--once')}
   else execFileSync(cmd,['worker.py','--once'],{env});
 };
 const bridge=live?null:spawn(cmd,['tests/bridge.py'],{env,stdio:['pipe','pipe','inherit']});
 const queue=[];
 if(bridge)readline.createInterface({input:bridge.stdout}).on('line',line=>queue.shift()(JSON.parse(line)));
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,headless:true});
 const ctx=await browser.newContext({viewport:{width:1366,height:850}});
 const cookie=new Map();
 if(bridge)await ctx.route('http://quay.test/**',async route=>{
   const req=route.request(),u=new URL(req.url()),h=await req.allHeaders();
   h.host=u.host;
   if(cookie.has('quay'))h.cookie=cookie.get('quay');
   const res=await new Promise(resolve=>{queue.push(resolve);bridge.stdin.write(JSON.stringify({method:req.method(),path:u.pathname+u.search,headers:h,body:req.postData()||''})+'\n')});
   if(res.headers['Set-Cookie'])cookie.set('quay',res.headers['Set-Cookie'].split(';')[0]);
   await route.fulfill({status:res.status,headers:res.headers,body:Buffer.from(res.body,'base64')});
 });
 const page=await ctx.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(String(e)));
 page.setDefaultTimeout(6000);
 const click=async(p,s)=>{console.error('UI:',s);await p.getByRole('button',{name:s,exact:true}).click();await p.waitForFunction(()=>!document.querySelector('#root')?.inert)};
 const expectText=async(p,s)=>p.getByText(s,{exact:false}).first().waitFor();
 const role=async(p,name)=>{await p.waitForFunction(()=>!document.querySelector('#root')?.inert);await p.locator('#role').selectOption(name);await p.waitForFunction(()=>!document.querySelector('#root')?.inert)};
 const results=[];
 try{
 await page.goto(origin);
 for(const b of ['A','B']){
   await click(page,'Review Building '+b);await click(page,'Open decision');await page.locator('#reason').fill('Reviewed the original schedule and lender checklist for Building '+b+'.');await click(page,'Provisionally approve');await expectText(page,'Decision recorded.');
 }results.push('both original approvals through browser');
 await click(page,'Inbox');await click(page,'Replay broker email');await expectText(page,'North Quay | minor update');await click(page,'Revision');await click(page,'Review Building A');await expectText(page,'+42 days');await expectText(page,'Independent approval can carry on');
 await page.getByRole('button',{name:'schedule-v4.xlsx · Milestones!C2',exact:true}).first().click();await expectText(page,'2028-07-13');await click(page,'Close');
 results.push('A +42 days; B preserved; exact C2 passage opened');
 await click(page,'Open decision');await page.locator('#reason').fill('Old tab reason.');
 cycleWorker();
 const other=await ctx.newPage();await other.goto(origin);await click(other,'Inbox');await click(other,'A endorsement');await expectText(other,'Indexing');
 await click(page,'Refer coverage and sign');await expectText(page,'stale');await expectText(page,'E02.pdf');
 results.push('stale tab rejected with arriving endorsement');
 await click(other,'Finish local indexing');await expectText(other,'Case updated.');
 cycleWorker();
 await role(other,'engineer');await expectText(other,'North Quay');await click(other,'Engineering');await other.locator('#answer').fill('Signed integrated systems test IST-17 witnessed 13 July 2028 for NQ-01. No damage cause was assessed.');await click(other,'Record engineer response');await expectText(other,'Signed integrated systems test IST-17');
 await role(page,'underwriter');await page.waitForFunction(()=>document.querySelector('#role')?.value==='underwriter');await role(page,'senior');
 await click(page,'Revision');await click(page,'Open decision');await page.locator('#reason').fill('IST-17 reviewed. Reserve lender continuity and refer delay coverage until damage and causation are documented.');await click(page,'Refer coverage and sign');await expectText(page,'Decision recorded.');
 await click(page,'History');
 const [download]=await Promise.all([page.waitForEvent('download'),page.getByRole('link',{name:'Download readable history'}).click()]);
 const out=process.env.QUAY_EXPORT||path.join(dir,'decision-history.html');await download.saveAs(out);assert(fs.readFileSync(out,'utf8').includes('IST-17'));
 assert.equal(errors.length,0);results.push('engineering reply, current human signature and readable export');
 await role(page,'intake');
 await click(page,'Inbox');
 await page.getByText('North Quay expansion | funding file · attachments').click();
 await expectText(page,'Our funding file is NQE-1');
 await page.locator('#target').selectOption('NQE');
 await page.locator('#matchWhy').fill('NQE-1 in the enclosure identifies the East campus.');
 await click(page,'Resolve match');await expectText(page,'No unmatched messages');
 await page.locator('#case').selectOption('NQE');
 await expectText(page,'funding-letter.pdf');
 results.push('intake routed ambiguous original email and PDF to North Quay East');
 await page.locator('#case').selectOption('NQ');await click(page,'Unreadable scan');
 await expectText(page,'Replacement required');
 await page.locator('#uploadKind').selectOption('replacement');
 await page.locator('#upload').setInputFiles('fixtures/north-quay/commissioning-copy.pdf');
 await click(page,'Receive file');await expectText(page,'Case updated.');
 await click(page,'History');await expectText(page,'Unreadable exhibit replaced');
 results.push('intake replaced unreadable exhibit and preserved evidence lineage');
 await role(page,'liaison');
 await click(page,'Inbox');await page.locator('#draft').fill('Please supply the loss adjuster report for Building A.');
 await click(page,'Save draft');await expectText(page,'Case updated.');
 await role(page,'senior');
 await click(page,'Authorize test email');await expectText(page,'Queued');
 cycleWorker();
 await role(page,'liaison');await click(page,'Inbox');await expectText(page,'Sent');
 await page.locator('#reply').fill('The adjuster is assembling the signed report.');
 await click(page,'Place reply in test mailbox');await expectText(page,'Case updated.');
 cycleWorker();await click(page,'Inbox');await expectText(page,'Re: clarification requested');
 results.push('approved mailbox send and automatic threaded reply in the same case');
 assert.equal(errors.length,0);
 console.log(JSON.stringify({passed:results,transport:live?'Chromium over HTTP, Compose FastAPI and PostgreSQL':'Chromium browser, real Python handlers via stdio',javascriptErrors:errors},null,2));
 }catch(err){console.error(errors,await page.locator('body').innerText());throw err}finally{await browser.close();bridge?.stdin.end()}
})().catch(err=>{console.error(err);process.exit(1)});

