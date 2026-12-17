import { TemplateResource } from './resource';

export interface Template {
  id: number;
  projectId?: number | null;
  name: string;
  type: number;
  duration?: number | null;
  prompt: string;
  transparency: number;
  sizeX?: number | null;
  sizeY?: number | null;
  keepAudio: number;
  keepVideo: number;
  resourceCount?: number;
  effectCount?: number;
  resources?: TemplateResource[];
  effects?: unknown[];
  createdAt?: string;
  updatedAt?: string;
}

export function templateTypeLabel(type: number): string {
  return type === 1 ? 'Pre-editing' : 'Editing';
}
