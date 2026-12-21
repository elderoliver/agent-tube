import { TemplateResource } from './resource';
import { AppliedEffect } from './effect';

/**
 * Tri-state template flag: `1` = on, `0` = off, `null` = not set.
 * When a flag is not set the editing agent decides its behaviour.
 */
export type OptionalFlag = 0 | 1 | null;

export interface Template {
  id: number;
  projectId?: number | null;
  name: string;
  /** Target duration in seconds; `null` when not set. */
  duration?: number | null;
  prompt: string;
  transparency: number;
  sizeX?: number | null;
  sizeY?: number | null;
  /** 1 = keep the source audio, 0 = remove it, null = not set. */
  keepAudio?: number | null;
  /** 1 = cut the source video, 0 = keep it, null = not set. */
  cutVideo?: number | null;
  /** Backward-compatible inverse of `cutVideo`; null when not set. */
  keepVideo?: number | null;
  resourceCount?: number;
  effectCount?: number;
  resources?: TemplateResource[];
  effects?: AppliedEffect[];
  createdAt?: string;
  updatedAt?: string;
}

/**
 * Whether the template cuts the source video.
 * `cutVideo` is stored as 1 = cut; the legacy `keepVideo` flag (1 = keep) is
 * used as fallback when `cutVideo` is absent. Returns `null` when not set.
 */
export function templateCutsVideo(template: Pick<Template, 'cutVideo' | 'keepVideo'>): OptionalFlag {
  const value = template.cutVideo ?? (template.keepVideo == null ? null : template.keepVideo ? 0 : 1);
  return value == null ? null : value ? 1 : 0;
}

/**
 * Whether the template keeps the source audio. Returns `null` when not set.
 */
export function templateKeepsAudio(template: Pick<Template, 'keepAudio'>): OptionalFlag {
  const value = template.keepAudio;
  return value == null ? null : value ? 1 : 0;
}

/** Human-readable label for a tri-state flag: Yes / No / Not set. */
export function flagLabel(value: OptionalFlag): string {
  if (value === null) {
    return 'Not set';
  }
  return value ? 'Yes' : 'No';
}

/** Human-readable label for an optional value; 'Not set' when null/undefined. */
export function optionalLabel(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') {
    return 'Not set';
  }
  return String(value);
}

/** Human-readable duration label; 'Not set' when the duration is null. */
export function durationLabel(template: Pick<Template, 'duration'>): string {
  return template.duration == null ? 'Not set' : `${template.duration}s`;
}
