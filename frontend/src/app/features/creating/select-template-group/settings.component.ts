import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { Project } from '../../../core/models/project';
import { ProjectService } from '../../../core/services/project.service';
import { NotificationService } from '../../../core/services/notification.service';
import { GroupSelection } from './select-template-group.component';

@Component({
  selector: 'settings-component',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
  ],
  templateUrl: './settings.component.html',
  styleUrls: ['./settings.component.scss'],
})
export class SettingsComponent implements OnInit {
  @Input() project: Project | null = null;
  @Input() selection: GroupSelection | null = null;
  @Output() saved = new EventEmitter<Project>();
  @Output() back = new EventEmitter<void>();

  form: FormGroup;
  saving = false;
  error: string | null = null;

  constructor(
    private fb: FormBuilder,
    private projectService: ProjectService,
    private notifications: NotificationService,
  ) {
    this.form = this.fb.group({
      exportFps: [24, [Validators.min(1), Validators.max(60)]],
      exportCodec: ['libx264'],
      exportAudioCodec: ['aac'],
      exportBitrate: [''],
      outputWidth: ['', [Validators.min(1)]],
      outputHeight: ['', [Validators.min(1)]],
    });
  }

  ngOnInit(): void {
    if (this.project) {
      this.form.patchValue({
        exportFps: this.project.exportFps ?? 24,
        exportCodec: this.project.exportCodec || 'libx264',
        exportAudioCodec: this.project.exportAudioCodec || 'aac',
        exportBitrate: this.project.exportBitrate ?? '',
        outputWidth: this.project.outputWidth ?? '',
        outputHeight: this.project.outputHeight ?? '',
      });
    }
  }

  get selectedTemplateCount(): number {
    return this.selection?.templateIds.length ?? 0;
  }

  save(): void {
    if (!this.project || !this.selection) {
      return;
    }
    this.form.markAllAsTouched();
    if (this.form.invalid) {
      return;
    }

    const v = this.form.value;
    const exportFps = this.toInt(v.exportFps);
    const outputWidth = this.optionalInt(v.outputWidth);
    const outputHeight = this.optionalInt(v.outputHeight);

    if (exportFps == null || exportFps < 1 || exportFps > 60) {
      this.error = 'FPS must be an integer between 1 and 60.';
      return;
    }
    if ((v.outputWidth != null && v.outputWidth !== '') && outputWidth == null) {
      this.error = 'Width must be a positive integer.';
      return;
    }
    if ((v.outputHeight != null && v.outputHeight !== '') && outputHeight == null) {
      this.error = 'Height must be a positive integer.';
      return;
    }

    const settings = {
      exportFps,
      exportCodec: (v.exportCodec || '').trim() || 'libx264',
      exportAudioCodec: (v.exportAudioCodec || '').trim() || 'aac',
      exportBitrate: (v.exportBitrate || '').trim() || null,
      outputWidth,
      outputHeight,
    };

    this.saving = true;
    this.error = null;
    this.projectService.saveSettings(this.project.id, settings).subscribe({
      next: () => {
        this.projectService
          .assignGroup(this.project!.id, this.selection!.groupId, this.selection!.templateIds)
          .subscribe({
            next: (project) => {
              this.saving = false;
              this.notifications.success('Settings saved');
              this.saved.emit(project);
            },
            error: (err) => {
              this.saving = false;
              this.error = err.message;
              this.notifications.error(err.message);
            },
          });
      },
      error: (err) => {
        this.saving = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  private toInt(value: unknown): number | null {
    const n = Number(value);
    return Number.isInteger(n) ? n : null;
  }

  private optionalInt(value: unknown): number | null {
    if (value == null || value === '') {
      return null;
    }
    return this.toInt(value);
  }
}
