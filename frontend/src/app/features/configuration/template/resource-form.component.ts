import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { RESOURCE_TYPES, TemplateResource, isFileType, isPromptType, isUrl } from '../../../core/models/resource';
import { ResourceService } from '../../../core/services/resource.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface ResourceFormData {
  templateId: number;
  resource: TemplateResource | null;
}

@Component({
  selector: 'resource-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatProgressBarModule,
  ],
  templateUrl: './resource-form.component.html',
  styleUrls: ['./resource-form.component.scss'],
})
export class ResourceFormComponent {
  form: FormGroup;
  types = RESOURCE_TYPES;
  selectedFile: File | null = null;
  loading = false;
  progress = 0;
  serverError: string | null = null;

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<ResourceFormComponent>,
    private resourceService: ResourceService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: ResourceFormData,
  ) {
    this.form = this.fb.group({
      type: ['IMAGE', Validators.required],
      url: [''],
      prompt: [''],
      sizeX: [null],
      sizeY: [null],
      positionX: [null],
      positionY: [null],
      sortOrder: [null],
      timeIni: [''],
    });
    if (data?.resource) {
      this.populate(data.resource);
    }
  }

  get type(): string {
    return this.form.value.type;
  }

  get fileType(): boolean {
    return isFileType(this.type);
  }

  get promptType(): boolean {
    return isPromptType(this.type);
  }

  get isEdit(): boolean {
    return !!this.data?.resource;
  }

  populate(r: TemplateResource): void {
    this.form.patchValue({
      type: r.type,
      prompt: r.prompt ?? '',
      sizeX: r.sizeX ?? null,
      sizeY: r.sizeY ?? null,
      positionX: r.positionX ?? null,
      positionY: r.positionY ?? null,
      sortOrder: r.sortOrder ?? null,
      timeIni: r.timeIni ?? '',
    });
    if (r.filePath && isUrl(r.filePath)) {
      this.form.patchValue({ url: r.filePath });
    }
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedFile = input.files?.length ? input.files[0] : null;
  }

  /** Always sends the field so a cleared input stores NULL on the server. */
  private appendValue(fd: FormData, key: string, value: unknown): void {
    fd.append(key, value === null || value === undefined ? '' : String(value));
  }

  save(): void {
    this.serverError = null;
    const type = this.type;
    if (this.fileType) {
      const hasFile = !!this.selectedFile;
      const hasUrl = !!(this.form.value.url || '').trim();
      if (hasFile && hasUrl) {
        this.serverError = 'Provide at most one of file or URL.';
        return;
      }
    }

    const fd = new FormData();
    fd.append('type', type);
    // prompt, file_path, timeIni and the numeric fields are all optional/nullable;
    // empty values are sent as blank strings so the server stores NULL.
    fd.append('prompt', (this.form.value.prompt || '').trim());
    if (this.fileType) {
      fd.append('url', (this.form.value.url || '').trim());
    }
    fd.append('timeIni', (this.form.value.timeIni || '').trim());
    this.appendValue(fd, 'sizeX', this.form.value.sizeX);
    this.appendValue(fd, 'sizeY', this.form.value.sizeY);
    this.appendValue(fd, 'positionX', this.form.value.positionX);
    this.appendValue(fd, 'positionY', this.form.value.positionY);
    this.appendValue(fd, 'sortOrder', this.form.value.sortOrder);
    if (this.selectedFile) {
      fd.append('file', this.selectedFile, this.selectedFile.name);
    }

    this.loading = true;
    this.progress = 0;
    const request = this.isEdit
      ? this.resourceService.update(this.data.resource!.id, fd, (p) => (this.progress = p))
      : this.resourceService.create(this.data.templateId, fd, (p) => (this.progress = p));
    request.subscribe({
      next: (resource) => {
        this.loading = false;
        this.notifications.success(this.isEdit ? 'Resource updated' : 'Resource added');
        this.dialogRef.close(resource);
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
