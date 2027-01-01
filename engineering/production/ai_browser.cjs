// Run in the clean offline frontend snapshot. No API connections or existing profiles.
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const esbuild = require(path.resolve("node_modules/esbuild"));
const dir = fs.mkdtempSync(path.resolve("../ai-browser-"));

async function main() {
  const bundle = await esbuild.build({
    stdin: { contents: `
      import React from "react";
      import { createRoot } from "react-dom/client";
      import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
      import { Administration } from "./src/components/admin/Administration";
      import { Login } from "./src/components/auth/Login";
      import { Register } from "./src/components/auth/Register";
      import { CalibrationCenter } from "./src/components/calibration/CalibrationCenter";
      import { ReportsAudits } from "./src/components/reports/ReportsAudits";
      export function renderDerived(node, report=false) {
        createRoot(node).render(React.createElement(QueryClientProvider, {client:new QueryClient()},
          React.createElement(report ? ReportsAudits : CalibrationCenter)));
      }
      export function renderAuth(node) {
        createRoot(node).render(React.createElement(React.Fragment, null,
          React.createElement(Login), React.createElement(Register)));
      }
      export function renderRoster(node) {
        createRoot(node).render(React.createElement(QueryClientProvider, {client:new QueryClient()},
          React.createElement(Administration)));
      }
      import { authApi as auth, createClient } from "./src/services/api";
      export { workspaceApi } from "./src/services/api/workspace";
      export const apiClient = createClient({current:()=>true, token:async()=>"synthetic"},
        new AbortController().signal, ()=>{});
      export const authApi = auth(apiClient);

    `, resolveDir: process.cwd() },
    globalName: "client", bundle: true, write: false, minify: true,
    plugins: [{
      name: "inert-session",
      setup(build) {
        build.onResolve({filter: /^@clerk\/clerk-react$/}, () => ({path:"clerk",namespace:"stub"}));
        build.onLoad({filter: /.*/,namespace:"stub"}, () => ({
          contents: "export function SignIn(p){window.login=p;return null} export function SignUp(p){window.signup=p;return null}"
        }));
        build.onResolve({ filter: /QEMSContext$/ }, () => ({ path: "session", namespace: "test" }));
        build.onLoad({ filter: /.*/, namespace: "test" }, () => ({
          contents: "export const useQEMS = () => ({...window.base, ...window.fixture})"
        }));
      }
    }],
    define: {"import.meta.env": JSON.stringify({MODE:"testing",VITE_API_URL:"http://127.0.0.1:1"})}
  });
  const page = path.join(dir, "test.html");
  fs.writeFileSync(page, `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'"><body>pending<script>
    ${bundle.outputFiles[0].text}
    (async () => {
      document.body.dataset.step="0";
      window.calls = [];
      client.apiClient.defaults.adapter = async config => {
        calls.push(config.params.project_id);
        return {data:{}, status:200, headers:{}, config};
      };
      const bind = id => client.workspaceApi(client.apiClient, id);
      for (const method of Object.keys(bind("project-A").aiApi)) {
        await bind("project-A").aiApi[method]({});
        try { bind(""); return; } catch (err) { if (!err.message.includes("Select a project")) return; }
        await bind("project-B").aiApi[method]({});
      }
      window.base = {api:bind("A"),scopeKey:["test"],current:()=>true,addToast:()=>{},refreshAccess:()=>{},
        sessionData:{project_roles:{A:"System Administrator",B:"System Administrator"},can_create_project:true}};
      if (calls.join() !== Array(4).fill("project-A,project-B").join()) return;
      document.body.dataset.step="1";
      const authCalls = [];
      window.Clerk = {session:{getToken:async () => "synthetic"}};
      client.apiClient.defaults.adapter = async config => {
        authCalls.push(config.url);
        if (config.headers.Authorization !== "Bearer synthetic") return {};
        if (authCalls.length === 1) throw {response:{status:403,data:{detail:"Review required"}},config};
        return {data:{qems_user_id:"approved", accessible_projects:[]}, status:200, headers:{}, config};
      };
      try { await client.authApi.getMe(); return; } catch (err) { if (err.response?.status !== 403) return; }
      if ((await client.authApi.getMe()).qems_user_id !== "approved" ||
          authCalls.join() !== "/auth/me,/auth/me") return;
      document.body.dataset.step="2";
      const posted = [];
      const unexpected = [];
      client.apiClient.defaults.adapter = async config => {
        let data = [];
        if (config.url === "/projects") data = [{id:"A",name:"First"}, {id:"B",name:"Second"}];
        else if (config.url === "/projects/A/users") data = [
          {id:"creator",name:"Creator",project_role:"System Administrator"},
          {id:"member",name:"Member",project_role:"Frontline Employee"}
        ];
        else if (config.url === "/projects/B/users") data = [];
        else if (config.url === "/admin/users/roles" && config.method === "post") posted.push(JSON.parse(config.data));
        else unexpected.push(config.url);
        return {data, status:200, headers:{}, config};
      };
      const root = document.createElement("div");
      document.body.appendChild(root);
      client.renderRoster(root);
      const button = name => [...root.querySelectorAll("button")].find(b => b.textContent.trim() === name);
      const change = (select, value) => {
        select.value = value;
        select.dispatchEvent(new Event("change", {bubbles:true}));
      };
      const waitFor = async predicate => {
        for (let i=0; i<80; i++) {
          if (predicate()) return;
          await new Promise(resolve => setTimeout(resolve, 10));
        }
        throw Error("timed out");
      };
      await waitFor(() => button("User Management & RBAC")?.disabled === false);
      button("User Management & RBAC").click();
      await waitFor(() => root.querySelector('option[value="member"]'));
      document.body.dataset.step="3";
      const [project,user,role] = root.querySelectorAll("select");
      if (user.querySelector('option[value="creator"]') || role.querySelector('option[value="System Administrator"]')) return;
      change(user,"member");
      change(role,"QA Auditor");
      button("Assign Role").click();
      await waitFor(() => posted.length === 1);
      const grant = posted[0];
      if (grant.user_id !== "member" || grant.project_id !== "A" || grant.role !== "QA Auditor") return;
      change(project,"B");
      await waitFor(() => !root.querySelector('option[value="member"]') && button("Assign Role").disabled);
      document.body.dataset.step="4";
      const authNode=document.createElement("div");
      document.body.appendChild(authNode);
      client.renderAuth(authNode);
      await waitFor(() => window.login && window.signup);
      if (window.login.signUpUrl !== "/register" || window.signup.signInUrl !== "/login" ||
          window.signup.forceRedirectUrl !== "/" || !authNode.textContent.includes("administrator must approve")) return;
      document.body.dataset.step="5";
      const paths = [];
      client.apiClient.defaults.adapter = async config => {
        paths.push([config.method,config.url,config.data && JSON.parse(config.data)]);
        let data = {};
        if (config.url === "/projects/A/reports/templates") data = [{id:"mine",name:"My register",columns:["status"]}];
        if (config.url.endsWith("/download")) data = new Blob(["Status"]);
        return {data,status:200,headers:{},config};
      };
      const makeNode = () => document.body.appendChild(document.createElement("div"));
      const find = (node,label) => [...node.querySelectorAll("button")].find(b => b.textContent.trim() === label);
      const fill = (node,value) => {
        Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node),"value").set.call(node,value);
        node.dispatchEvent(new Event("input",{bubbles:true}));
      };
      const session = {id:"session",sessionCode:"CAL-10001",title:"Fixture",scheduledDate:"2026-01-01",
        processArea:"Check",sampleCaseId:"GENERAL",status:"In Progress",
        participants:[{id:"me",name:"Self",role:"QA Auditor",score:null,submitted:false},
                       {id:"other",name:"Peer",role:"QA Auditor",score:null,submitted:true}]};
      const context = (id,role,review) => ({sessionData:{qems_user_id:id},activeProjectId:"A",
        projectUsers:[{id,project_role:role}],calibrations:[review],events:[],taxonomy:{},addToast:()=>{}});
      document.body.dataset.step="6";
      const setup = makeNode();
      window.fixture=context("lead","QA Manager",session);
      window.fixture.projectUsers.push({id:"one",project_role:"QA Auditor"},
        {id:"two",project_role:"QA Auditor"},{id:"excluded",project_role:"Frontline Employee"});
      client.renderDerived(setup);
      await waitFor(()=>find(setup,"Schedule Session"));
      find(setup,"Schedule Session").click();
      await waitFor(()=>find(setup,"Create Calibration Session"));
      if (setup.querySelectorAll('input[type="checkbox"]').length!==3) return;
      find(setup,"Create Calibration Session").click();
      await waitFor(()=>paths.length===1);
      const creation=paths.shift();
      if (creation[1]!=="/projects/A/calibrations" || creation[2].participantIds.join()!=="one,two") return;
      document.body.dataset.step="7";
      const own = makeNode();
      window.fixture=context("me","QA Auditor",session);
      client.renderDerived(own);
      await waitFor(()=>find(own,"Submit"));
      if (own.querySelector("select") || find(own,"Schedule Session") || own.textContent.includes("% Agreement")) return;
      fill(own.querySelector('input[type="number"]'),"0");
      find(own,"Submit").click();
      await waitFor(()=>paths.length===1);
      if (paths[0][1]!=="/projects/A/calibrations/session/participants/me/score" || paths[0][2].score!==0) return;
      document.body.dataset.step="8";
      const lead = makeNode();
      window.fixture=context("lead","QA Manager",{...session,canFacilitate:true,readyToReveal:true,
        participants:session.participants.map(p=>({...p,submitted:true}))});
      client.renderDerived(lead);
      await waitFor(()=>find(lead,"Finalize and reveal scores"));
      if (find(lead,"Submit") || lead.querySelector("textarea")) return;
      find(lead,"Finalize and reveal scores").click();
      await waitFor(()=>paths.length===2);
      if (paths[1][1]!=="/projects/A/calibrations/session/reveal") return;
      document.body.dataset.step="9";
      const done = makeNode();
      window.fixture=context("lead","QA Manager",{...session,canFacilitate:true,status:"Completed",revealed:true,
        finalCalibratedScore:40,scoreVariance:80,
        participants:session.participants.map((p,i)=>({...p,notes:"visible note",score:i*80,submitted:true}))});
      client.renderDerived(done);
      await waitFor(()=>done.querySelector("textarea"));
      if (!done.textContent.includes("40%") || !done.textContent.includes("visible note") || find(done,"Submit")) return;
      fill(done.querySelector("textarea"),"Aligned");
      find(done,"Save Decision").click();
      await waitFor(()=>paths.length===3);
      if (paths[2][0]!=="patch" || paths[2][1]!=="/projects/A/calibrations/session/consensus" ||
          JSON.stringify(paths[2][2])!==JSON.stringify({decisionRationale:"Aligned"})) return;
      document.body.dataset.step="10";
      const report = makeNode();
      window.fixture=context("owner","Frontline Employee",session);
      let downloaded = false;
      HTMLAnchorElement.prototype.click=function(){downloaded=this.download==="my-register.csv"};
      client.renderDerived(report,true);
      await waitFor(()=>find(report,"Download CSV"));
      if (find(report,"System Audit Trail")) return;
      find(report,"Download CSV").click();
      await waitFor(()=>downloaded);
      if (paths.length !== 5 || paths[4][1]!=="/projects/A/reports/templates/mine/download") return;
      if (!unexpected.length) { delete document.body.dataset.step; document.body.textContent = "pass"; }
    })();
  </script>`);
  const chrome = path.join(process.env.ProgramFiles, "Google/Chrome/Application/chrome.exe");
  const result = spawnSync(chrome, ["--headless", "--disable-background-networking", "--disable-sync",
    "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND",
    "--user-data-dir=" + path.join(dir, "profile"), "--virtual-time-budget=3500", "--dump-dom", require("node:url").pathToFileURL(page).href],
    { encoding: "utf8", timeout: 30000, windowsHide: true });
  if (result.status !== 0 || !result.stdout.includes("<body>pass</body>")) throw Error("Browser check failed at "+result.stdout.match(/data-step="(\d+)"/)?.[1]);
  console.log("Calibration creation, scoring, reveal, consensus, CSV, Clerk redirect props, account denial/retry, 4 AI journeys and roster grant/switch passed without tenant directory access");
}
main().catch(e => { console.error(e.message); process.exitCode = 1; });
