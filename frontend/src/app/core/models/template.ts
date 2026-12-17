import { TemplateResource } from './resource';
import { AppliedEffect } from './effect';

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
  /** Inverse of `keepVideo`: 1 means the video is cut. */
  cutVideo?: number;
  resourceCount?: number;
  effectCount?: number;
  resources?: TemplateResource[];
  effects?: AppliedEffect[];
  createdAt?: string;
  updatedAt?: string;
}

export function templateTypeLabel(type: number): string {
  return type === 1 ? 'Pre-editing' : 'Editing';
}

/**
 * Whether the template cuts the source video.
 * `keepVideo` is stored as 1 = keep; cutting is its inverse.
 */
export function templateCutsVideo(template: Pick<Template, 'keepVideo'>): boolean {
  return !template.keepVideo;
}
