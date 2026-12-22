import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { GroupItem, TemplateGroup } from '../../../core/models/group';
import { GroupService } from '../../../core/services/group.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { ThemeToggleComponent } from '../../../core/components/theme-toggle/theme-toggle.component';
import { TemplatePickerComponent } from './template-picker.component';

@Component({
  selector: 'template-item-component',
  imports: [
    CommonModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatDialogModule,
    ThemeToggleComponent,
  ],
  templateUrl: './template-item.component.html',
  styleUrls: ['./template-item.component.scss'],
})
export class TemplateItemComponent implements OnInit {
  groupId: number;
  group: TemplateGroup | null = null;
  items: GroupItem[] = [];
  loading = true;
  error: string | null = null;

  constructor(
    private route: ActivatedRoute,
    private groupService: GroupService,
    private dialog: MatDialog,
    private notifications: NotificationService,
  ) {
    this.groupId = Number(this.route.snapshot.paramMap.get('groupId'));
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.groupService.getById(this.groupId).subscribe({
      next: (group) => {
        this.group = group;
        this.items = group.items || [];
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  addTemplate(): void {
    const excludeTemplateIds = this.items.map((i) => i.templateId);
    const ref = this.dialog.open(TemplatePickerComponent, {
      width: '440px',
      data: { excludeTemplateIds },
    });
    ref.afterClosed().subscribe((templateId: number | null) => {
      if (!templateId) {
        return;
      }
      this.groupService.addItem(this.groupId, templateId, 0).subscribe({
        next: () => {
          this.notifications.success('Template added');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }

  remove(item: GroupItem): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: {
        title: 'Remove template',
        message: `Remove "${item.templateName || 'Template #' + item.templateId}" from this group?`,
        confirmLabel: 'Remove',
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      this.groupService.removeItem(this.groupId, item.id).subscribe({
        next: () => {
          this.notifications.success('Template removed');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }

  moveUp(item: GroupItem): void {
    this.move(item, -1);
  }

  moveDown(item: GroupItem): void {
    this.move(item, 1);
  }

  private move(item: GroupItem, direction: -1 | 1): void {
    const index = this.items.findIndex((i) => i.id === item.id);
    const otherIndex = index + direction;
    if (index < 0 || otherIndex < 0 || otherIndex >= this.items.length) {
      return;
    }
    const other = this.items[otherIndex];
    forkJoin([
      this.groupService.updateItem(this.groupId, item.id, other.sortOrder),
      this.groupService.updateItem(this.groupId, other.id, item.sortOrder),
    ]).subscribe({
      next: () => this.load(),
      error: (err) => this.notifications.error(err.message),
    });
  }
}
