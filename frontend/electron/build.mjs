import { build } from "esbuild";
import { loadEnv } from "vite";

// Freeze only public origins at build time. Never read runtime environment
// variables to expand trust on a deployed desktop.
const env = loadEnv("production", process.cwd(), ["VITE_", "DESKTOP_AUTH_ORIGINS"]);
function httpsOrigin(value) {
  let url;
  try {
    url = new URL(value);
  } catch {
    throw Error("Invalid desktop origin");
  }
  if (url.protocol !== "https:" || url.username || url.password || url.port ||
      !/^[a-z0-9.-]+$/.test(url.hostname)) throw Error("Invalid desktop origin");
  return url.origin;
}
const auth = (env.DESKTOP_AUTH_ORIGINS || "").split(",").filter(Boolean).map(value => {
  if (httpsOrigin(value) !== value) throw Error("Expected an exact HTTPS origin");
  return value;
});
const key = env.VITE_CLERK_PUBLISHABLE_KEY;
let clerk = "";
if (key) {
  const host = Buffer.from(key.split("_").at(-1), "base64").toString("utf8");
  if (!/^[a-z0-9.-]+\$$/.test(host)) throw Error("Invalid Clerk host");
  clerk = httpsOrigin("https://" + host.slice(0,-1));
}
const api = env.VITE_API_URL?.startsWith("https:") ? httpsOrigin(env.VITE_API_URL) : "";
const storage = env.VITE_DESKTOP_EVIDENCE_BASE_URL || "";
if (storage && (!storage.startsWith(httpsOrigin(storage) + "/") ||
    !/^https:\/\/[a-z0-9.-]+\/(?:[\w-]+\/)*$/.test(storage))) {
  throw Error("Expected HTTPS evidence bucket prefix ending in a slash");
}
if (process.argv.includes("--release") && (!storage || !api || !clerk || !key.startsWith("pk_live_"))) {
  throw Error("Desktop release requires HTTPS API and production Clerk configuration");
}
for (const name of ["main","preload"]) {
  await build({
    entryPoints: [`electron/${name}.ts`], outfile: `dist-electron/${name}.cjs`,
    bundle: true, platform: "node", format: "cjs", external: ["electron","express"],
    define: { DESKTOP_POLICY: JSON.stringify({api,clerk,auth,storage}) }
  });
}
