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
      export function renderAuth(node) {
        createRoot(node).render(React.createElement(React.Fragment, null,
          React.createElement(Login), React.createElement(Register)));
      }
      export function renderRoster(node) {
        createRoot(node).render(React.createElement(QueryClientProvider, {client:new QueryClient()},
          React.createElement(Administration)));
      }
      export { authApi } from "./src/services/api/auth";
      export { aiApi } from "./src/services/api/ai";
      export { apiClient, setActiveProjectId } from "./src/services/api/client";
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
          contents: "export const useQEMS = () => ({addToast: () => {}})"
        }));
      }
    }],
    define: {"import.meta.env": JSON.stringify({MODE:"testing",VITE_API_URL:"http://127.0.0.1:1"})}
  });
  const page = path.join(dir, "test.html");
  fs.writeFileSync(page, `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'"><body>pending<script>
    ${bundle.outputFiles[0].text}
    (async () => {
      window.calls = [];
      client.apiClient.defaults.adapter = async config => {
        calls.push(config.params.project_id);
        return {data:{}, status:200, headers:{}, config};
      };
      for (const fn of Object.values(client.aiApi)) {
        client.setActiveProjectId("project-A");
        await fn({});
        client.setActiveProjectId("");
        try { await fn({}); return; } catch (err) { if (!err.message.includes("Select a project")) return; }
        client.setActiveProjectId("project-B");
        await fn({});
      }
      if (calls.join() !== Array(4).fill("project-A,project-B").join()) return;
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
      await waitFor(() => button("User Management & RBAC"));
      button("User Management & RBAC").click();
      await waitFor(() => root.querySelector('option[value="member"]'));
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
      const authNode=document.createElement("div");
      document.body.appendChild(authNode);
      client.renderAuth(authNode);
      await waitFor(() => window.login && window.signup);
      if (window.login.signUpUrl !== "/register" || window.signup.signInUrl !== "/login" ||
          window.signup.forceRedirectUrl !== "/" || !authNode.textContent.includes("administrator must approve")) return;
      if (!unexpected.length) document.body.textContent = "pass";
    })();
  </script>`);
  const chrome = path.join(process.env.ProgramFiles, "Google/Chrome/Application/chrome.exe");
  const result = spawnSync(chrome, ["--headless", "--disable-background-networking", "--disable-sync",
    "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND",
    "--user-data-dir=" + path.join(dir, "profile"), "--virtual-time-budget=3500", "--dump-dom", require("node:url").pathToFileURL(page).href],
    { encoding: "utf8", timeout: 30000, windowsHide: true });
  if (result.status !== 0 || !result.stdout.includes("<body>pass</body>")) throw Error("Browser check failed");
  console.log("Clerk redirect props, account denial/retry, 4 AI journeys and roster grant/switch passed without tenant directory access");
}
main().catch(() => { console.error("Browser check failed"); process.exitCode = 1; });
