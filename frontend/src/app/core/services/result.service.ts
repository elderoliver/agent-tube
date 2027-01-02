import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { RenderJobStatus } from '../models/job';
import { Project } from '../models/project';
import { CleanupResult, ProjectResult, RenderLog } from '../models/result';
import { ApiService } from './api.service';

/**
 * Job Done endpoints (Step 10) and the final render job.
 *
 * The final video, its poster and the download are served by the backend as
 * plain URLs so the `<video>` element (HTTP Range) and the download anchor can
 * use them directly instead of going through `HttpClient`.
 */
@Injectable({ providedIn: 'root' })
export class ResultService {
  constructor(private api: ApiService) {}

  /**
   * Starts (or resumes) the final render of a project.
   *
   * Idempotent on the backend: an active render is returned as-is and an
   * existing final video yields a completed job. `force` re-encodes the video.
   */
  startRender(projectId: number, force = false): Observable<{ jobId: number; status: string }> {
    const query = force ? '?force=true' : '';
    return this.api.post<{ jobId: number; status: string }>(
      `/projects/${projectId}/job-done/start${query}`,
    );
  }

  /** Returns the latest final render job state. */
  getRenderStatus(projectId: number): Observable<RenderJobStatus> {
    return this.api.get<RenderJobStatus>(`/projects/${projectId}/job-done/status`);
  }

  /** Returns the render log entries of the last final render. */
  getRenderLog(projectId: number): Observable<RenderLog> {
    return this.api.get<RenderLog>(`/projects/${projectId}/job-done/log`);
  }

  /** Finalizes the project (`step = 3`, `status = 'DONE'`). */
  complete(projectId: number): Observable<Project> {
    return this.api.post<Project>(`/projects/${projectId}/complete`);
  }

  /** Returns the finalized project together with its final video details. */
  getResult(projectId: number): Observable<ProjectResult> {
    return this.api.get<ProjectResult>(`/projects/${projectId}/result`);
  }

  /** URL streamed with HTTP Range support (used as the video source). */
  getFileUrl(projectId: number): string {
    return `/api/projects/${projectId}/file`;
  }

  /** URL that downloads the final video (`Content-Disposition: attachment`). */
  getDownloadUrl(projectId: number): string {
    return `/api/projects/${projectId}/file?download=1`;
  }

  /** URL of the poster image of the project. */
  getPosterUrl(projectId: number): string {
    return `/api/projects/${projectId}/poster`;
  }

  /** Deletes the contents of the project `temp` folder only. */
  cleanup(projectId: number): Observable<CleanupResult> {
    return this.api.post<CleanupResult>(`/projects/${projectId}/cleanup`);
  }
}
