export interface Agent {
  id: number;
  name: string;
  apiVendor: string;
  model: string;
  prompt: string;
  createdAt?: string;
  updatedAt?: string;
}

export interface ProviderOption {
  value: string;
  label: string;
  models: string[];
}

export function providerLabel(vendor: string): string {
  return vendor === 'openai' ? 'OpenAI' : vendor === 'deepseek' ? 'DeepSeek' : vendor;
}
