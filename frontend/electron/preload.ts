import { contextBridge, ipcRenderer } from "electron";
import type { QEMSAPI } from "./types";

const page = new URL(location.href);
if (process.isMainFrame && process.argv.includes("--probare-origin=" + location.origin) &&
    location.protocol === "http:" && !page.username && !page.password) {
  contextBridge.exposeInMainWorld("qems", {
    notifications: {
      show: async (...args: unknown[]) => {
        if (args.length) throw Error("Denied");
        await ipcRenderer.invoke("qems:notifications:show");
      }
    }
  } satisfies QEMSAPI);
}
