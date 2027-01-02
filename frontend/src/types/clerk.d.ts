export {};

declare global {
  interface Window {
    Clerk?: any;
    qems?: import("../../electron/types").QEMSAPI;
  }
}
