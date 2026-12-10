'use client';
import { createContext, useContext, useEffect, useState } from 'react';

type Mode = 'simple' | 'advanced';
const ExperienceContext = createContext<{
  mode: Mode;
  setMode: (mode: Mode) => void;
} | null>(null);

export function ExperienceProvider({ children }: { children: React.ReactNode }) {
  const [mode, updateMode] = useState<Mode>('simple');
  useEffect(() => {
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      updateMode(localStorage.getItem('ns-view-mode') === 'advanced' ? 'advanced' : 'simple');
    } catch {
      // The interface still works when browser storage is unavailable.
    }
  }, []);
  function setMode(value: Mode) {
    updateMode(value);
    try {
      localStorage.setItem('ns-view-mode', value);
    } catch {
      /* Keep the in-memory choice. */
    }
  }
  return (
    <ExperienceContext.Provider value={{ mode, setMode }}>{children}</ExperienceContext.Provider>
  );
}

export function useExperience() {
  const value = useContext(ExperienceContext);
  if (!value) throw new Error('Missing experience provider');
  return value;
}
