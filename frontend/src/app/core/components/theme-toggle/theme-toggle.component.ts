import { Component } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { ThemeService } from '../../services/theme.service';

/**
 * Icon button that flips the AgentTube theme (see ThemeService). Rendered by the
 * shared AppHeaderComponent, which is shown on the main, configuration and
 * project pages.
 */
@Component({
  selector: 'theme-toggle',
  imports: [MatButtonModule, MatIconModule],
  template: `
    <button
      mat-icon-button
      type="button"
      class="theme-toggle"
      (click)="themeService.toggle()"
      [attr.aria-label]="label()"
      [title]="label()"
    >
      <mat-icon>{{ icon() }}</mat-icon>
    </button>
  `,
  styles: [
    `
      .theme-toggle .mat-icon {
        color: var(--app-text-secondary);
        font-size: 22px;
        height: 22px;
        line-height: 22px;
        transition:
          color var(--app-transition),
          transform var(--app-transition);
        width: 22px;
      }

      .theme-toggle:hover .mat-icon {
        color: var(--app-accent-cyan);
        transform: rotate(-18deg);
      }
    `,
  ],
})
export class ThemeToggleComponent {
  constructor(public readonly themeService: ThemeService) {}

  /** Tooltip / accessible label describing what a click will do. */
  label(): string {
    return this.themeService.theme() === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';
  }

  /** Icon shows the theme the user would switch to. */
  icon(): string {
    return this.themeService.theme() === 'dark' ? 'light_mode' : 'dark_mode';
  }
}
