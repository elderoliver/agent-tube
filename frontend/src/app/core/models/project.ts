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
  videoPrompt?: string | null;
  audioPrompt?: string | null;
  cutDuration?: number;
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
  hasAudio?: number;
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
  videoPrompt?: string | null;
  audioPrompt?: string | null;
  cutDuration?: number;
  outputWidth?: number | null;
  outputHeight?: number | null;
  keepAudio?: boolean;
  exportFps?: number;
  exportCodec?: string;
  exportAudioCodec?: string;
  exportBitrate?: string | null;
}
