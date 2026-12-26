import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { ProjectService } from '../../core/services/project.service';
import { NotificationService } from '../../core/services/notification.service';
import { AppHeaderComponent } from '../../core/components/app-header/app-header.component';

@Component({
  selector: 'start-component',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    RouterLink,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    AppHeaderComponent,
  ],
  templateUrl: './start.component.html',
  styleUrls: ['./start.component.scss'],
})
export class StartComponent {
  form: FormGroup;
  submitting = false;
  serverError: string | null = null;

  constructor(
    private fb: FormBuilder,
    private projectService: ProjectService,
    private router: Router,
    private notifications: NotificationService,
  ) {
    this.form = this.fb.group({ name: ['', [Validators.required]] });
  }

  submit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    this.submitting = true;
    this.serverError = null;
    const name = (this.form.value.name as string).trim();
    this.projectService.create(name).subscribe({
      next: (project) => {
        this.submitting = false;
        this.notifications.success('Project created');
        this.router.navigate(['/project', project.id]);
      },
      error: (err) => {
        this.submitting = false;
        this.serverError = err.message;
        this.notifications.error(err.message);
      },
    });
  }
}
