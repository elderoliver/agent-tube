import { AppliedEffect } from './effect';

export type ResourceType =
  | 'IMAGE'
  | 'VIDEO'
  | 'AUDIO'
  | 'PROMPT_IMAGE'
  | 'PROMPT_VIDEO'
  | 'PROMPT_AUDIO';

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
  /** Explicit ordering; `null` when not set (unset resources are listed last). */
  sortOrder?: number | null;
  /** Video timestamp where the resource starts appearing (`MM:SS`, e.g. `"01:35"`). */
  timeIni?: string | null;
  effects?: AppliedEffect[];
  createdAt?: string;
  updatedAt?: string;
}

export const RESOURCE_TYPES: { value: ResourceType; label: string }[] = [
  { value: 'IMAGE', label: 'Image' },
  { value: 'VIDEO', label: 'Video' },
  { value: 'AUDIO', label: 'Audio' },
  { value: 'PROMPT_IMAGE', label: 'Prompt Image' },
  { value: 'PROMPT_VIDEO', label: 'Prompt Video' },
  { value: 'PROMPT_AUDIO', label: 'Prompt Audio' },
];

export function isFileType(type: string): boolean {
  return type === 'IMAGE' || type === 'VIDEO' || type === 'AUDIO';
}

export function isPromptType(type: string): boolean {
  return type === 'PROMPT_IMAGE' || type === 'PROMPT_VIDEO' || type === 'PROMPT_AUDIO';
}

export function isUrl(value: string | null | undefined): boolean {
  return !!value && (value.startsWith('http://') || value.startsWith('https://'));
}
