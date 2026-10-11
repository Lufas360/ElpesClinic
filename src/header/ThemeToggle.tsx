import { useEffect, useState } from 'react';
import './theme.css';

const preferenceKey = 'elpes-clinic:theme:v1';
type Theme = 'light' | 'dark';

function savedTheme(): Theme {
  try {
    return localStorage.getItem(preferenceKey) === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

export default function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(savedTheme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(preferenceKey, theme);
    } catch {
      // The current choice still works when browser storage is unavailable.
    }
  }, [theme]);
  const action = theme === 'light' ? 'Ativar modo escuro' : 'Ativar modo claro';
  return (
    <button className="theme-toggle" type="button" aria-label={action} title={action} aria-pressed={theme === 'dark'}
      onClick={() => setTheme((current) => current === 'light' ? 'dark' : 'light')}>
      <span aria-hidden="true">◐</span>
    </button>
  );
}
