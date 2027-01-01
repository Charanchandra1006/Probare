// Test the actual compiled main and preload with inert IPC and no file access.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const handlers = new Map();
const files = [];
let bridge;
const electron = {
  ipcMain: { handle: (key, handler) => handlers.set(key, handler) },
  ipcRenderer: { invoke: async (key, ...args) => handlers.get(key)({}, ...args) },
  contextBridge: { exposeInMainWorld: (name, value) => { assert.equal(name, "qems"); bridge = value; } },
  app: { isPackaged:false, on() {}, whenReady:()=>({then:fn=>fn()}), getPath:()=>"inert" },
  BrowserWindow: class {
    webContents = { openDevTools() {} };
    on() {}
    loadURL() {}
  }
};
function load(file) {
  const code = fs.readFileSync(path.resolve("dist-electron",file),"utf8");
  vm.runInNewContext(code, {
    __dirname:"inert", exports:{}, module:{exports:{}},
    require: id => {
      if (id === "electron") return electron;
      if (id === "path") return path;
      if (id === "fs") return new Proxy({}, {get:(_, op)=>()=>{ files.push(op); throw Error("Unexpected storage"); }});
      throw Error("Unexpected import");
    }
  },{timeout:3000});
}
async function main() {
  load("main.cjs");
  load("preload.cjs");
  const legacy = {tenant_id:"tenant",user_id:"other",projects:["A"],roles:["System Administrator"]};
  for (const call of [bridge.auth.getSession,bridge.auth.saveSession,bridge.auth.clearSession,
                      bridge.db.createError,bridge.db.updateError,bridge.db.getErrors]) {
    await assert.rejects(call(legacy,"synthetic","inert"),/verified account and project ownership/);
  }
  assert.deepEqual(files,[]);
  assert.equal(typeof bridge.clipboard.readImage,"function");
  assert.equal(typeof bridge.files.open,"function");
  console.log("Six unbound storage IPC actions denied without file access");
}
main().catch(e=>{console.error(e.message); process.exitCode=1;});
