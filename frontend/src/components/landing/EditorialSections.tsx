import { useState } from 'react';
import {
  ArrowRight,
  Check,
  X,
  Menu,
  ShieldCheck,
  Lock,
  Database,
  FileCheck2,
  GitMerge,
  KeyRound,
  Monitor,
  Globe,
  Clock,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Download,
  Beaker,
} from 'lucide-react';
import { siteConfig } from '../../../site.config';
import releases from '../../../releases.json';
import { LogoIcon } from './Logo';

interface NavProps {
  onNavigate: (path: string) => void;
}

export function EditorialHeader({ onNavigate }: NavProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  const handleNav = (path: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    setMenuOpen(false);
    onNavigate(path);
  };

  return (
    <header className="sticky top-0 z-50 border-b border-[var(--pb-border)] bg-[#faf8f4]/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-5 sm:px-8">
        <a href="/" onClick={handleNav('/')} className="flex items-center gap-2.5 shrink-0">
          <LogoIcon className="h-7 w-7" />
          <span className="font-serif-display text-2xl font-normal leading-none text-[var(--pb-ink)]">
            {siteConfig.productName}.
          </span>
          {siteConfig.releaseStage === 'testing' && (
            <span className="hidden sm:inline-flex items-center rounded-full border border-[var(--pb-accent-border)] bg-[var(--pb-accent-soft)] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pb-accent)]">
              v{siteConfig.version}
            </span>
          )}
        </a>

        <nav aria-label="Primary navigation" className="hidden lg:flex items-center gap-7">
          <a href="#workflow" className="text-sm font-medium text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)] transition-colors">
            How it works
          </a>
          <a href="#features" className="text-sm font-medium text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)] transition-colors">
            Features
          </a>
          <a href="#architecture" className="text-sm font-medium text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)] transition-colors">
            Architecture
          </a>
          <a href="#security" className="text-sm font-medium text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)] transition-colors">
            Security
          </a>
          <a href="#download" className="text-sm font-medium text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)] transition-colors">
            Download
          </a>
          <a href="#faq" className="text-sm font-medium text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)] transition-colors">
            FAQ
          </a>
        </nav>

        <div className="hidden md:flex items-center gap-3 shrink-0">
          <a
            href="/login"
            onClick={handleNav('/login')}
            className="px-3 py-2 text-sm font-medium text-[var(--pb-ink)] hover:text-[var(--pb-accent)] transition-colors"
          >
            Log in
          </a>
          <a
            href="/register"
            onClick={handleNav('/register')}
            className="pb-btn-primary inline-flex h-9 items-center gap-1.5 rounded-lg px-4 text-sm font-medium"
          >
            Get started
            <ArrowRight size={14} />
          </a>
        </div>

        <button
          type="button"
          aria-label="Open navigation menu"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen(true)}
          className="md:hidden rounded-lg border border-[var(--pb-border)] bg-white p-2 text-[var(--pb-ink)]"
        >
          <Menu size={18} />
        </button>
      </div>

      {menuOpen && (
        <div className="fixed inset-0 z-50 flex flex-col bg-[#faf8f4] p-6 md:hidden">
          <div className="mb-10 flex items-center justify-between border-b border-[var(--pb-border)] pb-4">
            <div className="flex items-center gap-2">
              <LogoIcon className="h-7 w-7" />
              <span className="font-serif-display text-2xl text-[var(--pb-ink)]">{siteConfig.productName}.</span>
            </div>
            <button
              type="button"
              aria-label="Close navigation menu"
              onClick={() => setMenuOpen(false)}
              className="rounded-lg border border-[var(--pb-border)] bg-white p-2 text-[var(--pb-ink)]"
            >
              <X size={18} />
            </button>
          </div>
          <nav className="flex flex-col gap-5 text-lg font-medium text-[var(--pb-ink)]">
            <a href="#workflow" onClick={() => setMenuOpen(false)}>How it works</a>
            <a href="#features" onClick={() => setMenuOpen(false)}>Features</a>
            <a href="#architecture" onClick={() => setMenuOpen(false)}>Architecture</a>
            <a href="#security" onClick={() => setMenuOpen(false)}>Security</a>
            <a href="#download" onClick={() => setMenuOpen(false)}>Download</a>
            <a href="#faq" onClick={() => setMenuOpen(false)}>FAQ</a>
          </nav>
          <div className="mt-auto flex flex-col gap-3 pt-8">
            <a
              href="/register"
              onClick={handleNav('/register')}
              className="pb-btn-primary flex h-12 items-center justify-center gap-2 rounded-lg text-sm font-semibold"
            >
              Get started
              <ArrowRight size={16} />
            </a>
            <a
              href="/login"
              onClick={handleNav('/login')}
              className="pb-btn-secondary flex h-12 items-center justify-center rounded-lg text-sm font-semibold"
            >
              Log in
            </a>
          </div>
        </div>
      )}
    </header>
  );
}

export function EditorialHero({ onNavigate }: NavProps) {
  const handleNav = (path: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <section className="pt-16 pb-20 sm:pt-24 sm:pb-24 px-5 sm:px-8">
      <div className="mx-auto max-w-[1140px] text-center">
        <div className="inline-flex items-center gap-2 rounded-full border border-[var(--pb-border-strong)] bg-white px-3.5 py-1.5 shadow-2xs mb-7">
          <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
          <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--pb-ink-body)]">
            ISO 9001 &amp; Six Sigma QEMS &bull; Web &amp; Windows Desktop
          </span>
        </div>

        <h1 className="font-serif-display mx-auto max-w-[900px] text-5xl sm:text-6xl md:text-7xl leading-[1.03] font-normal text-[var(--pb-ink)] mb-6">
          Catch quality errors early. <br className="hidden sm:block" />
          <span className="italic text-[var(--pb-accent)]">Fix the root cause</span> for good.
        </h1>

        <p className="mx-auto max-w-[660px] text-base sm:text-lg leading-relaxed text-[var(--pb-ink-body)] mb-9">
          {siteConfig.productName} keeps every quality event on the clock, on the record, and on the way to a lasting fix—combining fast defect logging, employee right-of-reply arbitration, 5-Whys RCA, CAPA verification, blind calibration, and project-scoped SOP guidance.
        </p>

        <div className="flex flex-col sm:flex-row items-center justify-center gap-3.5 mb-5">
          <a
            href="/register"
            onClick={handleNav('/register')}
            className="pb-btn-primary inline-flex h-12 w-full sm:w-auto items-center justify-center gap-2 rounded-lg px-7 text-sm font-semibold"
          >
            Get started free
            <ArrowRight size={16} />
          </a>
          <a
            href="/login"
            onClick={handleNav('/login')}
            className="pb-btn-secondary inline-flex h-12 w-full sm:w-auto items-center justify-center gap-2 rounded-lg px-7 text-sm font-semibold"
          >
            Log in to workspace
          </a>
        </div>

        <div className="mb-14">
          <a
            href={siteConfig.downloadUrl}
            className="inline-flex items-center gap-2 text-xs sm:text-sm font-medium text-[var(--pb-ink-muted)] hover:text-[var(--pb-ink)] transition-colors"
          >
            <Download size={14} className="text-[var(--pb-accent)]" />
            Also on Windows 64-bit: Download installer v{siteConfig.version} ({siteConfig.fileSizeMB} MB) &rarr;
          </a>
        </div>

        {/* Browser-framed Product Preview */}
        <div className="pb-card mx-auto max-w-[1040px] overflow-hidden rounded-2xl text-left">
          <div className="flex items-center justify-between gap-4 border-b border-[var(--pb-border)] bg-[#f6f3ec] px-4 py-3">
            <div className="flex items-center gap-2 shrink-0">
              <span className="h-2.5 w-2.5 rounded-full bg-[#e57368]" />
              <span className="h-2.5 w-2.5 rounded-full bg-[#e8b94f]" />
              <span className="h-2.5 w-2.5 rounded-full bg-[#5ab97a]" />
            </div>
            <div className="hidden sm:flex items-center rounded-md border border-[var(--pb-border)] bg-white px-3 py-1 font-mono text-[11px] text-[var(--pb-ink-muted)]">
              PROBARE WORKSPACE &mdash; COMMAND CENTER
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-700 shrink-0">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
              Live SLA Sync
            </span>
          </div>

          <div className="bg-[#FAF9F6] p-2 sm:p-3">
            <img
              src="./screenshots/command-center.webp"
              alt="Probare Enterprise Command Center showing quality events priority queue, SLA compliance status, and live sync"
              width={1024}
              height={489}
              className="w-full h-auto rounded-lg border border-[var(--pb-border)] block"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[var(--pb-border)] border-t border-[var(--pb-border)] bg-white px-5 py-3.5 text-xs">
            <div className="flex items-center gap-2 py-1 sm:py-0 sm:pr-4 text-[var(--pb-ink-body)]">
              <Check size={14} className="text-[var(--pb-accent)] shrink-0" />
              <span>Real-time severity SLA countdowns</span>
            </div>
            <div className="flex items-center gap-2 py-1 sm:py-0 sm:px-4 text-[var(--pb-ink-body)]">
              <Check size={14} className="text-[var(--pb-accent)] shrink-0" />
              <span>SHA-256 verified evidence gallery</span>
            </div>
            <div className="flex items-center gap-2 py-1 sm:py-0 sm:pl-4 text-[var(--pb-ink-body)]">
              <Check size={14} className="text-[var(--pb-accent)] shrink-0" />
              <span>Project-scoped RAG SOP Advisor</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function MetricsStrip() {
  const stats = [
    { value: '8-Stage', label: 'Closed-Loop Lifecycle', sub: 'ISO 9001 & Six Sigma aligned' },
    { value: '3-Day', label: 'Encrypted Session Cache', sub: 'Windows DPAPI safeStorage' },
    { value: 'SHA-256', label: 'Evidence Integrity', sub: 'Tamper-evident attachments' },
    { value: '100%', label: 'Append-Only Audit Log', sub: 'Every edit and ruling recorded' },
  ];

  return (
    <section className="border-y border-[var(--pb-border)] bg-[var(--pb-bg-alt)] py-12 px-5 sm:px-8">
      <div className="mx-auto max-w-[1140px] grid grid-cols-2 lg:grid-cols-4 gap-8">
        {stats.map((s) => (
          <div key={s.label} className="text-center lg:text-left">
            <div className="font-serif-display text-4xl sm:text-5xl text-[var(--pb-ink)] leading-none mb-2">
              {s.value}
            </div>
            <div className="text-sm font-semibold text-[var(--pb-ink)]">{s.label}</div>
            <div className="text-xs text-[var(--pb-ink-muted)] mt-0.5">{s.sub}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function HowItWorks() {
  const stages = [
    {
      num: '01',
      title: 'Draft & Log',
      status: 'Draft → Logged',
      desc: 'Capture the quality finding with project scope, process, SOP reference, severity rubric, and attached evidence.',
      gate: 'SHA-256 evidence checksum',
    },
    {
      num: '02',
      title: 'Review & Triage',
      status: 'Under Review / QA Review',
      desc: 'QA Auditors verify evidence, validate customer/financial/compliance impact, and monitor live SLA thresholds (>12h On Track, 4–12h Warning, ≤4h At Risk).',
      gate: 'Escalates if disputed or high risk',
    },
    {
      num: '03',
      title: 'Right-of-Reply Rebuttal',
      status: 'Rebuttal Pending',
      desc: 'Frontline employees can submit categorized rebuttals (e.g., SOP Ambiguous, System Issue) with supporting evidence and threaded discussion.',
      gate: 'Fair due-process window',
    },
    {
      num: '04',
      title: 'QA Arbitration Decision',
      status: 'Upheld / Overturned / Escalated',
      desc: 'Authorized QA reviewers issue one of four official decisions: Accept Error, Overturn, Partially Accept, or Escalate to Manager Review.',
      gate: 'Role-gated decision authority',
    },
    {
      num: '05',
      title: 'Root Cause Analysis',
      status: 'RCA Gate',
      desc: 'Document at least 3 recursive 5-Whys steps and optional 6M Fishbone factors (People, Process, System, Training, Environment, Measurement).',
      gate: 'Required before CAPA starts',
    },
    {
      num: '06',
      title: 'Corrective Actions',
      status: 'Corrective Action (CAPA)',
      desc: 'Assign corrective and preventive actions with owners, due dates, and tracked statuses (Not Started, In Progress, Blocked, Completed).',
      gate: 'All CAPAs must be Completed',
    },
    {
      num: '07',
      title: 'Effectiveness Review',
      status: 'Effectiveness Review',
      desc: 'Evaluate whether fixes actually eliminated recurrence across the post-CAPA monitoring window (e.g., 30-day comparison period).',
      gate: 'Requires "Effective" verdict',
    },
    {
      num: '08',
      title: 'Closure & Audit Lock',
      status: 'Closed',
      desc: 'Only QA Managers, Quality Governance, or System Administrators can close a verified record—preserving the complete append-only audit history.',
      gate: 'Reopen requires Governance/Admin',
    },
  ];

  return (
    <section id="workflow" className="py-20 sm:py-28 px-5 sm:px-8">
      <div className="mx-auto max-w-[1140px]">
        <div className="max-w-[700px] mb-12">
          <div className="pb-eyebrow mb-3">8-Stage Closed-Loop Lifecycle</div>
          <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
            Eight enforced stages from first flag to verified closure.
          </h2>
          <p className="text-base text-[var(--pb-ink-body)]">
            Backed by a strict finite state machine with role-based permissions, escalation paths (<span className="font-mono text-xs">Escalated</span> &rarr; <span className="font-mono text-xs">Manager Review</span>), and mandatory prerequisite gates before advancing.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {stages.map((stage) => (
            <div key={stage.num} className="pb-card flex flex-col rounded-2xl p-5">
              <div className="flex items-center justify-between gap-2 mb-3">
                <span className="font-mono text-xs font-semibold text-[var(--pb-accent)]">
                  STAGE {stage.num}
                </span>
              </div>
              <h3 className="font-serif-display text-2xl text-[var(--pb-ink)] mb-1 leading-tight">
                {stage.title}
              </h3>
              <div className="font-mono text-[10px] font-medium text-[var(--pb-ink-muted)] mb-3">
                {stage.status}
              </div>
              <p className="text-xs leading-relaxed text-[var(--pb-ink-body)] mb-4 flex-1">
                {stage.desc}
              </p>
              <div className="flex items-center gap-1.5 border-t border-[var(--pb-border)] pt-3 text-[11px] font-medium text-[var(--pb-ink)]">
                <Check size={13} className="text-[var(--pb-accent)] shrink-0" />
                <span>{stage.gate}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function FeatureDeepDives() {
  const sampleJson = `{
  "event_number": "QE-10025",
  "project_id": "FINTECH-OPS-04",
  "severity": "HIGH",
  "status": "Rebuttal Pending",
  "sla_due_at": "2027-01-03T14:30:00Z",
  "sla_status": "ON_TRACK",
  "version": 4,
  "evidence": {
    "checksum": "53b9c66b451d15b4...990d3"
  }
}`;

  return (
    <section id="features" className="border-t border-[var(--pb-border)] bg-[var(--pb-bg-alt)] py-20 sm:py-28 px-5 sm:px-8">
      <div className="mx-auto max-w-[1140px] space-y-24">
        {/* 1. Fast Logging */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-center">
          <div className="lg:col-span-5">
            <div className="pb-eyebrow mb-3">Fast Entry &amp; Evidence</div>
            <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
              Structured error capture without the spreadsheet chaos.
            </h2>
            <p className="text-base leading-relaxed text-[var(--pb-ink-body)] mb-6">
              Log new findings in under a minute using guided severity rubrics, category suggestions, and instant evidence uploads. Every submission enters the live queue with an SLA timer already running.
            </p>
            <ul className="space-y-2.5 text-sm text-[var(--pb-ink-body)]">
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Guided severity &amp; defect taxonomy</li>
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Automatic SLA clock assignment</li>
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />SHA-256 checksum on every file</li>
            </ul>
          </div>
          <div className="lg:col-span-7">
            <div className="pb-card overflow-hidden rounded-2xl p-2 sm:p-3">
              <img
                src="./screenshots/log-error-modal.webp"
                alt="Probare Fast Entry modal for logging new quality events with severity rubrics and SLA preview"
                width={1024}
                height={576}
                loading="lazy"
                className="w-full h-auto rounded-xl border border-[var(--pb-border)] block"
              />
            </div>
          </div>
        </div>

        {/* 2. Deterministic Schema */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-center">
          <div className="lg:col-span-7 order-2 lg:order-1">
            <div className="pb-card overflow-hidden rounded-2xl">
              <div className="flex items-center justify-between border-b border-slate-800 bg-[#0d1321] px-4 py-2.5 font-mono text-[11px] text-slate-400">
                <span>quality_event.json</span>
                <span className="text-emerald-400">● Schema Validated</span>
              </div>
              <pre className="pb-code-surface overflow-x-auto p-5 sm:p-6 text-xs sm:text-[13px] leading-relaxed">
                <code>{sampleJson}</code>
              </pre>
            </div>
          </div>
          <div className="lg:col-span-5 order-1 lg:order-2">
            <div className="pb-eyebrow mb-3">Auditable Records</div>
            <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
              Deterministic, version-locked quality data.
            </h2>
            <p className="text-base leading-relaxed text-[var(--pb-ink-body)] mb-6">
              Every quality event carries optimistic concurrency version numbers, cryptographic evidence hashes, and strict workflow state transitions enforced server-side.
            </p>
            <ul className="space-y-2.5 text-sm text-[var(--pb-ink-body)]">
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Prevents silent concurrent overwrites</li>
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Server-wins conflict guard on workflow fields</li>
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Export-ready audit evidence bundles</li>
            </ul>
          </div>
        </div>

        {/* 3. Blind Calibration */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-center">
          <div className="lg:col-span-5">
            <div className="pb-eyebrow mb-3">Blind Auditor Calibration</div>
            <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
              Objective scoring across every reviewer.
            </h2>
            <p className="text-base leading-relaxed text-[var(--pb-ink-body)] mb-6">
              Eliminate scoring drift and halo bias. Auditors grade blinded sample cases independently before Probare reveals variance against the golden reference score.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--pb-accent-border)] bg-[var(--pb-accent-soft)] px-3 py-1 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--pb-accent)]">
              Blind Mode Active
            </div>
          </div>
          <div className="lg:col-span-7">
            <div className="pb-card overflow-hidden rounded-2xl">
              <div className="flex items-center justify-between border-b border-[var(--pb-border)] bg-[#f6f3ec] px-5 py-3">
                <span className="font-mono text-xs font-semibold text-[var(--pb-ink)]">Calibration Session #CAL-042</span>
                <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-700">94% Agreement</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-[var(--pb-border)] text-[11px] font-mono uppercase tracking-wider text-[var(--pb-ink-muted)]">
                      <th className="px-5 py-3">Reviewer</th>
                      <th className="px-5 py-3">Severity</th>
                      <th className="px-5 py-3">Score</th>
                      <th className="px-5 py-3 text-right">Variance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--pb-border)] text-[var(--pb-ink)]">
                    <tr>
                      <td className="px-5 py-3.5 font-medium">Golden Reference</td>
                      <td className="px-5 py-3.5"><span className="rounded bg-amber-50 border border-amber-200 px-2 py-0.5 font-mono text-[11px] text-amber-800">HIGH</span></td>
                      <td className="px-5 py-3.5 font-mono">92 / 100</td>
                      <td className="px-5 py-3.5 text-right font-mono text-[var(--pb-ink-muted)]">Baseline</td>
                    </tr>
                    <tr>
                      <td className="px-5 py-3.5 font-medium">Auditor A (Blinded)</td>
                      <td className="px-5 py-3.5"><span className="rounded bg-amber-50 border border-amber-200 px-2 py-0.5 font-mono text-[11px] text-amber-800">HIGH</span></td>
                      <td className="px-5 py-3.5 font-mono">90 / 100</td>
                      <td className="px-5 py-3.5 text-right font-mono text-emerald-700">-2 pts ✓</td>
                    </tr>
                    <tr>
                      <td className="px-5 py-3.5 font-medium">Auditor B (Blinded)</td>
                      <td className="px-5 py-3.5"><span className="rounded bg-amber-50 border border-amber-200 px-2 py-0.5 font-mono text-[11px] text-amber-800">HIGH</span></td>
                      <td className="px-5 py-3.5 font-mono">94 / 100</td>
                      <td className="px-5 py-3.5 text-right font-mono text-emerald-700">+2 pts ✓</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>

        {/* 4. Human-in-the-Loop Arbitration */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-center">
          <div className="lg:col-span-7 order-2 lg:order-1">
            <div className="pb-card overflow-hidden rounded-2xl p-6">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2 text-xs font-mono font-semibold uppercase tracking-wider text-[var(--pb-accent)]">
                  <Sparkles size={14} />
                  SOP Advisor Draft
                </div>
                <span className="rounded-full border border-[var(--pb-border)] bg-[var(--pb-bg-alt)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--pb-ink-body)]">
                  Human Confirmation Required
                </span>
              </div>
              <div className="rounded-xl border border-[var(--pb-border)] bg-[#faf8f4] p-4 mb-5 text-sm leading-relaxed text-[var(--pb-ink-body)]">
                <p className="font-semibold text-[var(--pb-ink)] mb-1.5">Referenced Policy: Project SOP (Grounded Citation)</p>
                <p>
                  Because dual-approval evidence was submitted with the rebuttal, recommended QA decision is <strong>Partially Accept</strong> (official options: Accept Error, Overturn, Partially Accept, or Escalate). Final decision remains with the QA reviewer.
                </p>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-[var(--pb-ink-muted)]">Probare never closes or alters a dispute autonomously.</span>
                <div className="flex items-center gap-2.5">
                  <span className="pb-btn-secondary inline-flex h-9 items-center rounded-lg px-3.5 text-xs font-semibold">Edit Ruling</span>
                  <span className="pb-btn-primary inline-flex h-9 items-center gap-1.5 rounded-lg px-4 text-xs font-semibold">
                    Confirm &amp; Log <ArrowRight size={13} />
                  </span>
                </div>
              </div>
            </div>
          </div>
          <div className="lg:col-span-5 order-1 lg:order-2">
            <div className="pb-eyebrow mb-3">Human-in-the-Loop AI</div>
            <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
              AI-grounded SOP guidance. Human confirmed.
            </h2>
            <p className="text-base leading-relaxed text-[var(--pb-ink-body)] mb-6">
              Consult your official project SOPs via token-optimized RAG retrieval powered by Gemini 2.5 Flash—or run Probare 100% without AI. Natural-language search gracefully falls back to deterministic rules.
            </p>
            <ul className="space-y-2.5 text-sm text-[var(--pb-ink-body)]">
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Project-scoped SOP citations</li>
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />API keys stay strictly server-side</li>
              <li className="flex items-center gap-2.5"><Check size={15} className="text-[var(--pb-accent)]" />Zero AI lock-in for core QA workflows</li>
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}

export function PlatformSpotlight({ onNavigate }: NavProps) {
  const handleNav = (path: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <section id="download" className="py-20 sm:py-28 px-5 sm:px-8 border-t border-[var(--pb-border)]">
      <div className="mx-auto max-w-[1140px]">
        <div className="pb-card rounded-3xl p-8 sm:p-12 lg:p-14 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
          <div className="lg:col-span-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--pb-accent-border)] bg-[var(--pb-accent-soft)] px-3 py-1 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--pb-accent)] mb-6">
              <Monitor size={13} />
              Web &amp; Windows Desktop
            </div>
            <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
              Instant in your browser. Native on Windows.
            </h2>
            <p className="text-base leading-relaxed text-[var(--pb-ink-body)] mb-7">
              Run {siteConfig.productName} on Windows, Mac, or mobile right in the browser, or install the 64-bit Windows desktop client with encrypted offline session caching.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm text-[var(--pb-ink-body)] mb-8">
              <div className="flex items-center gap-2"><Globe size={15} className="text-[var(--pb-accent)] shrink-0" /><span>Zero-install web workspace</span></div>
              <div className="flex items-center gap-2"><Monitor size={15} className="text-[var(--pb-accent)] shrink-0" /><span>Windows 64-bit installer</span></div>
              <div className="flex items-center gap-2"><Lock size={15} className="text-[var(--pb-accent)] shrink-0" /><span>3-day DPAPI session cache</span></div>
              <div className="flex items-center gap-2"><Clock size={15} className="text-[var(--pb-accent)] shrink-0" /><span>Real-time SLA alerts</span></div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <a
                href={siteConfig.downloadUrl}
                className="pb-btn-primary inline-flex h-11 items-center gap-2 rounded-lg px-6 text-sm font-semibold"
              >
                <Download size={15} />
                Download v{siteConfig.version} ({siteConfig.fileSizeMB} MB)
              </a>
              <a
                href="/login"
                onClick={handleNav('/login')}
                className="pb-btn-secondary inline-flex h-11 items-center gap-1.5 rounded-lg px-5 text-sm font-semibold"
              >
                Open Web App
                <ArrowRight size={14} />
              </a>
            </div>
            <p className="mt-4 font-mono text-[11px] text-[var(--pb-ink-muted)] truncate">
              SHA-256: {siteConfig.sha256}
            </p>
          </div>

          <div className="lg:col-span-6">
            <div className="overflow-hidden rounded-2xl border border-[var(--pb-border)] bg-[#FAF9F6] shadow-sm">
              <div className="flex items-center justify-between border-b border-[var(--pb-border)] bg-[#f6f3ec] px-4 py-2.5">
                <span className="font-mono text-[11px] text-[var(--pb-ink-muted)]">Quality Events Registry</span>
                <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-semibold text-emerald-700">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  Synced
                </span>
              </div>
              <img
                src="./screenshots/quality-events-registry.webp"
                alt="Probare Quality Events Registry with natural-language search and multi-criteria filtering"
                width={834}
                height={378}
                loading="lazy"
                className="w-full h-auto block"
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

const ARCH_STAGES = [
  {
    id: 'ingest',
    label: 'STAGE 01',
    title: 'Event Ingestion & Hashing',
    desc: 'Quality events are validated against strict schemas while evidence attachments store a 64-character SHA-256 checksum.',
    bullets: [
      'Guided severity rubrics (CRITICAL, HIGH, MEDIUM, LOW)',
      'Project, team, process, and SOP linkage required',
      'SHA-256 checksum stored per Evidence record',
    ],
    schema: `{
  "stage": "01_INGEST",
  "event_number": "QE-10025",
  "severity": "HIGH",
  "status": "Logged",
  "evidence_checksum": "sha256_64hex..."
}`,
  },
  {
    id: 'rbac',
    label: 'STAGE 02',
    title: 'RBAC & SLA Engine',
    desc: 'Database query-level scoping enforces visibility across 5 roles while live SLA thresholds track every open record.',
    bullets: [
      'Frontline, Auditor, Manager, Governance, Admin',
      'Thresholds: >12h On Track, 4–12h Warning, ≤4h At Risk',
      'Automatic Breached & Escalated tracking',
    ],
    schema: `{
  "stage": "02_RBAC_SLA",
  "role": "QA Manager",
  "scope": "project_id",
  "sla_status": "On Track",
  "hours_remaining": 14.5
}`,
  },
  {
    id: 'rag',
    label: 'STAGE 03',
    title: 'Project-Scoped RAG Advisor',
    desc: 'Official SOP documents are indexed per project so reviewers get grounded citations without cross-tenant leakage or exposed API keys.',
    bullets: [
      'Powered by Google Gemini 2.5 Flash server-side',
      'Deterministic fallback when AI key is unset',
      'Advisory only—never mutates case state',
    ],
    schema: `{
  "stage": "03_RAG_ADVISOR",
  "model": "gemini-2.5-flash",
  "fallback": "mock-deterministic",
  "mode": "ADVISORY_ONLY",
  "human_gate": true
}`,
  },
  {
    id: 'audit',
    label: 'STAGE 04',
    title: 'Sync & Append-Only Ledger',
    desc: 'Every edit, rebuttal, arbitration ruling, and CAPA verification records versioned history. Offline sync resolves conflicts safely.',
    bullets: [
      'Optimistic concurrency via event.version integer',
      'Server-wins policy on workflow-critical fields',
      'Governance-controlled reopen for Closed records',
    ],
    schema: `{
  "stage": "04_AUDIT_LEDGER",
  "status": "Closed",
  "effectiveness": "Effective",
  "conflict_policy": "server_wins",
  "version": 7
}`,
  },
];

export function ArchitectureTabs() {
  const [active, setActive] = useState(0);
  const current = ARCH_STAGES[active];

  return (
    <section id="architecture" className="border-t border-[var(--pb-border)] bg-[var(--pb-bg-alt)] py-20 sm:py-28 px-5 sm:px-8">
      <div className="mx-auto max-w-[1140px]">
        <div className="max-w-[680px] mb-10">
          <div className="pb-eyebrow mb-3">System Architecture</div>
          <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)] mb-4">
            How Probare keeps every case on the clock and on the record.
          </h2>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
          {ARCH_STAGES.map((stage, idx) => (
            <button
              key={stage.id}
              type="button"
              onClick={() => setActive(idx)}
              className={`rounded-xl border p-4 text-left transition-all ${
                active === idx
                  ? 'border-[var(--pb-ink)] bg-[var(--pb-ink)] text-white shadow-sm'
                  : 'border-[var(--pb-border)] bg-white text-[var(--pb-ink)] hover:border-[var(--pb-border-strong)]'
              }`}
            >
              <div className={`font-mono text-[10px] font-semibold uppercase tracking-wider mb-1 ${active === idx ? 'text-emerald-300' : 'text-[var(--pb-accent)]'}`}>
                {stage.label}
              </div>
              <div className="text-sm font-semibold leading-snug">{stage.title}</div>
            </button>
          ))}
        </div>

        <div className="pb-card rounded-2xl p-6 sm:p-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-7">
            <div className="font-mono text-xs font-semibold text-[var(--pb-accent)] mb-2">{current.label}</div>
            <h3 className="font-serif-display text-3xl sm:text-4xl text-[var(--pb-ink)] mb-3">{current.title}</h3>
            <p className="text-sm sm:text-base leading-relaxed text-[var(--pb-ink-body)] mb-5">{current.desc}</p>
            <ul className="space-y-2 text-sm text-[var(--pb-ink-body)] mb-6">
              {current.bullets.map((b) => (
                <li key={b} className="flex items-center gap-2.5">
                  <Check size={15} className="text-[var(--pb-accent)] shrink-0" />
                  <span>{b}</span>
                </li>
              ))}
            </ul>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setActive((prev) => (prev - 1 + ARCH_STAGES.length) % ARCH_STAGES.length)}
                className="pb-btn-secondary inline-flex h-9 items-center gap-1 rounded-lg px-3 text-xs font-semibold"
              >
                <ChevronLeft size={14} /> Prev
              </button>
              <button
                type="button"
                onClick={() => setActive((prev) => (prev + 1) % ARCH_STAGES.length)}
                className="pb-btn-secondary inline-flex h-9 items-center gap-1 rounded-lg px-3 text-xs font-semibold"
              >
                Next <ChevronRight size={14} />
              </button>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="overflow-hidden rounded-xl border border-slate-800">
              <div className="border-b border-slate-800 bg-[#0d1321] px-4 py-2 font-mono text-[11px] text-slate-400">
                stage_payload.json
              </div>
              <pre className="pb-code-surface overflow-x-auto p-5 text-xs leading-relaxed">
                <code>{current.schema}</code>
              </pre>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function ComparisonTable() {
  const rows = [
    { dim: 'Defect Lifecycle', legacy: 'Static spreadsheets & manual follow-ups', probare: '8-stage ISO 9001 & Six Sigma closed-loop workflow' },
    { dim: 'Dispute Fairness', legacy: 'Scattered email threads & lost context', probare: 'Structured right-of-reply rebuttal & QA arbitration' },
    { dim: 'SLA Enforcement', legacy: 'Checked weekly by hand', probare: 'Live countdown timers & automated escalation alerts' },
    { dim: 'Root Cause & CAPA', legacy: 'Closed as soon as ticket is answered', probare: 'Min. 3 recursive 5-Whys / 6M Fishbone + Effectiveness Review gate' },
    { dim: 'Audit Trail', legacy: 'Editable cells with no tamper history', probare: 'Append-only ledger with SHA-256 evidence digests' },
  ];

  return (
    <section className="py-20 sm:py-28 px-5 sm:px-8 border-t border-[var(--pb-border)]">
      <div className="mx-auto max-w-[1140px]">
        <div className="max-w-[680px] mb-10">
          <div className="pb-eyebrow mb-3">Why Probare</div>
          <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)]">
            The difference between spreadsheets and closed-loop quality control.
          </h2>
        </div>

        <div className="pb-card overflow-hidden rounded-2xl">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--pb-border)] bg-[#f6f3ec]">
                  <th className="px-6 py-4 font-mono text-[11px] uppercase tracking-wider text-[var(--pb-ink-muted)]">Capability</th>
                  <th className="px-6 py-4 font-mono text-[11px] uppercase tracking-wider text-[var(--pb-ink-muted)]">Spreadsheets &amp; Email</th>
                  <th className="px-6 py-4">
                    <span className="inline-flex items-center gap-2 font-semibold text-[var(--pb-ink)]">
                      Probare QEMS
                      <span className="rounded-full bg-[var(--pb-accent-soft)] border border-[var(--pb-accent-border)] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-[var(--pb-accent)]">
                        Standard
                      </span>
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--pb-border)]">
                {rows.map((r) => (
                  <tr key={r.dim}>
                    <td className="px-6 py-4 font-semibold text-[var(--pb-ink)]">{r.dim}</td>
                    <td className="px-6 py-4 text-[var(--pb-ink-muted)]">
                      <span className="inline-flex items-start gap-2">
                        <X size={15} className="text-rose-500 mt-0.5 shrink-0" />
                        <span>{r.legacy}</span>
                      </span>
                    </td>
                    <td className="px-6 py-4 text-[var(--pb-ink)] font-medium bg-[#faf8f4]/60">
                      <span className="inline-flex items-start gap-2">
                        <Check size={15} className="text-[var(--pb-accent)] mt-0.5 shrink-0" />
                        <span>{r.probare}</span>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}

export function SecurityGrid() {
  const items = [
    { icon: Database, title: 'Database-Level Data Scoping', desc: 'Visibility is enforced at the query layer by role and project across all 5 enterprise roles.' },
    { icon: Lock, title: 'DPAPI Encrypted Session Cache', desc: 'Windows Desktop caches auth tokens via Electron safeStorage (DPAPI) for up to 3 days.' },
    { icon: FileCheck2, title: 'Append-Only Audit Ledger', desc: 'Every status change, rebuttal, ruling, and CAPA verification is permanently recorded.' },
    { icon: ShieldCheck, title: 'SHA-256 Evidence Integrity', desc: 'Uploaded screenshots and documents are hashed so auditors can verify they remain unaltered.' },
    { icon: GitMerge, title: 'Server-Wins Conflict Guard', desc: 'Optimistic concurrency and sync rules prevent silent overwrites while preserving local history.' },
    { icon: KeyRound, title: 'Server-Side AI Keys', desc: 'Google Gemini calls route through the backend API—no API keys are ever exposed to the client.' },
  ];

  return (
    <section id="security" className="border-t border-[var(--pb-border)] bg-[var(--pb-bg-alt)] py-20 sm:py-28 px-5 sm:px-8">
      <div className="mx-auto max-w-[1140px]">
        <div className="max-w-[660px] mb-12">
          <div className="pb-eyebrow mb-3">Security &amp; Trust</div>
          <h2 className="font-serif-display text-4xl sm:text-5xl leading-[1.08] text-[var(--pb-ink)]">
            Built for regulated operations and enterprise audits.
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {items.map(({ icon: Icon, title, desc }) => (
            <div key={title} className="pb-card rounded-2xl p-6">
              <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--pb-accent-border)] bg-[var(--pb-accent-soft)] text-[var(--pb-accent)]">
                <Icon size={18} />
              </div>
              <h3 className="text-base font-semibold text-[var(--pb-ink)] mb-2">{title}</h3>
              <p className="text-sm leading-relaxed text-[var(--pb-ink-body)]">{desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

const FAQS = [
  {
    q: `Do I need internet to use ${siteConfig.productName}?`,
    a: 'Sign-in session caching works offline for up to 3 days on Windows Desktop, and the backend sync engine supports server-wins conflict resolution. Live sync, the AI SOP & CAPA Advisor, Email/Teams alerts, and analytics require an internet connection.',
  },
  {
    q: 'Who can see my quality cases?',
    a: 'Visibility is enforced at the database query level by your data scope, and actions are enforced server-side by your role (Frontline Employee, QA Auditor, QA Manager, Quality Governance, or System Administrator).',
  },
  {
    q: 'What if two people edit the same case?',
    a: 'On sync conflicts, the server state wins on workflow-critical fields (status, severity, SLA deadline, owner) while the conflicting local payload is preserved in the sync history log. Live web edits return a version conflict alert rather than overwriting.',
  },
  {
    q: `Does ${siteConfig.productName} need AI to work?`,
    a: `No. ${siteConfig.productName} is 100% functional without AI—Natural-Language Search falls back to a deterministic rule parser, and manual RCA and CAPA workflows never depend on AI. When enabled, live AI runs via Google Gemini 2.5 Flash through the backend API.`,
  },
  {
    q: 'Can I use it on Mac or a phone?',
    a: 'Yes, via the Probare web application in any modern browser on Windows, Mac, or mobile. The native desktop installer is Windows 64-bit only.',
  },
  {
    q: `Is ${siteConfig.productName} finished?`,
    a: `${siteConfig.productName} is currently in its testing phase (v${siteConfig.version}). Features and behavior may evolve before general release.`,
  },
];

export function EditorialFAQ() {
  const [open, setOpen] = useState<number | null>(0);

  return (
    <section id="faq" className="border-t border-[var(--pb-border)] py-20 sm:py-28 px-5 sm:px-8">
      <div className="mx-auto max-w-[820px]">
        <div className="text-center mb-12">
          <div className="pb-eyebrow mb-3">Questions &amp; Answers</div>
          <h2 className="font-serif-display text-4xl sm:text-5xl text-[var(--pb-ink)]">
            Frequently asked questions.
          </h2>
        </div>

        <div className="space-y-3">
          {FAQS.map((item, idx) => (
            <div key={item.q} className="pb-card overflow-hidden rounded-xl">
              <button
                type="button"
                onClick={() => setOpen(open === idx ? null : idx)}
                className="flex w-full items-center justify-between gap-4 px-6 py-4 text-left text-sm sm:text-base font-semibold text-[var(--pb-ink)]"
              >
                <span>{item.q}</span>
                <ChevronDown
                  size={17}
                  className={`shrink-0 text-[var(--pb-ink-muted)] transition-transform ${open === idx ? 'rotate-180' : ''}`}
                />
              </button>
              {open === idx && (
                <div className="border-t border-[var(--pb-border)] bg-[#faf8f4]/70 px-6 py-4 text-sm leading-relaxed text-[var(--pb-ink-body)]">
                  {item.a}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function ReleaseNotesCard() {
  if (!Array.isArray(releases) || releases.length === 0) return null;

  return (
    <section id="release-notes" className="border-t border-[var(--pb-border)] bg-[var(--pb-bg-alt)] py-16 px-5 sm:px-8">
      <div className="mx-auto max-w-[820px]">
        <div className="mb-6 text-center">
          <div className="pb-eyebrow mb-2">Release History</div>
          <h2 className="font-serif-display text-3xl sm:text-4xl text-[var(--pb-ink)]">Recent updates.</h2>
        </div>
        <div className="space-y-4">
          {releases.slice(0, 3).map((rel) => (
            <div key={rel.version} className="pb-card rounded-2xl p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                <div className="flex items-center gap-2.5">
                  <span className="font-mono text-sm font-semibold text-[var(--pb-ink)]">v{rel.version}</span>
                  <span className="rounded-full border border-[var(--pb-accent-border)] bg-[var(--pb-accent-soft)] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pb-accent)]">
                    {rel.stage || 'Testing'}
                  </span>
                </div>
                <span className="font-mono text-xs text-[var(--pb-ink-muted)]">{rel.date}</span>
              </div>
              <p className="text-sm leading-relaxed text-[var(--pb-ink-body)]">{rel.summary}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function FinalCTA({ onNavigate }: NavProps) {
  const handleNav = (path: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <section className="py-20 sm:py-24 px-5 sm:px-8 border-t border-[var(--pb-border)]">
      <div className="mx-auto max-w-[1000px]">
        <div className="rounded-3xl bg-[#14213d] px-8 py-14 sm:px-14 sm:py-16 text-center text-white shadow-xl">
          <div className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-emerald-300 mb-4">
            Get Started with Probare
          </div>
          <h2 className="font-serif-display mx-auto max-w-[680px] text-4xl sm:text-5xl leading-[1.08] font-normal mb-5">
            Ready to bring every quality event under closed-loop control?
          </h2>
          <p className="mx-auto max-w-[540px] text-sm sm:text-base text-slate-300 mb-8">
            Launch directly in your browser or install the Windows desktop client. Currently in active testing (v{siteConfig.version}).
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-3.5">
            <a
              href="/register"
              onClick={handleNav('/register')}
              className="inline-flex h-12 w-full sm:w-auto items-center justify-center gap-2 rounded-lg bg-white px-7 text-sm font-semibold text-[#14213d] hover:bg-slate-100 transition-colors"
            >
              Get started
              <ArrowRight size={15} />
            </a>
            <a
              href="/login"
              onClick={handleNav('/login')}
              className="inline-flex h-12 w-full sm:w-auto items-center justify-center rounded-lg border border-white/25 bg-white/10 px-7 text-sm font-semibold text-white hover:bg-white/15 transition-colors"
            >
              Log in
            </a>
            <a
              href={siteConfig.downloadUrl}
              className="inline-flex h-12 w-full sm:w-auto items-center justify-center gap-2 rounded-lg px-5 text-sm font-medium text-slate-200 hover:text-white transition-colors"
            >
              <Download size={15} />
              Windows App
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

export function EditorialFooter({ onNavigate }: NavProps) {
  const handleNav = (path: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <footer className="border-t border-[var(--pb-border)] bg-[var(--pb-bg-alt)] px-5 sm:px-8 pt-14 pb-10">
      <div className="mx-auto max-w-[1140px]">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-10 pb-12 border-b border-[var(--pb-border)]">
          <div className="md:col-span-5">
            <div className="flex items-center gap-2.5 mb-3">
              <LogoIcon className="h-7 w-7" />
              <span className="font-serif-display text-2xl text-[var(--pb-ink)]">{siteConfig.productName}.</span>
            </div>
            <p className="max-w-xs text-sm leading-relaxed text-[var(--pb-ink-body)] mb-4">
              Enterprise Quality &amp; Error Management System. Every quality error, from first flag to lasting fix.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--pb-border-strong)] bg-white px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pb-ink-body)]">
              <Beaker size={11} className="text-[var(--pb-accent)]" />
              Testing &bull; v{siteConfig.version}
              {siteConfig.releaseDate && ` · ${siteConfig.releaseDate}`}
            </div>
          </div>

          <div className="md:col-span-7 grid grid-cols-2 sm:grid-cols-3 gap-8 text-sm">
            <div className="flex flex-col gap-2.5">
              <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--pb-ink)] mb-1">Platform</div>
              <a href="#workflow" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">How it works</a>
              <a href="#features" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Features</a>
              <a href="#architecture" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Architecture</a>
              <a href="#security" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Security</a>
            </div>
            <div className="flex flex-col gap-2.5">
              <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--pb-ink)] mb-1">Resources</div>
              <a href="#download" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Download Windows</a>
              <a href="#release-notes" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Release notes</a>
              <a href="#faq" className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">FAQ</a>
            </div>
            <div className="flex flex-col gap-2.5">
              <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--pb-ink)] mb-1">Account</div>
              <a href="/register" onClick={handleNav('/register')} className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Get started &rarr;</a>
              <a href="/login" onClick={handleNav('/login')} className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Log in &rarr;</a>
              <a href={siteConfig.downloadUrl} className="text-[var(--pb-ink-body)] hover:text-[var(--pb-ink)]">Desktop installer</a>
            </div>
          </div>
        </div>

        <div className="pt-6 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[var(--pb-ink-muted)]">
          <span>&copy; {new Date().getFullYear()} {siteConfig.copyrightHolder}. All rights reserved.</span>
          <span>Human-in-the-loop quality governance &bull; Append-only audit logging</span>
        </div>
      </div>
    </footer>
  );
}
