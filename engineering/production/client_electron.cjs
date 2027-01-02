// Run from the isolated frontend snapshot. Actual bundles and HTTP, inert Electron.
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const http = require("node:http");
const dir = path.resolve("dist-electron");
const localRequire = require("node:module").createRequire(path.join(dir,"main.cjs"));

function load(file, electron, globals = {}) {
  const code = fs.readFileSync(path.join(dir,file+".cjs"),"utf8");
  vm.runInNewContext(code, {
    __dirname:dir, exports:{}, module:{exports:{}}, URL, Buffer, console,
    process, ...globals,
    require: id => id === "electron" ? electron : localRequire(id)
  },{timeout:3000});
}

async function run(available) {
  const handlers = new Map(), files = [], shown = [];
  const app = new EventEmitter();
  let win, ready, bridge, event, popup, quit = false;
  Object.assign(app, {
    isPackaged:true, quit(){quit=true;},
    whenReady:()=>Promise.resolve(),
    getPath(){ files.push("access"); throw Error("Unexpected storage"); }
  });
  const loaded = new Promise(resolve=>{ready=resolve;});
  const electron = {
    app,
    safeStorage:{isEncryptionAvailable:()=>available},
    ipcMain:{handle:(key,fn)=>handlers.set(key,fn)},
    ipcRenderer:{invoke:async (key,...args)=>handlers.get(key)(event,...args)},
    contextBridge:{exposeInMainWorld:(name,value)=>{assert.equal(name,"qems");bridge=value;}},
    Notification:class {
      static isSupported(){return true;}
      constructor(options){this.options=options;}
      show(){shown.push(this.options);}
    },
    BrowserWindow:class extends EventEmitter {
      constructor(options){
        super();
        win=this;
        this.prefs=options.webPreferences;
        this.webContents=Object.assign(new EventEmitter(),{
          mainFrame:{}, getURL(){return this.mainFrame.url;},
          setWindowOpenHandler(fn){popup=fn;},
          session:{on(key,fn){this[key]=fn;},setPermissionRequestHandler(fn){this.ask=fn;},setPermissionCheckHandler(fn){this.check=fn;}},
          isDestroyed:()=>false
        });
      }
      isDestroyed(){return false;}
      async loadURL(url){this.webContents.mainFrame.url=url;ready(url);}
      destroy(){this.emit("closed");}
    }
  };
  load("main",electron);
  let timer;
  const url=await Promise.race([loaded,new Promise((_,reject)=>{
    timer=setTimeout(()=>reject(Error("boot timeout")),5000);
  })]).finally(()=>clearTimeout(timer));
  const origin=new URL(url).origin;
  try {
    const sender=win.webContents, frame=sender.mainFrame;
    event={sender,senderFrame:frame};
    assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
    const prefs=win.prefs;
    assert.ok(prefs.sandbox && prefs.contextIsolation && prefs.webSecurity && !prefs.nodeIntegration);
    assert.ok(!prefs.partition.startsWith("persist:"));
    assert.equal(sender.session.check(),false);
    sender.session.ask(null,"clipboard-read",v=>assert.equal(v,false));
    const download=(name,href="blob:"+origin+"/fixture",source=sender)=>{
      let blocked=false;
      sender.session["will-download"]({preventDefault(){blocked=true;}},
        {getFilename:()=>name,getURL:()=>href},source);
      return !blocked;
    };
    assert.ok(download("report.csv") && download("evidence.png") && download("Case evidence (1).PDF"));
    for (const name of ["../outside.txt","C:\\bad.pdf","NUL.txt","file.exe","note.txt:stream",
        "LPT\u00B2.txt","CON .pdf","CONOUT$.txt",'bad<name>.txt','bad"name.txt',"bad|name.txt","bad?name.txt","bad*name.txt"]) {
      assert.ok(!download(name));
    }
    assert.ok(!download("inert.txt","https://foreign.invalid"));
    assert.ok(!download("inert.txt",undefined,{}));
    const preload=(main,href)=>load("preload",electron,{
      process:{isMainFrame:main,argv:prefs.additionalArguments}, location:new URL(href)
    });
    preload(false,url);
    preload(true,"https://foreign.invalid");
    assert.equal(bridge,undefined);
    preload(true,url);
    assert.deepEqual(Object.keys(bridge),["notifications"]);
    assert.deepEqual(Object.keys(bridge.notifications),["show"]);
    const key="qems:notifications:show";
    assert.deepEqual([...handlers.keys()],[key]);
    for(const action of ["db:getErrors","db:createError","db:updateError","auth:getSession",
        "auth:saveSession","auth:clearSession","files:open","files:save","clipboard:readImage",
        "window:minimize","window:maximize","window:close"]) {
      assert.equal(handlers.has("qems:"+action),false);
      await assert.rejects(electron.ipcRenderer.invoke("qems:"+action,{defaultPath:"../outside",token:"synthetic"}));
    }
    const deny=async (ev,...args)=>assert.rejects(async()=>handlers.get(key)(ev,...args),/Denied/);
    for(const ev of [{},{sender,senderFrame:null},{sender,senderFrame:{url}},{sender:{mainFrame:frame},senderFrame:frame}])
      await deny(ev);
    for(const value of [null,{},["x"],"x".repeat(100000),"../outside"]) await deny(event,value);
    await assert.rejects(async()=>bridge.notifications.show("spoof"));
    function allowed(name,url,isMainFrame=true){
      let prevented=false;
      sender.emit(name,{url,isMainFrame,preventDefault(){prevented=true;}});
      return !prevented;
    }
    for(const bad of ["file:///tmp/x","data:text/plain,x","javascript:void(0)","about:blank",
        "https://foreign.invalid","http://127.0.0.1:1",origin.replace("127.0.0.1","localhost"),
        origin.replace("://","://user@"),"blob:"+origin+"/x","malformed"]) {
      frame.url=bad;
      await deny(event);
      for(const name of ["will-navigate","will-frame-navigate","will-redirect"]) assert.ok(!allowed(name,bad));
      assert.equal(popup({url:bad}).action,"deny");
    }
    frame.url=url;
    const getURL=sender.getURL;
    sender.getURL=()=>"https://foreign.invalid";
    await deny(event);
    sender.getURL=getURL;
    assert.equal(shown.length,0);
    for (const target of ["https://phase0.invalid","https://identity.invalid"]) {
      assert.ok(allowed("will-navigate",target+"/sign-in"));
      assert.ok(!allowed("will-redirect",target+".foreign.invalid"));
      frame.url=target;
      await deny(event);
      assert.ok(allowed("will-redirect",origin+"/register"));
      frame.url=url;
    }
    assert.ok(allowed("will-frame-navigate","https://challenges.cloudflare.com/",false));
    assert.ok(!allowed("will-frame-navigate","https://foreign.invalid/",false));
    assert.ok(allowed("will-frame-navigate","https://storage.invalid/bucket/object",false));
    assert.ok(!allowed("will-frame-navigate","https://storage.invalid/bucket/object"));
    assert.ok(!allowed("will-frame-navigate","https://storage.invalid/other/object",false));
    assert.equal(popup({url}).action,"deny");
    await bridge.notifications.show();
    await bridge.notifications.show();
    assert.equal(shown.length,1);
    assert.equal(shown[0].body,"Check your workspace for updates.");
    const response=await fetch(origin+"/register");
    assert.equal(response.status,200);
    assert.match(await response.text(),/id="root"/);
    const csp=response.headers.get("content-security-policy");
    assert.match(csp,/frame-ancestors 'none'/);
    assert.match(csp,/script-src 'self' https:\/\/phase0\.invalid /);
    assert.doesNotMatch(csp,/unsafe-eval|script-src[^;]*unsafe-inline/);
    assert.equal((await fetch(origin,{method:"POST"})).status,405);
    assert.equal(response.headers.get("x-content-type-options"),"nosniff");
    assert.equal(response.headers.get("cache-control"),"no-store");
    await new Promise((resolve,reject)=>http.get(origin,{headers:{host:"foreign.invalid"}},res=>{
      assert.equal(res.statusCode,403);res.resume();resolve();
    }).on("error",reject));
    assert.equal(quit,false);
    assert.deepEqual(files,[]);
  } finally { win.destroy(); }
  await assert.rejects(async()=>handlers.get("qems:notifications:show")(event),/Denied/);
  await assert.rejects(fetch(origin));
}
(async()=>{
  await run(true);
  await run(false);
  console.log("Desktop IPC, navigation, headers, retention and shutdown passed");
})().catch(e=>{console.error(e.message);process.exitCode=1;});
