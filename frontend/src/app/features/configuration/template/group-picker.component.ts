import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatListModule, MatSelectionListChange } from '@angular/material/list';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { TemplateGroup } from '../../../core/models/group';
import { Template } from '../../../core/models/template';
import { GroupService } from '../../../core/services/group.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface GroupPickerData {
  template: Template;
}

@Component({
  selector: 'group-picker',
  imports: [CommonModule, MatDialogModule, MatButtonModule, MatListModule, MatProgressSpinnerModule],
  template: `
    <h2 mat-dialog-title>Add to Group</h2>
    <mat-dialog-content>
      <p>Add "<b>{{ data.template.name }}</b>" to a template group.</p>
      <mat-spinner *ngIf="loading" diameter="24"></mat-spinner>
      <div *ngIf="!loading && groups.length === 0" class="empty">
        No groups yet. Create a template group first.
      </div>
      <mat-selection-list
        *ngIf="!loading && groups.length > 0"
        [multiple]="false"
        (selectionChange)="onSelect($event)"
      >
        <mat-list-option *ngFor="let g of groups" [value]="g.id">
          {{ g.name }} ({{ g.templateCount ?? 0 }})
        </mat-list-option>
      </mat-selection-list>
      <div class="error-text" *ngIf="error">{{ error }}</div>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button (click)="close()">Cancel</button>
      <button mat-raised-button color="primary" (click)="save()"
        [disabled]="loading || saving || !selectedGroupId">Add</button>
    </mat-dialog-actions>
  `,
  styles: [
    '.empty { color: var(--app-text-secondary); padding: 12px 0; }',
    '.error-text { color: var(--app-error); margin: 8px 0; }',
    'mat-dialog-content { min-width: 320px; }',
  ],
})
export class GroupPickerComponent implements OnInit {
  groups: TemplateGroup[] = [];
  loading = true;
  saving = false;
  error: string | null = null;
  selectedGroupId: number | null = null;

  constructor(
    @Inject(MAT_DIALOG_DATA) public data: GroupPickerData,
    private groupService: GroupService,
    private notifications: NotificationService,
    private dialogRef: MatDialogRef<GroupPickerComponent>,
  ) {}

  ngOnInit(): void {
    this.groupService.list().subscribe({
      next: (groups) => {
        this.groups = groups;
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
      },
    });
  }

  onSelect(event: MatSelectionListChange): void {
    const selected = event.options.filter((o) => o.selected).map((o) => o.value as number);
    this.selectedGroupId = selected.length ? selected[0] : null;
  }

  save(): void {
    if (!this.selectedGroupId) {
      return;
    }
    this.saving = true;
    this.error = null;
    this.groupService.addItem(this.selectedGroupId, this.data.template.id, 0).subscribe({
      next: () => {
        this.saving = false;
        this.notifications.success('Template added to group');
        this.dialogRef.close(true);
      },
      error: (err) => {
        this.saving = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  close(): void {
    this.dialogRef.close(false);
  }
}
