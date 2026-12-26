import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatChipsModule } from '@angular/material/chips';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import {
  AppliedEffect,
  EffectDefinition,
  EffectParameter,
  effectCategoryIcon,
  effectCategoryLabel,
  effectIcon as resolveEffectIcon,
  effectTargetIcon,
  effectTargetLabel,
} from '../../../core/models/effect';
import { EffectsService } from '../../../core/services/effects.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface EffectFormData {
  target: 'template' | 'resource';
  targetId: number;
  applied: AppliedEffect | null;
}

const CATEGORY_ORDER = ['visual', 'transition', 'time', 'audio'];

interface CategoryGroup {
  category: string;
  label: string;
  effects: EffectDefinition[];
}

@Component({
  selector: 'effect-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatChipsModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './effect-form.component.html',
  styleUrls: ['./effect-form.component.scss'],
})
export class EffectFormComponent implements OnInit {
  form: FormGroup;
  catalog: EffectDefinition[] = [];
  categories: CategoryGroup[] = [];
  loading = true;
  saving = false;
  serverError: string | null = null;
  selectedEffect: EffectDefinition | null = null;

  categoryLabel = effectCategoryLabel;
  categoryIcon = effectCategoryIcon;
  targetLabel = effectTargetLabel;
  targetIcon = effectTargetIcon;
  effectIcon = resolveEffectIcon;

  paramHint(param: EffectParameter): string {
    const parts: string[] = [];
    if (param.default != null && param.default !== '') {
      parts.push(`Default: ${param.default}`);
    }
    if (param.min != null) {
      parts.push(`Min: ${param.min}`);
    }
    if (param.max != null) {
      parts.push(`Max: ${param.max}`);
    }
    return parts.length ? parts.join(' · ') : 'Optional';
  }

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<EffectFormComponent>,
    private effectsService: EffectsService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: EffectFormData,
  ) {
    this.form = this.fb.group({ effectName: ['', Validators.required] });
  }

  get isEdit(): boolean {
    return !!this.data?.applied;
  }

  get parameterDefs(): EffectParameter[] {
    return this.selectedEffect?.parameters ?? [];
  }

  ngOnInit(): void {
    this.effectsService.getCatalog().subscribe({
      next: (catalog) => {
        this.catalog = catalog;
        this.categories = this.buildCategories(catalog);
        this.loading = false;
        if (this.data?.applied) {
          this.initFromApplied(this.data.applied);
        }
      },
      error: (err) => {
        this.loading = false;
        this.serverError = err.message;
      },
    });
  }

  onEffectChange(name: string): void {
    this.selectedEffect = this.catalog.find((e) => e.name === name) ?? null;
    this.rebuildParamControls(false);
  }

  paramControl(key: string) {
    return this.form.get(key);
  }

  save(): void {
    this.serverError = null;
    const effectName = this.form.value.effectName;
    const effect = this.catalog.find((e) => e.name === effectName);
    if (!effect) {
      this.serverError = 'Select an effect.';
      return;
    }

    const parameters: string[] = [];
    for (const param of effect.parameters) {
      const raw = this.form.value[param.key];
      const value = raw == null ? '' : String(raw).trim();
      if (value === '') {
        parameters.push(param.default ?? '');
        continue;
      }
      if (param.type === 'number') {
        const num = Number(value);
        if (Number.isNaN(num)) {
          this.serverError = `${param.label} must be a number.`;
          return;
        }
        if (param.min != null && num < param.min) {
          this.serverError = `${param.label} must be >= ${param.min}.`;
          return;
        }
        if (param.max != null && num > param.max) {
          this.serverError = `${param.label} must be <= ${param.max}.`;
          return;
        }
      }
      parameters.push(value);
    }

    const payload = { effectName, parameters };
    this.saving = true;
    if (this.isEdit) {
      this.edit(payload);
    } else {
      this.create(payload);
    }
  }

  close(): void {
    this.dialogRef.close();
  }

  private create(payload: { effectName: string; parameters: string[] }): void {
    const request =
      this.data.target === 'template'
        ? this.effectsService.addTemplateEffect(this.data.targetId, payload)
        : this.effectsService.addResourceEffect(this.data.targetId, payload);
    request.subscribe({
      next: (effect) => {
        this.saving = false;
        this.notifications.success('Effect added');
        this.dialogRef.close(effect);
      },
      error: (err) => {
        this.saving = false;
        this.serverError = err.message;
      },
    });
  }

  private edit(payload: { effectName: string; parameters: string[] }): void {
    const applied = this.data.applied!;
    const remove =
      this.data.target === 'template'
        ? this.effectsService.removeTemplateEffect(this.data.targetId, applied.id)
        : this.effectsService.removeResourceEffect(this.data.targetId, applied.id);
    remove.subscribe({
      next: () => this.create(payload),
      error: (err) => {
        this.saving = false;
        this.serverError = err.message;
      },
    });
  }

  private rebuildParamControls(useApplied: boolean): void {
    const dynamicKeys = Object.keys(this.form.controls).filter((key) => key !== 'effectName');
    dynamicKeys.forEach((key) => this.form.removeControl(key));

    const appliedParams = useApplied ? this.collectAppliedParams() : [];
    this.parameterDefs.forEach((param, index) => {
      const initial = appliedParams[index] ?? param.default ?? '';
      this.form.addControl(param.key, this.fb.control(initial));
    });
  }

  private collectAppliedParams(): string[] {
    const applied = this.data?.applied;
    if (!applied) {
      return [];
    }
    return [applied.parameter1, applied.parameter2, applied.parameter3, applied.parameter4].filter(
      (value): value is string => !!value,
    );
  }

  private initFromApplied(applied: AppliedEffect): void {
    const effect = this.catalog.find((e) => e.name === applied.effectName) ?? null;
    this.form.patchValue({ effectName: applied.effectName });
    this.selectedEffect = effect;
    this.rebuildParamControls(true);
  }

  private buildCategories(catalog: EffectDefinition[]): CategoryGroup[] {
    const result: CategoryGroup[] = [];
    for (const category of CATEGORY_ORDER) {
      const effects = catalog.filter((e) => e.category === category);
      if (effects.length) {
        result.push({ category, label: effectCategoryLabel(category), effects });
      }
    }
    for (const effect of catalog) {
      if (!CATEGORY_ORDER.includes(effect.category)) {
        const existing = result.find((g) => g.category === effect.category);
        if (existing) {
          existing.effects.push(effect);
        } else {
          result.push({
            category: effect.category,
            label: effectCategoryLabel(effect.category),
            effects: [effect],
          });
        }
      }
    }
    return result;
  }
}
