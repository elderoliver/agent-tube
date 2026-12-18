import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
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
    MatSlideToggleModule,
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
      keepAudio: [true],
      cutDuration: [6, [Validators.min(1)]],
      videoPrompt: [''],
      audioPrompt: [''],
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
        keepAudio: (this.project.keepAudio ?? 1) !== 0,
        cutDuration: this.project.cutDuration ?? 6,
        videoPrompt: this.project.videoPrompt ?? '',
        audioPrompt: this.project.audioPrompt ?? '',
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
    const cutDuration = this.toInt(v.cutDuration);
    const exportFps = this.toInt(v.exportFps);
    const outputWidth = this.optionalInt(v.outputWidth);
    const outputHeight = this.optionalInt(v.outputHeight);

    if (cutDuration == null || cutDuration <= 0) {
      this.error = 'Cut duration must be a positive integer.';
      return;
    }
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
      cutDuration,
      exportFps,
      exportCodec: (v.exportCodec || '').trim() || 'libx264',
      exportAudioCodec: (v.exportAudioCodec || '').trim() || 'aac',
      exportBitrate: (v.exportBitrate || '').trim() || null,
      outputWidth,
      outputHeight,
      keepAudio: !!v.keepAudio,
      videoPrompt: (v.videoPrompt || '').trim() || null,
      audioPrompt: (v.audioPrompt || '').trim() || null,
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
