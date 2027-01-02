import { randomUUID } from "node:crypto";
import { createServer } from "node:http";
import path from "node:path";
import { app, BrowserWindow, ipcMain, Notification } from "electron";
import express from "express";

declare const DESKTOP_POLICY: { storage: string; api: string; clerk: string; auth: string[] };
const { api, clerk, auth, storage } = DESKTOP_POLICY;
const challenge = "https://challenges.cloudflare.com";
const csp = [
  "default-src 'self'", "object-src 'none'", "base-uri 'none'", "frame-ancestors 'none'",
  "form-action 'self' " + [clerk,...auth].join(" "),
  `script-src 'self' ${clerk} ${challenge}`,
  `connect-src 'self' ${api} ${clerk} ${storage}`,
  `frame-src 'self' ${storage} ${clerk} ${challenge}`,
  "worker-src 'self' blob:", "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' https://fonts.gstatic.com", `img-src 'self' data: blob: https://img.clerk.com ${storage}`,
  `media-src 'self' blob: ${storage}`
].join("; ");

function webOrigin(value: string) {
  try {
    const url = new URL(value);
    if (!url.username && !url.password && ["http:", "https:"].includes(url.protocol)) return url.origin;
  } catch { /* deny invalid destinations */ }
  return null;
}

let active: { window: BrowserWindow; origin: string; nextNotice: number } | undefined;

ipcMain.handle("qems:notifications:show", (event, ...args: unknown[]) => {
  const owner = active;
  if (!owner || owner.window.isDestroyed() || args.length) throw Error("Denied");
  const contents = owner.window.webContents;
  if (event.sender !== contents || contents.isDestroyed() ||
      !event.senderFrame || event.senderFrame !== contents.mainFrame ||
      webOrigin(event.senderFrame.url) !== owner.origin ||
      webOrigin(contents.getURL()) !== owner.origin) throw Error("Denied");
  if (Date.now() < owner.nextNotice || !Notification.isSupported()) return;
  owner.nextNotice = Date.now() + 3000;
  try {
    new Notification({ title: "Probare", body: "Check your workspace for updates." }).show();
  } catch { /* The in-app toast remains available. */ }
});

function openWindow(origin: string, stop: () => void) {
  const win = new BrowserWindow({
    width: 1440, height: 900, minWidth: 1280, minHeight: 720,
    webPreferences: {
      nodeIntegration: false, contextIsolation: true, sandbox: true, webSecurity: true,
      webviewTag: false, devTools: !app.isPackaged,
      partition: "probare-" + randomUUID(),
      preload: path.join(__dirname, "preload.cjs"),
      additionalArguments: ["--probare-origin=" + origin]
    }
  });
  active = { window: win, origin, nextNotice: 0 };
  win.on("closed", () => {
    if (active?.window === win) active = undefined;
    stop();
  });
  const contents = win.webContents;
  contents.session.setPermissionCheckHandler(() => false);
  contents.session.setPermissionRequestHandler((_sender, _permission, respond) => respond(false));
  // Reports and evidence use local Blob downloads. Chromium owns the save dialog.
  contents.session.on("will-download", (event, item, source) => {
    const name = item.getFilename();
    if (active?.window !== win || source !== contents || contents.isDestroyed() ||
        webOrigin(contents.getURL()) !== origin || !item.getURL().startsWith("blob:" + origin + "/") ||
        name.length > 255 || /[<>:"/\\|?*]|\p{Cc}|\p{Cf}/u.test(name) ||
        /^(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9\u00B9\u00B2\u00B3]) *\./i.test(name) ||
        !/\.(pdf|png|jpe?g|webp|gif|csv|txt|docx?|xlsx|mp3|wav|m4a|ogg|webm|json)$/i.test(name)) {
      event.preventDefault();
    }
  });
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  function navigate(event: {url: string; isMainFrame: boolean; preventDefault(): void}) {
    const target = webOrigin(event.url);
    const allowed = event.isMainFrame ? [origin, clerk, ...auth] : [origin, clerk, challenge];
    const evidence = !event.isMainFrame && storage && target === webOrigin(storage) &&
      event.url.startsWith(storage) && new URL(event.url).href.startsWith(storage);
    if (!evidence && (!target || !allowed.includes(target))) event.preventDefault();
  }
  contents.on("will-navigate", navigate);
  contents.on("will-frame-navigate", navigate);
  contents.on("will-redirect", navigate);
  void win.loadURL(origin).catch(() => { if (!win.isDestroyed()) win.destroy(); });
}

function createWindow() {
  if (!app.isPackaged) {
    openWindow("http://localhost:5173", () => {});
    return;
  }
  const root = path.join(__dirname, "../dist");
  const site = express();
  site.disable("x-powered-by");
  let host = "";
  site.use((req, res, next) => {
    res.set({
      "Content-Security-Policy": csp, "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
      "X-Frame-Options": "DENY"
    });
    if (!host || req.headers.host !== host) return res.sendStatus(403);
    if (!["GET","HEAD"].includes(req.method)) return res.sendStatus(405);
    next();
  });
  site.use(express.static(root, { redirect: false, cacheControl: false }));
  site.get("*", (_req, res) => res.sendFile(path.join(root, "index.html"), { cacheControl: false }));
  site.use((_error: unknown, _req: express.Request, res: express.Response, _next: express.NextFunction) => {
    if (!res.headersSent) res.sendStatus(400);
    else res.end();
  });
  const server = createServer(site);
  function stop() {
    server.close();
    server.closeAllConnections();
  }
  server.on("error", () => { stop(); app.quit(); });
  server.listen(0, "127.0.0.1", () => {
    const address = server.address();
    if (!address || typeof address === "string") { stop(); app.quit(); return; }
    host = "127.0.0.1:" + address.port;
    openWindow("http://" + host, stop);
  });
}

app.whenReady().then(() => {
  createWindow();
  app.on("activate", () => { if (!active && !BrowserWindow.getAllWindows().length) createWindow(); });
});
app.on("window-all-closed", () => { if (process.platform !== "darwin") app.quit(); });
