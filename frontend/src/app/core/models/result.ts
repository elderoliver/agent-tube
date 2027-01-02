import { Project } from './project';

/** One entry of the render log returned by `GET /projects/{id}/job-done/log`. */
export interface RenderLogEntry {
  phase: string;
  title: string;
  detail: string;
  level: string;
  status: string;
  chips: string[];
  time: string | null;
  templateId?: number | null;
  resourceId?: number | null;
}

/** Render log payload of the last final render. */
export interface RenderLog {
  count: number;
  entries: RenderLogEntry[];
}

/** The rendered final video of a project (`GET /projects/{id}/result`). */
export interface FinalFile {
  name: string;
  size: number;
  duration: number;
  width: number;
  height: number;
  fps: number;
  url: string;
  downloadUrl: string;
  posterUrl: string;
}

/** Payload of `GET /projects/{id}/result`. */
export interface ProjectResult {
  project: Project;
  finalFile: FinalFile;
}

/** Payload of `POST /projects/{id}/cleanup`. */
export interface CleanupResult {
  freedBytes: number;
  freedMb: number;
  message: string;
}
