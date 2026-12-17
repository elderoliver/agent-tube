import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTabsModule } from '@angular/material/tabs';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { Template, templateCutsVideo, templateTypeLabel } from '../../../core/models/template';
import { TemplateService } from '../../../core/services/template.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { TemplateFormComponent } from './template-form.component';
import { GroupPickerComponent } from './group-picker.component';

@Component({
  selector: 'template-component',
  imports: [
    CommonModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatTabsModule,
    MatDialogModule,
  ],
  templateUrl: './template.component.html',
  styleUrls: ['./template.component.scss'],
})
export class TemplateComponent implements OnInit {
  templates: Template[] = [];
  loading = true;
  error: string | null = null;
  typeFilter: number | null = null;

  constructor(
    private templateService: TemplateService,
    private dialog: MatDialog,
    private router: Router,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.templateService.list(this.typeFilter ?? undefined).subscribe({
      next: (data) => {
        this.templates = data;
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  typeLabel(type: number): string {
    return templateTypeLabel(type);
  }

  cutsVideo(template: Template): boolean {
    return templateCutsVideo(template);
  }

  onTabChange(index: number): void {
    this.typeFilter = index === 0 ? null : index;
    this.load();
  }

  openCreate(): void {
    const ref = this.dialog.open(TemplateFormComponent, {
      width: '520px',
      data: { template: null },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  openEdit(template: Template): void {
    const ref = this.dialog.open(TemplateFormComponent, {
      width: '520px',
      data: { template },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  delete(template: Template): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: {
        title: 'Delete template',
        message: `Delete "${template.name}"? Its resources, effects, and group assignments will also be removed.`,
        confirmLabel: 'Delete',
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      this.templateService.delete(template.id).subscribe({
        next: () => {
          this.notifications.success('Template deleted');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }

  addToGroup(template: Template): void {
    this.dialog.open(GroupPickerComponent, {
      width: '440px',
      data: { template },
    });
  }

  openDetail(template: Template): void {
    this.router.navigate(['/configuration/templates', template.id]);
  }
}
