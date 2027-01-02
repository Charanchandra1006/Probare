import { useEffect } from 'react';
import { Analytics } from '@vercel/analytics/react';
import '@fontsource-variable/bricolage-grotesque';
import '@fontsource-variable/onest';
import './landing.css';
import { Header } from './Header';
import { Hero } from './Hero';
import { Problem } from './Problem';
import { Lifecycle } from './Lifecycle';
import { WorksOffline } from './WorksOffline';
import { SLA } from './SLA';
import { Roles } from './Roles';
import { Trio, AIAssist, Insight, Trust } from './Features';
import { Download } from './Download';
import { WebApp } from './WebApp';
import { ReleaseNotes } from './ReleaseNotes';
import { FAQ } from './FAQ';
import { Footer } from './Footer';
import { Reveal } from './Reveal';
import OceanBackground from './fft-ocean/index';

interface LandingPageProps {
  onNavigate: (path: string) => void;
}

export function LandingPage({ onNavigate }: LandingPageProps) {
  useEffect(() => {
    document.documentElement.classList.add('probare-landing-active');
    return () => {
      document.documentElement.classList.remove('probare-landing-active');
    };
  }, []);

  return (
    <div className="probare-landing min-h-screen flex flex-col bg-bg selection:bg-white/20 selection:text-white relative z-0">
      <div
        className="fixed inset-0 z-[-2] pointer-events-none opacity-50 mix-blend-screen"
        style={{ maskImage: 'linear-gradient(to bottom, transparent, black 20%, black 80%, transparent)' }}
      >
        <OceanBackground />
      </div>

      <div className="fixed inset-0 z-[-1] overflow-hidden pointer-events-none">
        <div className="ambient-orb ambient-orb-1 opacity-50" />
        <div className="ambient-orb ambient-orb-2 opacity-50" />
      </div>

      <div className="bg-noise" />

      <Header onNavigate={onNavigate} />
      <main className="flex-1 w-full relative z-10">
        <Hero onNavigate={onNavigate} />
        <Reveal delay={100}><Problem /></Reveal>
        <Reveal delay={100}><Lifecycle /></Reveal>
        <Reveal delay={100}><WorksOffline /></Reveal>
        <Reveal delay={100}><SLA /></Reveal>
        <Reveal delay={100}><Roles /></Reveal>
        <Reveal delay={100}><Trio /></Reveal>
        <Reveal delay={100}><AIAssist /></Reveal>
        <Reveal delay={100}><Insight /></Reveal>
        <Reveal delay={100}><Trust /></Reveal>
        <Reveal delay={100}><Download /></Reveal>
        <Reveal delay={100}><WebApp onNavigate={onNavigate} /></Reveal>
        <Reveal delay={100}><ReleaseNotes /></Reveal>
        <Reveal delay={100}><FAQ /></Reveal>
      </main>
      <Footer onNavigate={onNavigate} />
      <Analytics />
    </div>
  );
}

export default LandingPage;
