import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatSliderModule } from '@angular/material/slider';
import {
  OptionalFlag,
  Template,
  templateCutsVideo,
  templateKeepsAudio,
} from '../../../core/models/template';
import {
  SizePreset,
  SizeRef,
  findSizePreset,
  sizePresetsFor,
} from '../../../core/models/format';
import { TemplateService } from '../../../core/services/template.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface TemplateFormData {
  template: Template | null;
  /**
   * Resolution of the source video when the dialog is opened from a project.
   * Standard formats that would not fit into it are hidden; when omitted (the
   * global Configuration screen) every standard format is offered.
   */
  sourceSize?: SizeRef | null;
}

export interface FlagOption {
  value: OptionalFlag;
  label: string;
}

@Component({
  selector: 'template-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    MatSliderModule,
  ],
  templateUrl: './template-form.component.html',
  styleUrls: ['./template-form.component.scss'],
})
export class TemplateFormComponent {
  form: FormGroup;
  loading = false;
  serverError: string | null = null;

  /** Standard formats offered by the picker (filtered by the source video). */
  readonly sizePresets: SizePreset[];

  readonly keepAudioOptions: FlagOption[] = [
    { value: null, label: 'Not set (agent decides)' },
    { value: 1, label: 'Keep audio' },
    { value: 0, label: 'Remove audio' },
  ];

  readonly cutVideoOptions: FlagOption[] = [
    { value: null, label: 'Not set (agent decides)' },
    { value: 1, label: 'Cut video' },
    { value: 0, label: 'Keep video' },
  ];

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<TemplateFormComponent>,
    private templateService: TemplateService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: TemplateFormData,
  ) {
    this.form = this.fb.group({
      name: ['', [Validators.required, Validators.maxLength(100)]],
      duration: [null],
      prompt: [''],
      transparency: [100],
      sizeX: [null],
      sizeY: [null],
      keepAudio: [null as OptionalFlag],
      cutVideo: [null as OptionalFlag],
    });
    this.sizePresets = sizePresetsFor(data?.sourceSize ?? null);
    if (data?.template) {
      this.populate(data.template);
    }
  }

  get isEdit(): boolean {
    return !!this.data?.template;
  }

  /** Source video resolution when the dialog knows it (project-scoped). */
  get sourceSize(): SizeRef | null {
    return this.data?.sourceSize ?? null;
  }

  /** Standard format matching the current Size X / Size Y values, if any. */
  get activeSizePreset(): SizePreset | null {
    const value = this.form.value;
    return findSizePreset(value.sizeX, value.sizeY, this.sizePresets);
  }

  /** Fill Size X / Size Y from a standard format. */
  applySizePreset(preset: SizePreset): void {
    this.form.patchValue({ sizeX: preset.width, sizeY: preset.height });
  }

  populate(t: Template): void {
    this.form.patchValue({
      name: t.name,
      duration: t.duration ?? null,
      prompt: t.prompt,
      transparency: t.transparency,
      sizeX: t.sizeX ?? null,
      sizeY: t.sizeY ?? null,
      keepAudio: templateKeepsAudio(t),
      cutVideo: templateCutsVideo(t),
    });
  }

  private toNumber(v: unknown): number | null {
    if (v === null || v === undefined) {
      return null;
    }
    if (typeof v === 'string' && v.trim() === '') {
      return null;
    }
    const n = Number(v);
    return Number.isNaN(n) ? null : n;
  }

  /** Normalises a tri-state select value to 0, 1 or null (not set). */
  private toFlag(v: unknown): OptionalFlag {
    if (v === null || v === undefined || v === '') {
      return null;
    }
    return Number(v) ? 1 : 0;
  }

  save(): void {
    this.form.markAllAsTouched();
    this.serverError = null;
    if (this.form.invalid) {
      return;
    }
    const v = this.form.value;
    const payload: Partial<Template> = {
      name: (v.name as string).trim(),
      duration: this.toNumber(v.duration),
      prompt: (v.prompt ?? '').trim(),
      transparency: v.transparency,
      sizeX: this.toNumber(v.sizeX),
      sizeY: this.toNumber(v.sizeY),
      keepAudio: this.toFlag(v.keepAudio),
      cutVideo: this.toFlag(v.cutVideo),
    };
    this.loading = true;
    const request = this.isEdit
      ? this.templateService.update(this.data.template!.id, payload)
      : this.templateService.create(payload);
    request.subscribe({
      next: (template) => {
        this.loading = false;
        this.notifications.success(this.isEdit ? 'Template updated' : 'Template created');
        this.dialogRef.close(template);
      },
      error: (err) => {
        this.loading = false;
        this.serverError = err.message;
      },
    });
  }

  close(): void {
    this.dialogRef.close();
  }
}
