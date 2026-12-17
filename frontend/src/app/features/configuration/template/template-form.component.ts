import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatRadioModule } from '@angular/material/radio';
import { MatSliderModule } from '@angular/material/slider';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { Template, templateCutsVideo } from '../../../core/models/template';
import { TemplateService } from '../../../core/services/template.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface TemplateFormData {
  template: Template | null;
}

@Component({
  selector: 'template-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatRadioModule,
    MatSliderModule,
    MatSlideToggleModule,
  ],
  templateUrl: './template-form.component.html',
  styleUrls: ['./template-form.component.scss'],
})
export class TemplateFormComponent {
  form: FormGroup;
  loading = false;
  serverError: string | null = null;

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<TemplateFormComponent>,
    private templateService: TemplateService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: TemplateFormData,
  ) {
    this.form = this.fb.group({
      name: ['', [Validators.required, Validators.maxLength(100)]],
      type: [1, Validators.required],
      duration: [null],
      prompt: [''],
      transparency: [100],
      sizeX: [null],
      sizeY: [null],
      keepAudio: [true],
      cutVideo: [false],
    });
    if (data?.template) {
      this.populate(data.template);
    }
  }

  get isEdit(): boolean {
    return !!this.data?.template;
  }

  populate(t: Template): void {
    this.form.patchValue({
      name: t.name,
      type: t.type,
      duration: t.duration,
      prompt: t.prompt,
      transparency: t.transparency,
      sizeX: t.sizeX,
      sizeY: t.sizeY,
      keepAudio: !!t.keepAudio,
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

  save(): void {
    this.form.markAllAsTouched();
    this.serverError = null;
    if (this.form.invalid) {
      return;
    }
    const v = this.form.value;
    const payload = {
      name: (v.name as string).trim(),
      type: v.type,
      duration: this.toNumber(v.duration),
      prompt: (v.prompt ?? '').trim(),
      transparency: v.transparency,
      sizeX: this.toNumber(v.sizeX),
      sizeY: this.toNumber(v.sizeY),
      keepAudio: v.keepAudio ? 1 : 0,
      keepVideo: v.cutVideo ? 0 : 1,
      cutVideo: v.cutVideo ? 1 : 0,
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
