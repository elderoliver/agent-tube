import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { Agent, providerLabel } from '../../../core/models/agent';
import { AgentService } from '../../../core/services/agent.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { AgentFormComponent } from './agent-form.component';

@Component({
  selector: 'agents-component',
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
  templateUrl: './agents.component.html',
  styleUrls: ['./agents.component.scss'],
})
export class AgentsComponent implements OnInit {
  agents: Agent[] = [];
  loading = true;
  error: string | null = null;

  constructor(
    private agentService: AgentService,
    private dialog: MatDialog,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.agentService.list().subscribe({
      next: (data) => {
        this.agents = data;
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  providerLabel(vendor: string): string {
    return providerLabel(vendor);
  }

  openCreate(): void {
    const ref = this.dialog.open(AgentFormComponent, {
      width: '480px',
      data: { agent: null },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  openEdit(agent: Agent): void {
    const ref = this.dialog.open(AgentFormComponent, {
      width: '480px',
      data: { agent },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  delete(agent: Agent): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: {
        title: 'Delete agent',
        message: `Delete "${agent.name}"? Projects referencing it will keep their configuration but lose the agent reference.`,
        confirmLabel: 'Delete',
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      this.agentService.delete(agent.id).subscribe({
        next: () => {
          this.notifications.success('Agent deleted');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }
}
