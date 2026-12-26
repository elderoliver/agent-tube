import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatStepperModule } from '@angular/material/stepper';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Project, statusLabel } from '../../core/models/project';
import { ProjectService } from '../../core/services/project.service';
import { NotificationService } from '../../core/services/notification.service';
import { UploadComponent } from '../creating/upload/upload.component';
import {
  GroupSelection,
  SelectTemplateGroupComponent,
} from '../creating/select-template-group/select-template-group.component';
import { SettingsComponent } from '../creating/select-template-group/settings.component';
import { PreEditProcessComponent } from '../creating/pre-edit/pre-edit-process.component';
import { JobDoneComponent } from '../creating/job-done/job-done.component';
import { AppHeaderComponent } from '../../core/components/app-header/app-header.component';

@Component({
  selector: 'view-work-component',
  imports: [
    CommonModule,
    RouterLink,
    MatStepperModule,
    MatButtonModule,
    MatProgressSpinnerModule,
    UploadComponent,
    SelectTemplateGroupComponent,
    SettingsComponent,
    PreEditProcessComponent,
    JobDoneComponent,
    AppHeaderComponent,
  ],
  templateUrl: './view-work.component.html',
  styleUrls: ['./view-work.component.scss'],
})
export class ViewWorkComponent implements OnInit {
  project: Project | null = null;
  loading = true;
  error: string | null = null;
  selectedStep = 0;
  selection: GroupSelection | null = null;

  constructor(
    private route: ActivatedRoute,
    private projectService: ProjectService,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    if (!id) {
      this.error = 'Invalid project id.';
      this.loading = false;
      return;
    }
    this.load(id);
  }

  load(id: number): void {
    this.loading = true;
    this.error = null;
    this.projectService.getById(id).subscribe({
      next: (project) => {
        this.project = project;
        this.selectedStep = this.currentStepIndex;
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  get currentStepIndex(): number {
    if (!this.project) {
      return 0;
    }
    const { step, status } = this.project;
    if (step >= 3 || status === 'DONE') {
      return 4;
    }
    if (step >= 1) {
      return 3;
    }
    if (status === 'SETTINGS_SAVED') {
      return 3;
    }
    if (status && (status.startsWith('PRE_EDIT') || status.startsWith('EDIT'))) {
      return 3;
    }
    // A video has been uploaded; the template group can now be selected.
    if (status === 'UPLOADED') {
      return 1;
    }
    return 0;
  }

  statusLabel(status: string): string {
    return statusLabel(status);
  }

  onStepChange(event: { selectedIndex: number }): void {
    this.selectedStep = event.selectedIndex;
  }

  onUploaded(project: Project): void {
    this.project = project;
    this.selectedStep = this.currentStepIndex;
  }

  goToNextStep(): void {
    this.selectedStep = Math.min(this.selectedStep + 1, 4);
  }

  onGroupSelection(selection: GroupSelection): void {
    this.selection = selection;
    this.selectedStep = 2;
  }

  onSettingsSaved(project: Project): void {
    this.project = project;
    this.selectedStep = this.currentStepIndex;
  }

  /** The Job Done step finalized the project (`step = 3`, `status = 'DONE'`). */
  onProjectCompleted(project: Project): void {
    this.project = project;
    this.selectedStep = this.currentStepIndex;
  }

  goBackToUpload(): void {
    this.selectedStep = 0;
  }
}
