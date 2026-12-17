import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { Template, templateCutsVideo, templateTypeLabel } from '../../../core/models/template';
import { TemplateResource, isUrl } from '../../../core/models/resource';
import { TemplateService } from '../../../core/services/template.service';
import { ResourceService } from '../../../core/services/resource.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { ResourceFormComponent } from './resource-form.component';

@Component({
  selector: 'template-resource',
  imports: [
    CommonModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatDialogModule,
  ],
  templateUrl: './template-resource.component.html',
  styleUrls: ['./template-resource.component.scss'],
})
export class TemplateResourceComponent implements OnInit {
  templateId: number;
  template: Template | null = null;
  resources: TemplateResource[] = [];
  loading = true;
  error: string | null = null;

  constructor(
    private route: ActivatedRoute,
    private templateService: TemplateService,
    private resourceService: ResourceService,
    private dialog: MatDialog,
    private notifications: NotificationService,
  ) {
    this.templateId = Number(this.route.snapshot.paramMap.get('templateId'));
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.templateService.getById(this.templateId).subscribe({
      next: (template) => {
        this.template = template;
        this.resources = template.resources || [];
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

  cutsVideo(): boolean {
    return this.template ? templateCutsVideo(this.template) : false;
  }

  isUrl(value: string | null | undefined): boolean {
    return isUrl(value);
  }

  openCreate(): void {
    const ref = this.dialog.open(ResourceFormComponent, {
      width: '520px',
      data: { templateId: this.templateId, resource: null },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  openEdit(resource: TemplateResource): void {
    const ref = this.dialog.open(ResourceFormComponent, {
      width: '520px',
      data: { templateId: this.templateId, resource },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  remove(resource: TemplateResource): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: {
        title: 'Remove resource',
        message: `Remove this ${resource.type} resource?`,
        confirmLabel: 'Remove',
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      this.resourceService.delete(resource.id).subscribe({
        next: () => {
          this.notifications.success('Resource removed');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }
}
