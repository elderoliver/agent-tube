import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import {
  AGENT_PROMPT_VARIABLES,
  Agent,
  effortLabel as formatEffortLabel,
  providerLabel,
} from '../../../core/models/agent';
import { AgentService } from '../../../core/services/agent.service';
import { NotificationService } from '../../../core/services/notification.service';
import { AppHeaderComponent } from '../../../core/components/app-header/app-header.component';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { AgentFormComponent, AgentFormData } from './agent-form.component';

/** Standard video-editing prompt offered when creating a new agent. */
export const STANDARD_AGENT_PROMPT_TEMPLATE = `You are an expert video editor.

Basic Information about this video:

Language: {language_name}
File Name: {file_name}
Duration: {duration}
Output size: {output_size}


Now you receive a video transcription below:

{video_transcription}

Your function is to suggest tips based on the options below:

{templates}


You need to suggest this kind of template `;

@Component({
  selector: 'agents-component',
  imports: [
    CommonModule,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatDialogModule,
    AppHeaderComponent,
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

  /** Human readable reasoning effort shown on the agent card. */
  effortLabel(effort: string): string {
    return formatEffortLabel(effort);
  }

  /** Decorative avatar icon matching the agent provider. */
  providerIcon(vendor: string): string {
    switch (vendor) {
      case 'openai':
        return 'auto_awesome';
      case 'deepseek':
        return 'travel_explore';
      default:
        return 'smart_toy';
    }
  }

  /** Returns the required prompt placeholders missing from ``prompt``. */
  missingPromptVariables(prompt: string): string[] {
    const text = prompt || '';
    return AGENT_PROMPT_VARIABLES.filter((name) => !text.includes(`{${name}}`)).map(
      (name) => `{${name}}`,
    );
  }

  private formData(agent: Agent | null): AgentFormData {
    return {
      agent,
      standardPrompt: STANDARD_AGENT_PROMPT_TEMPLATE,
      requiredVariables: [...AGENT_PROMPT_VARIABLES],
    };
  }

  openCreate(): void {
    const ref = this.dialog.open(AgentFormComponent, {
      width: '560px',
      maxWidth: '92vw',
      data: this.formData(null),
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  openEdit(agent: Agent): void {
    const ref = this.dialog.open(AgentFormComponent, {
      width: '560px',
      maxWidth: '92vw',
      data: this.formData(agent),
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
