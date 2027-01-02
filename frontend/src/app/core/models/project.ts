import { Template } from './template';

export interface Project {
  id: number;
  name: string;
  step: number;
  status: string;
  sourceFile?: string | null;
  folderPath?: string;
  originalFileName?: string | null;
  fileSize?: number | null;
  posterPath?: string | null;
  agentId?: number | null;
  groupTemplateId?: number | null;
  outputWidth?: number | null;
  outputHeight?: number | null;
  keepAudio?: number;
  exportFps?: number;
  exportCodec?: string;
  exportAudioCodec?: string;
  exportBitrate?: string | null;
  duration?: number | null;
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  createdAt?: string;
  updatedAt?: string;
}

export const STEP_LABELS: Record<number, string> = {
  0: 'Upload',
  1: 'Pre-Edit Done',
  2: 'Edit Done',
  3: 'Job Done',
};

export function stepLabel(step: number): string {
  return STEP_LABELS[step] ?? 'Upload';
}

/**
 * Human-readable labels for the workflow status codes stored by the backend.
 * Keeps the UI free of raw `SCREAMING_SNAKE_CASE` values.
 */
export const STATUS_LABELS: Record<string, string> = {
  CREATED: 'Created',
  UPLOADED: 'Video Uploaded',
  SETTINGS_SAVED: 'Settings Saved',
  PRE_EDIT_ANALYZING: 'Pre-Edit Analyzing',
  PRE_EDIT_REVIEW: 'Pre-Edit Review',
  PRE_EDIT_RENDERING: 'Pre-Edit Rendering',
  PRE_EDIT_DONE: 'Pre-Edit Done',
  EDIT_ANALYZING: 'Edit Analyzing',
  EDIT_REVIEW: 'Edit Review',
  EDIT_RENDERING: 'Edit Rendering',
  EDIT_DONE: 'Edit Done',
  DONE: 'Done',
  ERROR: 'Error',
};

export function statusLabel(status: string): string {
  if (!status) {
    return 'Unknown';
  }
  return STATUS_LABELS[status] ?? status;
}

/** A selected template on a project, with the project-template row metadata. */
export interface ProjectTemplate extends Template {
  projectTemplateId: number;
  phase: number;
  approved: number;
  removed: number;
  sortOrder: number;
}

/** Process settings payload sent to `PUT /projects/{id}/settings`. */
export interface ProjectSettings {
  outputWidth?: number | null;
  outputHeight?: number | null;
  keepAudio?: boolean;
  exportFps?: number;
  exportCodec?: string;
  exportAudioCodec?: string;
  exportBitrate?: string | null;
}
