'use client';
import { createContext, useContext, useEffect, useState } from 'react';
import type { Account } from './api';

const ProjectContext = createContext<{
  projectId: string;
  selectProject: (id: string) => void;
} | null>(null);
export function ProjectProvider({ children }: { children: React.ReactNode }) {
  const [projectId, setProjectId] = useState('');
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setProjectId(localStorage.getItem('ns-project') ?? '');
  }, []);
  return (
    <ProjectContext.Provider
      value={{
        projectId,
        selectProject: (id) => {
          setProjectId(id);
          localStorage.setItem('ns-project', id);
        },
      }}
    >
      {children}
    </ProjectContext.Provider>
  );
}
export function useProject(account?: Account | null) {
  const context = useContext(ProjectContext);
  if (!context) throw new Error('Missing project provider');
  const project = account?.projects.find((p) => p.id === context.projectId) ?? account?.projects[0];
  return { ...context, project, projectId: project?.id ?? '' };
}
