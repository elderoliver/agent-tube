import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { MatCardModule } from '@angular/material/card';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatChipsModule } from '@angular/material/chips';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { Project, statusLabel, stepLabel } from '../../core/models/project';
import { ProjectService } from '../../core/services/project.service';
import { NotificationService } from '../../core/services/notification.service';

@Component({
  selector: 'recent-projects-component',
  imports: [
    CommonModule,
    MatCardModule,
    MatProgressSpinnerModule,
    MatChipsModule,
    MatButtonModule,
    MatIconModule,
  ],
  templateUrl: './recent-projects.component.html',
  styleUrls: ['./recent-projects.component.scss'],
})
export class RecentProjectsComponent implements OnInit {
  projects: Project[] = [];
  loading = true;
  error: string | null = null;

  constructor(
    private projectService: ProjectService,
    private router: Router,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.projectService.list().subscribe({
      next: (data) => {
        this.projects = data;
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  stepLabel(step: number): string {
    return stepLabel(step);
  }

  statusLabel(status: string): string {
    return statusLabel(status);
  }

  /** True when the final video was rendered (step 3 / status `DONE`). */
  isDone(project: Project): boolean {
    return project.step >= 3 || project.status === 'DONE';
  }

  open(project: Project): void {
    this.router.navigate(['/project', project.id]);
  }

  retry(): void {
    this.load();
  }
}
