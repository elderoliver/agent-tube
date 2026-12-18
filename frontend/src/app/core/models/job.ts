export type JobStatus = 'PENDING' | 'RUNNING' | 'SUCCESS' | 'ERROR';

/** Response of `POST /projects/{id}/pre-edit/start`. */
export interface ProcessStartResponse {
  jobId: number;
  status: JobStatus;
}

/** Latest pre-editing job state returned by `GET /projects/{id}/pre-edit/status`. */
export interface PreEditJobStatus {
  jobId: number;
  status: JobStatus;
  progress: number;
  message: string | null;
  error: string | null;
}
