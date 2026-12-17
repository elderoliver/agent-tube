import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Agent, ProviderOption } from '../../../core/models/agent';
import { AgentService } from '../../../core/services/agent.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface AgentFormData {
  agent: Agent | null;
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

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<AgentFormComponent>,
    private agentService: AgentService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: AgentFormData,
  ) {
    this.form = this.fb.group({
      name: ['', [Validators.required, Validators.maxLength(100)]],
      apiVendor: ['openai', Validators.required],
      model: [''],
      customModel: [''],
      prompt: ['', Validators.maxLength(10000)],
    });
  }

  get isEdit(): boolean {
    return !!this.data?.agent;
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
    const models = this.modelsFor(agent.apiVendor);
    if (models.includes(agent.model)) {
      this.form.patchValue({ model: agent.model });
      this.useCustomModel = false;
    } else {
      this.form.patchValue({ model: CUSTOM_MODEL, customModel: agent.model });
      this.useCustomModel = true;
    }
  }

  modelsFor(vendor: string): string[] {
    const provider = this.providers.find((p) => p.value === vendor);
    return provider ? provider.models : [];
  }

  onVendorChange(): void {
    this.form.patchValue({ model: '', customModel: '' });
    this.useCustomModel = false;
  }

  onModelChange(value: string): void {
    this.useCustomModel = value === CUSTOM_MODEL;
  }

  get effectiveModel(): string {
    return this.useCustomModel
      ? (this.form.value.customModel || '').trim()
      : (this.form.value.model || '').trim();
  }

  save(): void {
    this.form.markAllAsTouched();
    this.serverError = null;
    if (this.form.get('name')?.invalid) {
      return;
    }
    const model = this.effectiveModel;
    if (!model) {
      this.serverError = 'Model is required.';
      return;
    }
    const payload = {
      name: (this.form.value.name as string).trim(),
      apiVendor: this.form.value.apiVendor as string,
      model,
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
