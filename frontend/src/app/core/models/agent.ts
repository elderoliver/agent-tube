export interface Agent {
  id: number;
  name: string;
  apiVendor: string;
  model: string;
  /** Reasoning effort requested from the provider; empty uses the provider default. */
  effort?: string;
  prompt: string;
  createdAt?: string;
  updatedAt?: string;
}

export interface ProviderModelOption {
  /** Model identifier sent to the provider, e.g. `gpt-6.3-astra`. */
  value: string;
  /** Human readable name shown in the model select. */
  label?: string;
  /** Reasoning effort values accepted by this model. */
  efforts: string[];
  /** Effort preselected when the model is chosen. */
  defaultEffort?: string;
}

export interface ProviderOption {
  value: string;
  label: string;
  /** Reasoning effort values accepted by every model of the provider (custom models). */
  efforts?: string[];
  models: ProviderModelOption[];
}

export function providerLabel(vendor: string): string {
  return vendor === 'openai' ? 'OpenAI' : vendor === 'deepseek' ? 'DeepSeek' : vendor;
}

const EFFORT_LABELS: Record<string, string> = {
  none: 'None',
  minimal: 'Minimal',
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  xhigh: 'Extra high',
  max: 'Max',
};

/** Human readable label for a reasoning effort value (e.g. `xhigh` → `Extra high`). */
export function effortLabel(effort: string): string {
  const key = (effort || '').toLowerCase();
  if (EFFORT_LABELS[key]) {
    return EFFORT_LABELS[key];
  }
  return key ? key.charAt(0).toUpperCase() + key.slice(1) : '';
}

/** Variables every agent prompt must include; filled by the pre-editing process. */
export const AGENT_PROMPT_VARIABLES = [
  'language_name',
  'file_name',
  'duration',
  'output_size',
  'video_transcription',
  'templates',
] as const;
