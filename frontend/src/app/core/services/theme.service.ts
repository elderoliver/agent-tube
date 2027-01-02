import { Injectable, effect, signal } from '@angular/core';

export type AppTheme = 'dark' | 'light';

/** localStorage key, shared with the pre-paint script in index.html. */
const STORAGE_KEY = 'agenttube-theme';

/**
 * Switches between the dark (default) and the light AgentTube theme by setting
 * `data-theme` on <html>, which selects the palette tokens declared in
 * styles.scss / styles/_palette.scss.
 */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly media =
    typeof window !== 'undefined' && window.matchMedia
      ? window.matchMedia('(prefers-color-scheme: light)')
      : null;

  /** Active theme, `'dark'` or `'light'`. */
  readonly theme = signal<AppTheme>(this.resolveInitialTheme());

  constructor() {
    effect(() => {
      document.documentElement.setAttribute('data-theme', this.theme());
    });

    // Follow the operating system while the user has not picked a theme yet.
    this.media?.addEventListener('change', (event) => {
      if (this.readStoredTheme() === null) {
        this.theme.set(event.matches ? 'light' : 'dark');
      }
    });
  }

  toggle(): void {
    this.set(this.theme() === 'dark' ? 'light' : 'dark');
  }

  set(theme: AppTheme): void {
    this.theme.set(theme);
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // Storage unavailable (private mode): the choice lasts for the session.
    }
  }

  private resolveInitialTheme(): AppTheme {
    return this.readStoredTheme() ?? (this.media?.matches ? 'light' : 'dark');
  }

  private readStoredTheme(): AppTheme | null {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      return stored === 'light' || stored === 'dark' ? stored : null;
    } catch {
      return null;
    }
  }
}
