import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import {
  AGENT_PROMPT_VARIABLES,
  Agent,
  ProviderModelOption,
  ProviderOption,
  effortLabel as formatEffortLabel,
} from '../../../core/models/agent';
import { AgentService } from '../../../core/services/agent.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface AgentFormData {
  agent: Agent | null;
  /** Standard prompt template offered when creating a new agent. */
  standardPrompt?: string;
  /** Variables the prompt must include (defaults to ``AGENT_PROMPT_VARIABLES``). */
  requiredVariables?: string[];
}

const CUSTOM_MODEL = '__custom__';

@Component({
  selector: 'agent-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './agent-form.component.html',
  styleUrls: ['./agent-form.component.scss'],
})
export class AgentFormComponent implements OnInit {
  form: FormGroup;
  providers: ProviderOption[] = [];
  loadingProviders = true;
  loading = false;
  serverError: string | null = null;
  useCustomModel = false;
  readonly customModelSentinel = CUSTOM_MODEL;
  readonly requiredVariables: string[];
  promptSubmitted = false;

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<AgentFormComponent>,
    private agentService: AgentService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: AgentFormData,
  ) {
    this.requiredVariables = this.data?.requiredVariables ?? [...AGENT_PROMPT_VARIABLES];
    this.form = this.fb.group({
      name: ['', [Validators.required, Validators.maxLength(100)]],
      apiVendor: ['openai', Validators.required],
      model: [''],
      customModel: [''],
      effort: [''],
      prompt: ['', Validators.maxLength(10000)],
    });
    if (!this.data?.agent && this.data?.standardPrompt) {
      this.form.patchValue({ prompt: this.data.standardPrompt });
    }
  }

  get isEdit(): boolean {
    return !!this.data?.agent;
  }

  get standardPrompt(): string | null {
    return this.data?.standardPrompt ?? null;
  }

  /** Required prompt placeholders missing from the current prompt text. */
  get missingPromptVariables(): string[] {
    const prompt = (this.form.value.prompt as string) || '';
    return this.requiredVariables
      .filter((name) => !prompt.includes(this.formatVariable(name)))
      .map((name) => this.formatVariable(name));
  }

  /** Shows the missing-variable error once the prompt was touched or save was attempted. */
  get promptError(): string | null {
    if (!this.promptSubmitted && !this.form.get('prompt')?.touched) {
      return null;
    }
    const missing = this.missingPromptVariables;
    if (missing.length === 0) {
      return null;
    }
    return `Prompt must include all required variables: ${missing.join(', ')}.`;
  }

  formatVariable(name: string): string {
    return `{${name}}`;
  }

  useStandardPrompt(): void {
    if (!this.standardPrompt) {
      return;
    }
    this.form.patchValue({ prompt: this.standardPrompt });
    this.form.get('prompt')?.markAsTouched();
  }

  ngOnInit(): void {
    this.agentService.getProviders().subscribe({
      next: (providers) => {
        this.providers = providers;
        this.loadingProviders = false;
        if (this.data?.agent) {
          this.populate(this.data.agent);
        }
      },
      error: (err) => {
        this.loadingProviders = false;
        this.serverError = err.message;
      },
    });
  }

  populate(agent: Agent): void {
    this.form.patchValue({
      name: agent.name,
      apiVendor: agent.apiVendor,
      prompt: agent.prompt,
    });
    const savedEffort = (agent.effort || '').toLowerCase();
    const known = this.modelsFor(agent.apiVendor).find((m) => m.value === agent.model);
    if (known) {
      this.form.patchValue({
        model: agent.model,
        effort: this.resolveEffort(known.efforts, known.defaultEffort, savedEffort),
      });
      this.useCustomModel = false;
    } else {
      const providerEfforts = this.providerEfforts(agent.apiVendor);
      this.form.patchValue({
        model: CUSTOM_MODEL,
        customModel: agent.model,
        effort: this.resolveEffort(providerEfforts, '', savedEffort),
      });
      this.useCustomModel = true;
    }
  }

  modelsFor(vendor: string): ProviderModelOption[] {
    const provider = this.providers.find((p) => p.value === vendor);
    return provider ? provider.models : [];
  }

  providerEfforts(vendor: string): string[] {
    const provider = this.providers.find((p) => p.value === vendor);
    return provider?.efforts ?? [];
  }

  /** Picks the saved effort when still valid, otherwise the model default / first option. */
  private resolveEffort(efforts: string[], defaultEffort: string | undefined, saved: string): string {
    if (saved && efforts.includes(saved)) {
      return saved;
    }
    if (defaultEffort && efforts.includes(defaultEffort)) {
      return defaultEffort;
    }
    return efforts[0] ?? '';
  }

  /** Effort values selectable for the current model (empty until a model is chosen). */
  get effortOptions(): string[] {
    const vendor = (this.form.value.apiVendor as string) || '';
    if (this.useCustomModel) {
      return this.providerEfforts(vendor);
    }
    const model = this.modelsFor(vendor).find((m) => m.value === this.form.value.model);
    return model?.efforts ?? [];
  }

  effortLabel(effort: string): string {
    return formatEffortLabel(effort);
  }

  onVendorChange(): void {
    this.form.patchValue({ model: '', customModel: '', effort: '' });
    this.useCustomModel = false;
  }

  onModelChange(value: string): void {
    this.useCustomModel = value === CUSTOM_MODEL;
    if (this.useCustomModel) {
      // Custom models accept every effort of the provider; empty means default.
      this.form.patchValue({ effort: '' });
      return;
    }
    const model = this.modelsFor(this.form.value.apiVendor as string).find((m) => m.value === value);
    this.form.patchValue({
      effort: this.resolveEffort(model?.efforts ?? [], model?.defaultEffort, ''),
    });
  }

  onCustomModelChange(): void {
    // Keep the chosen effort; it is cleared by ``onModelChange`` when the sentinel
    // is picked and invalid values fall back to the provider default.
    const efforts = this.providerEfforts(this.form.value.apiVendor as string);
    const current = ((this.form.value.effort as string) || '').toLowerCase();
    if (current && !efforts.includes(current)) {
      this.form.patchValue({ effort: '' });
    }
  }

  get effectiveModel(): string {
    return this.useCustomModel
      ? (this.form.value.customModel || '').trim()
      : (this.form.value.model || '').trim();
  }

  get effectiveEffort(): string {
    return ((this.form.value.effort as string) || '').toLowerCase();
  }

  save(): void {
    this.form.markAllAsTouched();
    this.serverError = null;
    this.promptSubmitted = true;
    if (this.form.get('name')?.invalid) {
      return;
    }
    const model = this.effectiveModel;
    if (!model) {
      this.serverError = 'Model is required.';
      return;
    }
    // The prompt can only be saved when every required variable is present.
    if (this.missingPromptVariables.length > 0 || this.form.get('prompt')?.invalid) {
      return;
    }
    const payload = {
      name: (this.form.value.name as string).trim(),
      apiVendor: this.form.value.apiVendor as string,
      model,
      effort: this.effectiveEffort,
      prompt: this.form.value.prompt as string,
    };
    this.loading = true;
    const request = this.isEdit
      ? this.agentService.update(this.data.agent!.id, payload)
      : this.agentService.create(payload);
    request.subscribe({
      next: (agent) => {
        this.loading = false;
        this.notifications.success(this.isEdit ? 'Agent updated' : 'Agent created');
        this.dialogRef.close(agent);
      },
      error: (err) => {
        this.loading = false;
        this.serverError = err.message;
      },
    });
  }

  close(): void {
    this.dialogRef.close();
  }
}
