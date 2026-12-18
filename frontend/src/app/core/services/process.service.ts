import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { PreEditJobStatus, ProcessStartResponse } from '../models/job';
import { Transcript } from '../models/transcript';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class ProcessService {
  constructor(private api: ApiService) {}

  /** Starts (or resumes) the pre-editing transcription job for a project. */
  startPreEdit(projectId: number): Observable<ProcessStartResponse> {
    return this.api.post<ProcessStartResponse>(`/projects/${projectId}/pre-edit/start`);
  }

  /** Returns the latest pre-editing job state. */
  getPreEditStatus(projectId: number): Observable<PreEditJobStatus> {
    return this.api.get<PreEditJobStatus>(`/projects/${projectId}/pre-edit/status`);
  }

  /** Returns the saved transcript, or null when it has not been generated yet. */
  getTranscript(projectId: number): Observable<Transcript | null> {
    return this.api.get<Transcript | null>(`/projects/${projectId}/pre-edit/transcript`);
  }
}
