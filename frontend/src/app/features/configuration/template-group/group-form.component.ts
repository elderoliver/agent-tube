import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { TemplateGroup } from '../../../core/models/group';
import { GroupService } from '../../../core/services/group.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface GroupFormData {
  group: TemplateGroup | null;
}

@Component({
  selector: 'group-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './group-form.component.html',
  styleUrls: ['./group-form.component.scss'],
})
export class GroupFormComponent {
  form: FormGroup;
  loading = false;
  serverError: string | null = null;

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<GroupFormComponent>,
    private groupService: GroupService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: GroupFormData,
  ) {
    this.form = this.fb.group({
      name: ['', [Validators.required, Validators.maxLength(100)]],
      description: [''],
    });
    if (data?.group) {
      this.form.patchValue({
        name: data.group.name,
        description: data.group.description || '',
      });
    }
  }

  get isEdit(): boolean {
    return !!this.data?.group;
  }

  save(): void {
    this.form.markAllAsTouched();
    this.serverError = null;
    if (this.form.invalid) {
      return;
    }
    const payload = {
      name: (this.form.value.name as string).trim(),
      description: (this.form.value.description as string || '').trim(),
    };
    this.loading = true;
    const request = this.isEdit
      ? this.groupService.update(this.data.group!.id, payload)
      : this.groupService.create(payload);
    request.subscribe({
      next: (group) => {
        this.loading = false;
        this.notifications.success(this.isEdit ? 'Group updated' : 'Group created');
        this.dialogRef.close(group);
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
