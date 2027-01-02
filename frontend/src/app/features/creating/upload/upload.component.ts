import { Component, EventEmitter, Input, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatIconModule } from '@angular/material/icon';
import { Project } from '../../../core/models/project';
import { UploadService } from '../../../core/services/upload.service';
import { NotificationService } from '../../../core/services/notification.service';

const ACCEPTED_EXTENSIONS = ['mp4', 'mov', 'avi', 'mkv', 'webm', 'mpeg', 'mpg'];
const MAX_SIZE_MB = 2048;
const MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024;

@Component({
  selector: 'upload-component',
  imports: [CommonModule, MatButtonModule, MatProgressBarModule, MatIconModule],
  templateUrl: './upload.component.html',
  styleUrls: ['./upload.component.scss'],
})
export class UploadComponent {
  @Input() project: Project | null = null;
  @Output() uploaded = new EventEmitter<Project>();
  @Output() next = new EventEmitter<void>();

  selectedFile: File | null = null;
  uploading = false;
  progress = 0;
  error: string | null = null;
  dragging = false;

  maxSizeMb = MAX_SIZE_MB;

  constructor(
    private uploadService: UploadService,
    private notifications: NotificationService,
  ) {}

  get isUploaded(): boolean {
    return !!this.project?.sourceFile;
  }

  get acceptedAttr(): string {
    return ACCEPTED_EXTENSIONS.map((ext) => `.${ext}`).join(',');
  }

  get posterUrl(): string {
    return this.project ? this.uploadService.posterUrl(this.project.id) : '';
  }

  private validate(file: File): string | null {
    const parts = file.name.split('.');
    const ext = parts.length > 1 ? parts.pop()!.toLowerCase() : '';
    if (!ACCEPTED_EXTENSIONS.includes(ext)) {
      return `Unsupported file type. Allowed: ${ACCEPTED_EXTENSIONS.join(', ')}.`;
    }
    if (file.size > MAX_SIZE_BYTES) {
      return `File exceeds the maximum allowed size of ${MAX_SIZE_MB} MB.`;
    }
    return null;
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.length ? input.files[0] : null;
    if (file) {
      this.select(file);
    }
    input.value = '';
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging = true;
  }

  onDragLeave(event: DragEvent): void {
    event.preventDefault();
    this.dragging = false;
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging = false;
    const file = event.dataTransfer?.files?.length ? event.dataTransfer.files[0] : null;
    if (file) {
      this.select(file);
    }
  }

  select(file: File): void {
    const validationError = this.validate(file);
    if (validationError) {
      this.error = validationError;
      this.selectedFile = null;
      this.notifications.error(validationError);
      return;
    }
    this.selectedFile = file;
    this.upload();
  }

  upload(): void {
    if (!this.project || !this.selectedFile) {
      return;
    }
    this.uploading = true;
    this.progress = 0;
    this.error = null;
    this.uploadService
      .upload(this.project.id, this.selectedFile, (pct) => (this.progress = pct))
      .subscribe({
        next: (project) => {
          this.uploading = false;
          this.selectedFile = null;
          this.uploaded.emit(project);
          this.notifications.success('Video uploaded');
        },
        error: (err) => {
          this.uploading = false;
          this.error = err.message;
          this.notifications.error(err.message);
        },
      });
  }

  retry(): void {
    if (this.selectedFile) {
      this.upload();
    }
  }

  replace(): void {
    this.selectedFile = null;
    this.error = null;
    this.progress = 0;
  }

  goNext(): void {
    this.next.emit();
  }

  formatDuration(seconds: number | null | undefined): string {
    if (seconds == null) {
      return '-';
    }
    const total = Math.round(seconds);
    const minutes = Math.floor(total / 60);
    const secs = total % 60;
    return minutes > 0 ? `${minutes}m ${secs}s` : `${secs}s`;
  }

  formatSize(bytes: number | null | undefined): string {
    if (bytes == null) {
      return '-';
    }
    if (bytes < 1024) {
      return `${bytes} B`;
    }
    if (bytes < 1024 * 1024) {
      return `${(bytes / 1024).toFixed(1)} KB`;
    }
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
}
