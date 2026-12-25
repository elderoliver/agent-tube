import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { TemplateGroup } from '../../../core/models/group';
import { GroupService } from '../../../core/services/group.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { ThemeToggleComponent } from '../../../core/components/theme-toggle/theme-toggle.component';
import { GroupFormComponent } from './group-form.component';

@Component({
  selector: 'template-group-component',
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
  templateUrl: './template-group.component.html',
  styleUrls: ['./template-group.component.scss'],
})
export class TemplateGroupComponent implements OnInit {
  groups: TemplateGroup[] = [];
  loading = true;
  error: string | null = null;

  constructor(
    private groupService: GroupService,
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
    this.groupService.list().subscribe({
      next: (data) => {
        this.groups = data;
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  openCreate(): void {
    const ref = this.dialog.open(GroupFormComponent, {
      width: '520px',
      maxWidth: '92vw',
      data: { group: null },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  openEdit(group: TemplateGroup): void {
    const ref = this.dialog.open(GroupFormComponent, {
      width: '520px',
      maxWidth: '92vw',
      data: { group },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  delete(group: TemplateGroup): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: {
        title: 'Delete group',
        message: `Delete "${group.name}"? Its items will be removed and projects referencing it will lose the group reference.`,
        confirmLabel: 'Delete',
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      this.groupService.delete(group.id).subscribe({
        next: () => {
          this.notifications.success('Group deleted');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }

  openItems(group: TemplateGroup): void {
    this.router.navigate(['/configuration/groups', group.id, 'items']);
  }

  /** Human-friendly template counter shown on the group card. */
  templateCountLabel(group: TemplateGroup): string {
    const count = group.templateCount ?? 0;
    return count === 1 ? '1 template' : `${count} templates`;
  }
}
