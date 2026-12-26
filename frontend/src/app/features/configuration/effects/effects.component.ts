import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import {
  EffectDefinition,
  effectCategoryIcon,
  effectCategoryLabel,
  effectIcon as resolveEffectIcon,
  effectTargetIcon,
  effectTargetLabel,
} from '../../../core/models/effect';
import { EffectsService } from '../../../core/services/effects.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ThemeToggleComponent } from '../../../core/components/theme-toggle/theme-toggle.component';

interface CategoryGroup {
  category: string;
  label: string;
  effects: EffectDefinition[];
}

const CATEGORY_ORDER = ['visual', 'transition', 'time', 'audio'];

@Component({
  selector: 'effects-component',
  imports: [
    CommonModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatIconModule,
    MatProgressSpinnerModule,
    ThemeToggleComponent,
  ],
  templateUrl: './effects.component.html',
  styleUrls: ['./effects.component.scss'],
})
export class EffectsComponent implements OnInit {
  groups: CategoryGroup[] = [];
  loading = true;
  error: string | null = null;

  constructor(
    private effectsService: EffectsService,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.effectsService.getCatalog().subscribe({
      next: (catalog) => {
        this.groups = this.groupByCategory(catalog);
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  categoryLabel = effectCategoryLabel;
  categoryIcon = effectCategoryIcon;
  targetLabel = effectTargetLabel;
  targetIcon = effectTargetIcon;

  effectIcon(effect: EffectDefinition): string {
    return resolveEffectIcon(effect.name, effect.category);
  }

  categoryClass(category: string): string {
    return `cat-${category}`;
  }

  effectCountLabel(group: CategoryGroup): string {
    const count = group.effects.length;
    return `${count} ${count === 1 ? 'effect' : 'effects'}`;
  }

  private groupByCategory(catalog: EffectDefinition[]): CategoryGroup[] {
    const groups: CategoryGroup[] = [];
    for (const category of CATEGORY_ORDER) {
      const effects = catalog.filter((effect) => effect.category === category);
      if (effects.length) {
        groups.push({
          category,
          label: this.categoryLabel(category),
          effects,
        });
      }
    }
    // Include any unexpected categories at the end.
    for (const effect of catalog) {
      if (!CATEGORY_ORDER.includes(effect.category)) {
        const existing = groups.find((g) => g.category === effect.category);
        if (!existing) {
          groups.push({ category: effect.category, label: this.categoryLabel(effect.category), effects: [effect] });
        } else {
          existing.effects.push(effect);
        }
      }
    }
    return groups;
  }
}
