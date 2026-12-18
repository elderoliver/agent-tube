import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { TemplateGroup } from '../../../core/models/group';
import { Template, templateTypeLabel } from '../../../core/models/template';
import { Project } from '../../../core/models/project';
import { GroupService } from '../../../core/services/group.service';
import { ProjectService } from '../../../core/services/project.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface GroupSelection {
  groupId: number;
  templateIds: number[];
}

@Component({
  selector: 'select-template-group-component',
  imports: [
    CommonModule,
    MatButtonModule,
    MatCardModule,
    MatCheckboxModule,
    MatChipsModule,
    MatIconModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './select-template-group.component.html',
  styleUrls: ['./select-template-group.component.scss'],
})
export class SelectTemplateGroupComponent implements OnInit {
  @Input() project: Project | null = null;
  @Output() selection = new EventEmitter<GroupSelection>();
  @Output() back = new EventEmitter<void>();

  groups: TemplateGroup[] = [];
  loadingGroups = true;
  groupsError: string | null = null;

  selectedGroup: TemplateGroup | null = null;
  templates: Template[] = [];
  loadingTemplates = false;
  templatesError: string | null = null;

  selectedTemplateIds = new Set<number>();

  constructor(
    private groupService: GroupService,
    private projectService: ProjectService,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    this.loadGroups();
  }

  loadGroups(): void {
    this.loadingGroups = true;
    this.groupsError = null;
    this.groupService.list().subscribe({
      next: (groups) => {
        this.groups = groups;
        this.loadingGroups = false;
        const savedGroupId = this.project?.groupTemplateId;
        if (savedGroupId && this.groups.some((g) => g.id === savedGroupId)) {
          this.openGroup(savedGroupId, true);
        }
      },
      error: (err) => {
        this.loadingGroups = false;
        this.groupsError = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  selectGroup(group: TemplateGroup): void {
    this.openGroup(group.id, false);
  }

  openGroup(groupId: number, preselectSaved: boolean): void {
    this.selectedGroup = this.groups.find((g) => g.id === groupId) ?? null;
    this.loadingTemplates = true;
    this.templatesError = null;
    this.groupService.getById(groupId).subscribe({
      next: (group) => {
        this.selectedGroup = group;
        this.templates = group.templates || [];
        this.selectedTemplateIds = new Set(this.templates.map((t) => t.id));
        this.loadingTemplates = false;
        if (preselectSaved) {
          this.applySavedSelection();
        }
      },
      error: (err) => {
        this.loadingTemplates = false;
        this.templatesError = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  private applySavedSelection(): void {
    if (!this.project) {
      return;
    }
    this.projectService.getSelection(this.project.id).subscribe({
      next: (selected) => {
        const ids = selected.map((s) => s.id);
        if (ids.length) {
          this.selectedTemplateIds = new Set(ids);
        }
      },
      error: () => {},
    });
  }

  changeGroup(): void {
    this.selectedGroup = null;
    this.templates = [];
    this.selectedTemplateIds.clear();
    this.templatesError = null;
  }

  isSelected(templateId: number): boolean {
    return this.selectedTemplateIds.has(templateId);
  }

  toggleTemplate(templateId: number, checked: boolean): void {
    if (checked) {
      this.selectedTemplateIds.add(templateId);
    } else {
      this.selectedTemplateIds.delete(templateId);
    }
  }

  get allSelected(): boolean {
    return this.templates.length > 0 && this.selectedTemplateIds.size === this.templates.length;
  }

  toggleAll(checked: boolean): void {
    if (checked) {
      this.selectedTemplateIds = new Set(this.templates.map((t) => t.id));
    } else {
      this.selectedTemplateIds.clear();
    }
  }

  get selectedCount(): number {
    return this.selectedTemplateIds.size;
  }

  continue(): void {
    if (!this.selectedGroup || this.selectedTemplateIds.size === 0) {
      return;
    }
    const templateIds = this.templates
      .filter((t) => this.selectedTemplateIds.has(t.id))
      .map((t) => t.id);
    this.selection.emit({ groupId: this.selectedGroup.id, templateIds });
  }

  typeLabel(type: number): string {
    return templateTypeLabel(type);
  }
}
