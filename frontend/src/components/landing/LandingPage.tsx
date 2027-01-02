import { useEffect } from 'react';
import { Analytics } from '@vercel/analytics/react';
import './landing.css';
import {
  EditorialHeader,
  EditorialHero,
  MetricsStrip,
  HowItWorks,
  FeatureDeepDives,
  PlatformSpotlight,
  ArchitectureTabs,
  ComparisonTable,
  SecurityGrid,
  EditorialFAQ,
  ReleaseNotesCard,
  FinalCTA,
  EditorialFooter,
} from './EditorialSections';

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
    <div className="probare-landing min-h-screen flex flex-col">
      <a
        href="#landing-main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:rounded-md focus:bg-[#14213d] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      <EditorialHeader onNavigate={onNavigate} />

      <main id="landing-main" className="flex-1 w-full">
        <EditorialHero onNavigate={onNavigate} />
        <MetricsStrip />
        <HowItWorks />
        <FeatureDeepDives />
        <PlatformSpotlight onNavigate={onNavigate} />
        <ArchitectureTabs />
        <ComparisonTable />
        <SecurityGrid />
        <EditorialFAQ />
        <ReleaseNotesCard />
        <FinalCTA onNavigate={onNavigate} />
      </main>

      <EditorialFooter onNavigate={onNavigate} />
      <Analytics />
    </div>
  );
}

export default LandingPage;
