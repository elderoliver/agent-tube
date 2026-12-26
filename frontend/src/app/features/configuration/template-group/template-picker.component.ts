import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatListModule, MatSelectionListChange } from '@angular/material/list';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Template } from '../../../core/models/template';
import { TemplateService } from '../../../core/services/template.service';

export interface TemplatePickerData {
  excludeTemplateIds: number[];
}

@Component({
  selector: 'template-picker',
  imports: [CommonModule, MatDialogModule, MatButtonModule, MatListModule, MatProgressSpinnerModule],
  template: `
    <h2 mat-dialog-title>Add Template</h2>
    <mat-dialog-content>
      <mat-spinner *ngIf="loading" diameter="24"></mat-spinner>
      <div *ngIf="!loading && templates.length === 0" class="empty">
        No templates available. Create a template first.
      </div>
      <mat-selection-list
        *ngIf="!loading && templates.length > 0"
        [multiple]="false"
        (selectionChange)="onSelect($event)"
      >
        <mat-list-option *ngFor="let t of templates" [value]="t.id" [disabled]="isExcluded(t.id)">
          {{ t.name }}
        </mat-list-option>
      </mat-selection-list>
      <div class="error-text" *ngIf="error">{{ error }}</div>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button (click)="close()">Cancel</button>
      <button mat-raised-button color="primary" (click)="confirm()"
        [disabled]="loading || !selectedTemplateId">Add</button>
    </mat-dialog-actions>
  `,
  styles: [
    '.empty { color: var(--app-text-secondary); padding: 12px 0; }',
    '.error-text { color: var(--app-error); margin: 8px 0; }',
    'mat-dialog-content { min-width: 320px; }',
  ],
})
export class TemplatePickerComponent implements OnInit {
  templates: Template[] = [];
  loading = true;
  error: string | null = null;
  selectedTemplateId: number | null = null;

  constructor(
    @Inject(MAT_DIALOG_DATA) public data: TemplatePickerData,
    private templateService: TemplateService,
    private dialogRef: MatDialogRef<TemplatePickerComponent>,
  ) {}

  ngOnInit(): void {
    this.templateService.list().subscribe({
      next: (templates) => {
        // Only show templates that are not assigned to a project (project_id = null).
        this.templates = templates.filter((template) => template.projectId == null);
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
      },
    });
  }

  isExcluded(id: number): boolean {
    return (this.data.excludeTemplateIds || []).includes(id);
  }

  onSelect(event: MatSelectionListChange): void {
    const selected = event.options.filter((o) => o.selected).map((o) => o.value as number);
    this.selectedTemplateId = selected.length ? selected[0] : null;
  }

  confirm(): void {
    this.dialogRef.close(this.selectedTemplateId);
  }

  close(): void {
    this.dialogRef.close(null);
  }
}
