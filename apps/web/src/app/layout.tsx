import type { Metadata } from 'next';
import { Providers } from '@/lib/i18n';
import { Shell } from '@/components/shell';
import { ProjectProvider } from '@/lib/project-context';
import { ExperienceProvider } from '@/lib/experience-context';
import './globals.css';
export const metadata: Metadata = {
  title: 'NeuroStroke AI — Evidence Studio',
  description: 'Research workspace for ischemic stroke MRI. Research Use Only.',
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" dir="ltr" data-theme="dark">
      <body>
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>
        <Providers>
          <ExperienceProvider>
            <ProjectProvider>
              <Shell>{children}</Shell>
            </ProjectProvider>
          </ExperienceProvider>
        </Providers>
      </body>
    </html>
  );
}
