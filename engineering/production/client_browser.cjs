// Run from the isolated offline frontend snapshot. No user profiles or provider traffic.
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const esbuild = require(path.resolve("node_modules/esbuild"));
const dir = fs.mkdtempSync(path.resolve("../scope-browser-"));

async function main() {
  const build = await esbuild.build({
    stdin: { contents: `
      import axios from 'axios';
      axios.defaults.adapter = config => window.deliver(config);
      window.fetch = async () => ({ok:true});
      import('./src/main.tsx');
    `, resolveDir: process.cwd() },
    bundle: true, write: false, minify: true, jsx:"automatic", loader:{".css":"empty"},
    define: {"import.meta.env": JSON.stringify({MODE:"testing", VITE_DESKTOP_EVIDENCE_BASE_URL:"https://storage.invalid/bucket/", VITE_API_URL:"http://127.0.0.1:1",
      VITE_CLERK_PUBLISHABLE_KEY:"synthetic"})},
    plugins: [{name:"identity", setup(b) {
      b.onResolve({filter:/^@clerk\/clerk-react$/},()=>({namespace:"fixture",path:"clerk"}));
      b.onLoad({filter:/.*/,namespace:"fixture"},()=>({resolveDir:process.cwd(),contents:`
        import React from 'react';
        import {useQEMS} from './src/context/QEMSContext';
        import {useQueryClient} from '@tanstack/react-query';
        const Auth = React.createContext(null);
        export function ClerkProvider({children}) {
          const [value,set] = React.useState(window.identity);
          window.changeIdentity = (user, version) => { window.identify(user, version); set(window.identity); };
          return React.createElement(Auth.Provider, {value}, children);
        }
        export const useAuth = () => React.useContext(Auth);
        export const useClerk = () => window.provider;
        export const SignedIn = ({children}) => useAuth().isSignedIn ? children : null;
        export const SignedOut = ({children}) => useAuth().isSignedIn ? null : children;
        export function UserButton() {
          const value = useQEMS(), cache = useQueryClient();
          React.useLayoutEffect(() => { window.workspace=value; window.cache=cache; });
          return React.createElement("button", {id:"leave",onClick:()=>window.changeIdentity(null)},"Leave");
        }
        export const SignIn = () => "Signed out";
        export const SignUp = SignIn;
        export const SignOutButton = ({children}) => children;
      `}));
    }}]
  });
  function fixture() {
    window.provider = {};
    window.calls = [];
    window.roles = {A:"System Administrator",B:"Frontline Employee"};
    window.identify = (user, version="") => {
      const sessionId = user && user+"-session"+version;
      window.identity = {userId:user, isLoaded:true, isSignedIn:!!user, sessionId};
      provider.user = user && {id:user};
      provider.session = user && {id:sessionId,status:"active",getToken:async () => user};
    };
    identify("one");
    window.deliver = async config => {
      const u=config.url, who=config.headers.Authorization.slice(7);
      const project = u.split("/")[2];
      calls.push({u,who,config,key:config.headers["Idempotency-Key"]});
      if (window.drop && config.method==="post") {
        window.drop=false;
        throw {isAxiosError:true, code:"ERR_NETWORK",config};
      }
      let data = [];
      if (u==="/auth/me") {
        data = {qems_user_id:"local-"+who, external_subject:who,qems_tenant_id:"tenant-"+who,
          project_roles:{...roles},accessible_projects:Object.keys(roles),roles:["System Administrator"],
          permissions:["MANAGE_PROJECT"],user_name:"person-"+who,can_create_project:!!window.createAllowed};
      } else if (u==="/projects" && config.method==="post") {
        const request=JSON.parse(config.data);
        if (!window.createAllowed || request.tenant_id!=="tenant-"+who || request.name!=="First") throw Error("scope");
        window.roles={A:"System Administrator"};
        data={id:"A",name:"First",tenant_id:request.tenant_id};
      } else if (u==="/projects") {
        data = Object.keys(roles).map(id=>({id,name:"workspace-"+id}));
      } else if (u.endsWith("/users")) {
        data = [{id:"local-"+who,project_role:roles[project],name:"person-"+who}];
      } else if (u.endsWith("/taxonomy")) data = {processes:{}};
      else if (u.endsWith("/quality-events")) {
        const row = {id:"row-"+project,title:"record-"+who+project,version:window.rowVersion||1,status:"Logged",employee_id:"local-"+who};
        data = config.method==="get" ? [row] : row;
      } else if (u==="/notifications") data=[{id:"note",title:"note-"+who+config.params.project_id,message:"inert"}];
      const bulk = u.endsWith("/bulk/") && config.method==="post";
      if (bulk) data={id:"inert-job",status:"pending",total_count:1,processed_count:0};
      if (u.endsWith("/evidence/doc/download")) data={download_url:window.objectUrl};
      if (u.endsWith("/rag/advise")) data={grounded:true,summary:"synthetic advice",
        rag_metrics:{},recommended_five_whys:["first","second","third"],probable_root_causes:[],
        preventive_solutions:[],corrective_actions:[],citations:[]};
      if (window.hold?.(config)) await new Promise(resolve=>window.release.push(resolve));
      if (window.deny?.(config)) throw {config,response:{status:window.code,data:{}}};
      return {data,status:bulk ? 202 : 200,headers:{},config};
    };
    window.release=[];
  }
  async function scenarios() {
    const wait = async f => {
      for (let i=0;i<180;i++) {
        if (f()) return;
        await new Promise(r=>setTimeout(r,10));
      }
      throw Error("timeout");
    };
    const step = n => document.body.dataset.step=n;
    const check = value => { if (!value) throw Error("assertion"); };
    const text = () => document.getElementById("root").textContent;
    const ready = (who,p) => window.workspace?.current() && workspace.events[0]?.title==="record-"+who+p &&
      workspace.notifications[0]?.title==="note-"+who+p && document.querySelector("header select")?.value===p;
    const switchTo = p => {
      const select = document.querySelector("header select");
      select.value=p;
      select.dispatchEvent(new Event("change",{bubbles:true}));
    };
    const resume = () => { window.hold=null; release.splice(0).forEach(r=>r()); };
    const pause = () => new Promise(r=>setTimeout(r,60));
    const focus = () => dispatchEvent(new Event("focus"));
    step(1);
    await wait(()=>ready("one","A"));
    await workspace.bulkAssign(["row-A"],"local-one");
    await wait(()=>text().includes("Bulk Assignment Queued"));
    await workspace.bulkUpdateStatus(["row-A"],"Under Review");
    await wait(()=>text().includes("Bulk Status Update Queued"));
    check(!text().includes("Bulk Assignment Complete") && !text().includes("Bulk Status Update Complete"));
    check(workspace.events[0]?.status==="Logged");
    check(calls.filter(call=>call.u.endsWith("/bulk/")).length===2);
    check(text().includes("Administration") && text().includes("person-one"));
    step(16);
    const eventKey={queryKey:[...workspace.scopeKey,"events"]};
    const original=workspace.events[0];
    workspace.setActiveSection("ROOT CAUSE");
    const why=()=>document.querySelector('input[placeholder^="Why did"]');
    await wait(()=>why());
    const button=label=>[...document.querySelectorAll("main button")].find(b=>b.textContent.includes(label));
    const setInput=(input,value)=>{
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(input,value);
      input.dispatchEvent(new Event("input",{bubbles:true}));
    };
    const inputs=()=>[...document.querySelectorAll('input[placeholder^="Why did"]')];
    inputs().slice(0,3).forEach((el,i)=>setInput(el,"draft "+i));
    await pause();
    const latest={...original,version:2,rca:{primaryCategory:"Process Gap",fiveWhys:["winner","two","three"]}};
    cache.setQueriesData(eventKey,[latest]);
    await wait(()=>workspace.events[0]?.version===2);
    check(why().value==="draft 0");
    step(17);
    const attempts=()=>calls.filter(x=>x.u.endsWith("/rca") && x.config.method==="post");
    button("Save & Bind").click();
    await pause();
    check(!attempts().length && why().value==="draft 0");
    button("Load latest RCA").click();
    await wait(()=>why().value==="winner");
    step(19);
    window.rowVersion=2;
    workspace.setSelectedEventId(original.id);
    workspace.setActiveSection("QUALITY EVENTS");
    await wait(()=>button("Root Cause (RCA)"));
    button("Root Cause (RCA)").click();
    await wait(()=>why()?.placeholder.includes("Level"));
    setInput(why(),"retained detail draft");
    await pause();
    check(why().value==="retained detail draft");
    check(!button("Save & Bind").disabled);
    window.rowVersion=3;
    window.code=409;
    window.deny=c=>c.url.endsWith("/rca");
    button("Save & Bind").click();
    await pause();
    await wait(()=>attempts().length===1);
    await wait(()=>calls.slice(calls.indexOf(attempts()[0])+1).some(x=>x.u.endsWith("/quality-events")));
    await wait(()=>workspace.events[0]?.version===3 && button("Load latest forms"));
    check(JSON.parse(attempts()[0].config.data).expected_version===2 && text().includes("Concurrent Modification"));
    check(attempts().length===1 && why().value==="retained detail draft" && !text().includes("RCA Saved"));
    check(button("Save & Bind").disabled);
    window.deny=null;
    window.rowVersion=1;
    button("Load latest forms").click();
    await wait(()=>!button("Load latest forms"));
    step(18);
    const other={...original,id:"other",version:7};
    cache.setQueriesData(eventKey,[latest,other]);
    workspace.setActiveSection("SOP ADVISOR");
    const generate=()=>button("Generate Grounded");
    const applyAdvice=()=>button("Apply to Event RCA");
    await wait(()=>generate());
    window.hold=c=>c.url.endsWith("/rag/advise");
    generate().click();
    await wait(()=>release.length===1);
    const advisorPicker=document.querySelector('option[value="other"]').parentElement;
    check(advisorPicker.value===original.id);
    check(JSON.parse(calls.filter(x=>x.u.endsWith("/rag/advise")).at(-1).config.data).event_id===original.id);
    advisorPicker.value=other.id;
    advisorPicker.dispatchEvent(new Event("change",{bubbles:true}));
    await wait(()=>workspace.selectedEventId===other.id);
    resume();
    await pause();
    check(!text().includes("synthetic advice") && !applyAdvice());
    step(20);
    generate().click();
    await wait(()=>applyAdvice());
    cache.setQueriesData(eventKey,[latest,{...other,version:8}]);
    await wait(()=>workspace.events[1]?.version===8 && !applyAdvice());
    check(attempts().length===1);
    generate().click();
    await wait(()=>applyAdvice());
    applyAdvice().click();
    await wait(()=>attempts().length===2);
    check(attempts()[1].u.endsWith("/other/rca") && JSON.parse(attempts()[1].config.data).expected_version===8);
    await pause();
    workspace.setSelectedEventId(null);
    cache.setQueriesData(eventKey,[original]);
    workspace.setActiveSection("COMMAND CENTER");
    await wait(()=>workspace.activeSection==="COMMAND CENTER");
    step(1);
    // Exercise Chromium FileLists without touching the OS clipboard or disk.
    let notices=0;
    window.qems={notifications:{show:async (...args)=>{if (!args.length) notices++;}}};
    workspace.setIsNewErrorModalOpen(true);
    const picker=()=>document.querySelector('input[type=file][multiple]');
    await wait(()=>picker());
    await pause();
    const chosen=new DataTransfer(), pasted=new DataTransfer();
    chosen.items.add(new File(["fixture"],"chosen.txt",{type:"text/plain"}));
    picker().files=chosen.files;
    picker().dispatchEvent(new Event("change",{bubbles:true}));
    pasted.items.add(new File(["fixture"],"paste.png",{type:"image/png"}));
    dispatchEvent(new ClipboardEvent("paste",{clipboardData:pasted}));
    await wait(()=>text().includes("chosen.txt") && text().includes("paste.png"));
    check(notices===2);
    const open=(inline,name="inert.txt")=>workspace.api.evidenceApi.open("row-A","doc",name,inline,workspace.current);
    window.objectUrl="https://storage.invalid/bucket/tenant/test/project/B/event/row-A/evidence/doc/blob?fixture";
    check(await open(true).then(()=>false,()=>true));
    window.objectUrl=objectUrl.replace("/B/","/A/");
    const priorFetch=window.fetch, priorClick=HTMLAnchorElement.prototype.click;
    const saved=[];
    let fetches=0, downloadSignal, finishResponse;
    let reply=()=>new Response("inert");
    window.fetch=async (url,opts)=>{
      check(url===objectUrl && opts.credentials==="omit" && opts.redirect==="error" &&
        opts.cache==="no-store" && opts.referrerPolicy==="no-referrer");
      check(opts.signal instanceof AbortSignal && !opts.signal.aborted);
      downloadSignal=opts.signal;
      fetches++;
      return reply();
    };
    HTMLAnchorElement.prototype.click=function(){
      check(this.href.startsWith("blob:"));
      saved.push(this.download);
    };
    const rejects=async (operation,message)=>check(await operation.then(()=>false,error=>error.message===message));
    for (const name of ["../bad.txt","file.exe","CON .pdf","LPT\u00B2.txt","CONOUT$.txt",
        'bad<name>.txt','bad"name.txt',"bad|name.txt","bad?name.txt","bad*name.txt"]) {
      await rejects(open(false,name),"Invalid evidence filename");
    }
    check(fetches===0 && saved.length===0);
    await open(false,"Case evidence (1).PDF");
    check(saved.length===1 && saved[0]==="Case evidence (1).PDF");

    const limit=25*1024*1024;
    reply=()=>new Response("declared oversize",{headers:{"Content-Length":String(limit+1)}});
    await rejects(open(false),"Download unavailable");
    check(saved.length===1);
    reply=()=>new Response("partial",{status:206});
    await rejects(open(false),"Download unavailable");
    reply=()=>new Response("failed",{status:403});
    await rejects(open(false),"Download unavailable");
    const chunk=new Uint8Array(1024*1024);
    for(const declaredLength of [null,"1"]){
      let pulled=0, cancelled=false;
      reply=()=>new Response(new ReadableStream({
        pull(controller){
          pulled++;
          controller.enqueue(chunk);
          if(pulled===30) controller.close();
        },
        cancel(){cancelled=true;}
      }),{headers:declaredLength===null ? {} : {"Content-Length":declaredLength}});
      await rejects(open(false),"Download too large");
      check(cancelled && pulled>=26 && pulled<30 && saved.length===1);
    }
    reply=()=>new Response(new Uint8Array(limit),{headers:{"Content-Length":String(limit)}});
    await open(false);
    check(saved.length===2 && saved[1]==="inert.txt");
    reply=()=>new Promise(resolve=>{finishResponse=resolve;});
    const lateDownload=open(false);
    await wait(()=>finishResponse);
    await open(true);
    check(document.querySelector("dialog iframe")?.getAttribute("sandbox")==="");
    delete window.qems;
    const old=workspace, oldCache=cache;
    check(oldCache.getQueryCache().getAll().every(q=>old.scopeKey.every((v,i)=>q.queryKey[i]===v)));
    step(2);
    window.hold=c=>c.url==="/projects/A/quality-events";
    const read=oldCache.invalidateQueries({queryKey:[...old.scopeKey,"events"]});
    const write=old.addQualityEvent({title:"inert"}).then(()=>false,()=>true);
    await wait(()=>release.length===2);
    check(oldCache.getMutationCache().getAll().every(m=>old.scopeKey.every((v,i)=>m.options.mutationKey[i]===v)));
    switchTo("B");
    await wait(()=>ready("one","B"));
    check(downloadSignal.aborted);
    finishResponse(new Response("late response"));
    await lateDownload;
    check(saved.length===2);
    window.fetch=priorFetch;
    HTMLAnchorElement.prototype.click=priorClick;
    check(!old.current() && !text().includes("Administration") && workspace.currentRole==="Frontline Employee");
    check(!document.querySelector("dialog iframe"));
    check(!text().includes("chosen.txt") && !text().includes("paste.png"));
    check(!oldCache.getQueryCache().getAll().length && !oldCache.getMutationCache().getAll().length);
    resume(); await read; check(await write);
    check(ready("one","B") && !calls.some(x=>x.u.includes("/B/") && x.config.method==="post"));
    check(!oldCache.getQueryCache().getAll().length);
    step(3);
    const retired=workspace;
    const before=calls.length;
    let finish;
    provider.session.getToken=()=>new Promise(r=>{finish=r});
    const pending=retired.api.bulkApi.submitAssignJob(["row"],"target").then(()=>false,()=>true);
    await wait(()=>finish);
    window.hold=c=>c.url==="/auth/me";
    changeIdentity("two");
    await wait(()=>release.length && text().includes("Checking account"));
    check(!text().includes("person-one"));
    finish("one"); check(await pending);
    check(!calls.slice(before).some(c=>c.u.includes("bulk")));
    resume(); await wait(()=>ready("two","A"));
    check(!retired.current() && !text().includes("person-one"));
    check(await retired.api.aiApi.classify({}).then(()=>false,()=>true));
    step(4);
    window.hold=c=>c.url.endsWith("download");
    const later=workspace.api.reportsApi.downloadTemplateCsv("A","inert","file").then(()=>false,()=>true);
    await wait(()=>release.length);
    roles.A="Frontline Employee"; focus();
    await wait(()=>ready("two","A") && workspace.currentRole==="Frontline Employee");
    check(!text().includes("Administration") && !workspace.hasPermission("EDIT_QUALITY_EVENT"));
    resume(); check(await later);
    step(5);
    window.roles={}; focus();
    await wait(()=>text().includes("approve access"));
    check(!workspace.current() && !text().includes("person-two") && !text().includes("Create Project"));
    window.createAllowed=true; focus();
    await wait(()=>text().includes("Create Project"));
    const input=document.querySelector('input[aria-label="Project name"]');
    input.value="First"; input.form.requestSubmit();
    await wait(()=>ready("two","A") && workspace.currentRole==="System Administrator");
    check(calls.filter(c=>c.u==="/projects" && c.config.method==="post").length===1);
    window.createAllowed=false; window.roles={A:"QA Manager",B:"Frontline Employee"};
    focus(); await wait(()=>ready("two","A") && workspace.currentRole==="QA Manager");
    step(6);
    window.code=401; window.deny=c=>c.url==="/notifications";
    await workspace.api.notificationsApi.getNotifications().catch(()=>{});
    await wait(()=>text().includes("sign in again"));
    check(!text().includes("person-two") && !cache.getQueryCache().getAll().length);
    window.deny=null; focus(); await wait(()=>ready("two","A"));
    step(7);
    dispatchEvent(new Event("pagehide"));
    check(!text().includes("person-two") && !workspace.current());
    window.hold=c=>c.url==="/auth/me";
    dispatchEvent(new Event("pageshow"));
    await wait(()=>release.length && text().includes("Checking account"));
    resume(); await wait(()=>ready("two","A"));
    document.querySelector("#leave").click();
    await wait(()=>text().includes("Signed out"));
    dispatchEvent(new PopStateEvent("popstate"));
    await pause();
    check(!workspace.current() && !text().includes("person-two"));
    step(8);
    window.hold=c=>c.url==="/auth/me";
    changeIdentity("one"); await wait(()=>release.length);
    window.hold=null; changeIdentity("two"); await wait(()=>ready("two","A"));
    resume(); await pause();
    check(ready("two","A") && !text().includes("person-one"));
    step(9);
    const earlier=workspace;
    window.hold=c=>c.url==="/auth/me";
    changeIdentity("two","renewed");
    await wait(()=>release.length && text().includes("Checking account"));
    check(!earlier.current() && !text().includes("person-two"));
    resume(); await wait(()=>ready("two","A"));
    check(workspace.scopeKey.includes("two-sessionrenewed"));
    step(10);
    const key=workspace.scopeKey;
    roles.A="Frontline Employee";
    await cache.invalidateQueries({queryKey:[...key,"projectUsers"]});
    await wait(()=>text().includes("approve access"));
    check(!workspace.current() && !cache.getQueryCache().getAll().length);
    focus(); await wait(()=>ready("two","A"));
    step(11);
    const owner=workspace;
    window.hold=c=>c.url.endsWith("/evidence") || c.url==="/ai/ask";
    const late=[owner.api.evidenceApi.upload("id",new File(["example"],"inert.txt")),
      owner.api.aiApi.qualityCopilot({prompt:"inert"})].map(p=>p.then(()=>false,()=>true));
    await wait(()=>release.length===2);
    switchTo("B"); await wait(()=>ready("two","B"));
    resume(); check((await Promise.all(late)).every(Boolean));
    const upload=calls.find(x=>x.u.endsWith("/evidence"));
    check(upload.u==="/projects/A/quality-events/id/evidence" && upload.config.signal.aborted);
    check(calls.find(x=>x.u==="/ai/ask").config.params.project_id==="A");
    step(12);
    window.code=403; window.deny=c=>c.url.endsWith("/quality-events");
    await workspace.api.eventsApi.getEvents().catch(()=>{});
    await wait(()=>text().includes("approve access"));
    check(!text().includes("person-two"));
    step(13);
    window.deny=null; focus(); await wait(()=>ready("two","B"));
    const prior=workspace;
    window.hold=c=>c.url.endsWith("/messages");
    const sending=prior.addDiscussionMessage("row-B","private").then(()=>false,()=>true);
    await wait(()=>release.length);
    changeIdentity("one");
    await wait(()=>ready("one","A"));
    resume(); check(await sending);
    check(!text().includes("private") && !text().includes("person-two"));
    const posted=calls.filter(c=>c.u.endsWith("/messages") && c.config.method==="post");
    check(posted.length===1 && posted[0].who==="two" && posted[0].u.includes("/projects/B/"));
    step(14);
    window.drop=true;
    const start=calls.length;
    await workspace.api.eventsApi.createEvent({title:"retry"});
    await workspace.api.eventsApi.createEvent({title:"retry"});
    const writes=calls.slice(start).filter(c=>c.config.method==="post");
    check(writes.length===3 && writes[0].key && writes[0].key===writes[1].key &&
          writes[0].config.data===writes[1].config.data && writes[2].key!==writes[1].key);
    step(15);
    window.code=409;
    window.deny=c=>c.method==="patch";
    const count=calls.length;
    check(await workspace.updateQualityEvent("row-A",{title:"stale"}).then(()=>false,()=>true));
    await wait(()=>calls.slice(count).some(c=>c.config.method==="get" && c.u.endsWith("/quality-events")));
    check(calls.slice(count).filter(c=>c.config.method==="patch").length===1);
    document.body.textContent="pass";
    delete document.body.dataset.step;
  }
  const page = path.join(dir,"test.html");
  fs.writeFileSync(page, `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'"><body><div id="root"></div><script>
    (${fixture})();${build.outputFiles[0].text.replaceAll("</script", "<\\/script")}
    (${scenarios})().catch(()=>document.body.dataset.failed="true");
  </script></body>`);
  const chrome=path.join(process.env.ProgramFiles,"Google/Chrome/Application/chrome.exe");
  const result=spawnSync(chrome,["--headless","--disable-background-networking","--disable-sync",
    "--no-first-run","--no-default-browser-check","--disable-extensions","--host-resolver-rules=MAP * ~NOTFOUND",
    "--user-data-dir="+path.join(dir,"profile"),"--virtual-time-budget=12000","--dump-dom",
    require("node:url").pathToFileURL(page).href],{encoding:"utf8",timeout:45000,maxBuffer:10000000,windowsHide:true});
  if (result.status!==0 || !result.stdout.includes("<body>pass</body>"))
    throw Error("Private session check failed at "+result.stdout.match(/data-step="(\d+)"/)?.[1]);
  console.log("Private session checks passed");
}
main().catch(error=>{ console.error(error.message); process.exitCode=1; });
