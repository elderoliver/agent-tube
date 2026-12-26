import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { MatIconModule } from '@angular/material/icon';
import { ThemeToggleComponent } from '../theme-toggle/theme-toggle.component';

/**
 * Shared top bar shown on the main, configuration and project pages.
 *
 * The AgentTube brand links back to the main page. The theme toggle is always
 * rendered; the Configuration menu is opt-out through `showConfigMenu` (the
 * project page keeps only the theme toggle). Pages that need extra actions
 * (e.g. the main page's "Start New Project" button) project them as content.
 */
@Component({
  selector: 'app-header',
  imports: [
    CommonModule,
    RouterLink,
    RouterLinkActive,
    MatButtonModule,
    MatMenuModule,
    MatIconModule,
    ThemeToggleComponent,
  ],
  templateUrl: './app-header.component.html',
  styleUrls: ['./app-header.component.scss'],
})
export class AppHeaderComponent {
  /** When false the Configuration dropdown menu is hidden. */
  @Input() showConfigMenu = true;
}
