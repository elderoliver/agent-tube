import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import {
  OptionalFlag,
  Template,
  durationLabel,
  flagLabel,
  optionalLabel,
  templateCutsVideo,
  templateKeepsAudio,
} from '../../../core/models/template';
import { TemplateService } from '../../../core/services/template.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { ThemeToggleComponent } from '../../../core/components/theme-toggle/theme-toggle.component';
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
    MatDialogModule,
    ThemeToggleComponent,
  ],
  templateUrl: './template.component.html',
  styleUrls: ['./template.component.scss'],
})
export class TemplateComponent implements OnInit {
  templates: Template[] = [];
  loading = true;
  error: string | null = null;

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
    this.templateService.list().subscribe({
      next: (data) => {
        // Only show templates that are not assigned to a project (project_id = null).
        this.templates = data.filter((template) => template.projectId == null);
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  durationLabel = durationLabel;
  optionalLabel = optionalLabel;
  flagLabel = flagLabel;

  cutsVideo(template: Template): OptionalFlag {
    return templateCutsVideo(template);
  }

  keepsAudio(template: Template): OptionalFlag {
    return templateKeepsAudio(template);
  }

  /** Human-readable size summary, e.g. `1920 × 1080` or `Not set`. */
  sizeLabel(template: Template): string {
    if (template.sizeX == null && template.sizeY == null) {
      return 'Not set';
    }
    return `${optionalLabel(template.sizeX)} × ${optionalLabel(template.sizeY)}`;
  }

  /** Decorative icon reflecting the "keep audio" flag (help icon when not set). */
  audioIcon(template: Template): string {
    const value = this.keepsAudio(template);
    if (value === null) {
      return 'help_outline';
    }
    return value ? 'volume_up' : 'volume_off';
  }

  /** Decorative icon reflecting the "cut video" flag (help icon when not set). */
  videoIcon(template: Template): string {
    const value = this.cutsVideo(template);
    if (value === null) {
      return 'help_outline';
    }
    return value ? 'content_cut' : 'movie';
  }

  openCreate(): void {
    const ref = this.dialog.open(TemplateFormComponent, {
      width: '560px',
      maxWidth: '92vw',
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
      width: '560px',
      maxWidth: '92vw',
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
