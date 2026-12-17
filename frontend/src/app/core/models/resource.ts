import { AppliedEffect } from './effect';

export type ResourceType = 'IMAGE' | 'VIDEO' | 'AUDIO' | 'PROMPT_VIDEO' | 'PROMPT_AUDIO';

export interface TemplateResource {
  id: number;
  templateId: number;
  type: ResourceType;
  prompt?: string | null;
  filePath?: string | null;
  sizeX?: number | null;
  sizeY?: number | null;
  positionX?: number | null;
  positionY?: number | null;
  sortOrder: number;
  effects?: AppliedEffect[];
  createdAt?: string;
  updatedAt?: string;
}

export const RESOURCE_TYPES: { value: ResourceType; label: string }[] = [
  { value: 'IMAGE', label: 'Image' },
  { value: 'VIDEO', label: 'Video' },
  { value: 'AUDIO', label: 'Audio' },
  { value: 'PROMPT_VIDEO', label: 'Prompt Video' },
  { value: 'PROMPT_AUDIO', label: 'Prompt Image' },
  { value: 'PROMPT_AUDIO', label: 'Prompt Audio' },
];

export function isFileType(type: string): boolean {
  return type === 'IMAGE' || type === 'VIDEO' || type === 'AUDIO';
}

export function isPromptType(type: string): boolean {
  return type === 'PROMPT_VIDEO' || type === 'PROMPT_AUDIO';
}

export function isUrl(value: string | null | undefined): boolean {
  return !!value && (value.startsWith('http://') || value.startsWith('https://'));
}
