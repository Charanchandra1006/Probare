import { useEffect, useState } from "react";
import { siteConfig } from "../../../site.config";
import { ArrowRight } from "lucide-react";

type HeroStage = "connected" | "logged" | "verified" | "grounded" | "sla";

export function Hero({ onNavigate }: { onNavigate?: (path: string) => void }) {
  const [stage, setStage] = useState<HeroStage>("connected");

  useEffect(() => {
    const stages: HeroStage[] = [
      "connected",
      "logged",
      "verified",
      "grounded",
      "sla",
    ];
    let idx = 0;
    const interval = setInterval(() => {
      idx = (idx + 1) % stages.length;
      setStage(stages[idx]);
    }, 2200);
    return () => clearInterval(interval);
  }, []);

  return (
    <section className="relative pt-48 pb-32 flex flex-col items-center">
      <div className="relative z-10 max-w-[1200px] mx-auto px-5 sm:px-10 w-full flex flex-col items-center text-center">
        <div className="text-accent text-sm md:text-base font-bold tracking-[0.3em] uppercase mb-6 flex gap-3">
          <span>Proactive.</span>
          <span>Precise.</span>
          <span>Quality.</span>
        </div>

        <h1 className="text-gradient mb-10 max-w-[1000px] font-medium">
          Quality Control, <br /> Zero Compromise.
        </h1>

        <p className="text-xl md:text-2xl text-text-muted max-w-[700px] mb-14 font-medium leading-relaxed tracking-tight">
          Every quality error, from first flag to lasting fix.{" "}
          {siteConfig.productName} keeps every case on the clock, on the record,
          and on the way to a real fix.
        </p>

        <div className="flex flex-col items-center gap-5 mb-28">
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <a
              href="/register"
              onClick={(e) => {
                if (onNavigate) {
                  e.preventDefault();
                  onNavigate("/register");
                }
              }}
              className="h-14 sm:h-16 px-9 sm:px-10 rounded-full bg-white text-black text-lg sm:text-xl font-medium flex items-center justify-center gap-3 transition-all duration-300 hover:scale-105 hover:shadow-glow active:scale-95 shadow-[0_0_80px_-20px_rgba(255,255,255,0.7)]"
            >
              Get started
              <ArrowRight size={20} className="text-black" />
            </a>
            <a
              href="/login"
              onClick={(e) => {
                if (onNavigate) {
                  e.preventDefault();
                  onNavigate("/login");
                }
              }}
              className="h-14 sm:h-16 px-9 sm:px-10 rounded-full border border-white/20 bg-white/5 hover:bg-white/10 text-white text-lg sm:text-xl font-medium flex items-center justify-center backdrop-blur-md transition-all duration-300 hover:scale-105 active:scale-95"
            >
              Log in
            </a>
          </div>
          <a
            href={siteConfig.downloadUrl}
            className="text-sm font-medium text-text-muted hover:text-white transition-colors underline decoration-white/20 underline-offset-4 hover:decoration-white/60"
          >
            or download the Windows desktop app (v{siteConfig.version})
          </a>
        </div>

        <div className="w-full max-w-[1100px] mx-auto perspective-app">
          <div className="glass rounded-2xl p-2 relative shadow-2xl">
            <div className="bg-surface rounded-xl border border-white/10 overflow-hidden flex flex-col relative shadow-[0_0_100px_-20px_rgba(45,212,191,0.12)]">
              <div className="h-12 border-b border-white/10 flex items-center px-4 sm:px-6 justify-between bg-surface-elevated/80 backdrop-blur-md gap-4">
                <div className="flex gap-2 shrink-0">
                  <div className="w-3 h-3 rounded-full bg-white/15" />
                  <div className="w-3 h-3 rounded-full bg-white/15" />
                  <div className="w-3 h-3 rounded-full bg-white/15" />
                </div>

                <div className="hidden sm:flex items-center px-4 py-1 rounded-full bg-white/5 border border-white/5 text-xs text-text-muted font-medium">
                  Probare Enterprise &middot; Command Center
                </div>

                <div
                  className={`px-3.5 py-1 rounded-full border text-[11px] font-semibold uppercase tracking-widest transition-all duration-500 flex items-center gap-2 shrink-0 ${
                    stage === "connected"
                      ? "border-accent/30 text-accent bg-accent/10"
                      : stage === "logged"
                        ? "border-white/20 text-white bg-white/5"
                        : stage === "verified"
                          ? "border-accent/30 text-accent bg-accent/10"
                          : stage === "grounded"
                            ? "border-white/25 text-white bg-white/10"
                            : "border-white/20 text-white bg-surface"
                  }`}
                >
                  {stage === "connected" && (
                    <span className="w-1.5 h-1.5 rounded-full bg-accent animate-pulse" />
                  )}
                  {stage === "connected"
                    ? "Connected · 42ms"
                    : stage === "logged"
                      ? "Logged (QE-10025)"
                      : stage === "verified"
                        ? "Evidence Verified (SHA-256)"
                        : stage === "grounded"
                          ? "SOP Advisor Grounded"
                          : "SLA Active"}
                </div>
              </div>

              <div className="relative bg-[#FAF9F6]">
                <img
                  src="./screenshots/command-center.webp"
                  alt="Probare Enterprise Command Center showing the quality events priority queue, SLA compliance status, and live sync indicator"
                  width={1024}
                  height={489}
                  className="w-full h-auto block select-none brightness-[0.97]"
                />
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
