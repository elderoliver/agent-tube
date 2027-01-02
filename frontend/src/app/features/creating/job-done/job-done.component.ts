import {
  Component,
  ElementRef,
  EventEmitter,
  Input,
  OnDestroy,
  OnInit,
  Output,
  ViewChild,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { JobStatus, RenderJobStatus } from '../../../core/models/job';
import { Project } from '../../../core/models/project';
import { FinalFile, RenderLogEntry } from '../../../core/models/result';
import { NotificationService } from '../../../core/services/notification.service';
import { ResultService } from '../../../core/services/result.service';

const POLL_INTERVAL_MS = 2000;

@Component({
  selector: 'job-done-component',
  imports: [
    CommonModule,
    RouterLink,
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './job-done.component.html',
  styleUrls: ['./job-done.component.scss'],
})
export class JobDoneComponent implements OnInit, OnDestroy {
  @Input() project: Project | null = null;
  /** Emits the finalized project (`step = 3`, `status = 'DONE'`). */
  @Output() completed = new EventEmitter<Project>();

  @ViewChild('logBox') logBox: ElementRef<HTMLDivElement> | null = null;

  job: RenderJobStatus | null = null;
  finalFile: FinalFile | null = null;
  project_: Project | null = null;
  entries: RenderLogEntry[] = [];
  starting = false;
  cleaning = false;
  /** True while the state of an earlier render is being restored. */
  resuming = true;
  error: string | null = null;
  cleanupMessage: string | null = null;

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private destroyed = false;

  constructor(
    private resultService: ResultService,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    // Opening the step never starts a render: only `start()` (the button) does.
    this.resume();
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.stopPolling();
  }

  /** The project being finalized (the loaded copy wins over the input). */
  get current(): Project | null {
    return this.project_ || this.project;
  }

  get running(): boolean {
    return this.starting || this.job?.status === 'PENDING' || this.job?.status === 'RUNNING';
  }

  get progress(): number {
    return this.starting ? 0 : this.job?.progress ?? 0;
  }

  get statusMessage(): string {
    if (this.starting) {
      return 'Starting the final render...';
    }
    return this.job?.message || 'Rendering the final video...';
  }

  get ready(): boolean {
    return !!this.finalFile && !this.running && !this.error;
  }

  /** True when nothing was rendered yet: the user has to start the render. */
  get canStart(): boolean {
    return !this.resuming && !this.running && !this.finalFile && !this.error;
  }

  get videoUrl(): string | null {
    if (!this.finalFile || !this.current) {
      return null;
    }
    // The version keeps the browser from reusing a previously cached video.
    return `${this.resultService.getFileUrl(this.current.id)}?v=${this.finalFile.size}`;
  }

  get posterUrl(): string | null {
    return this.ready ? this.finalFile?.posterUrl ?? null : null;
  }

  get downloadUrl(): string | null {
    return this.current ? this.resultService.getDownloadUrl(this.current.id) : null;
  }

  /** Re-encodes the video even when a previous final file exists. */
  rerender(): void {
    this.start(true);
  }

  /**
   * Restores the state of an earlier render without starting a new one.
   *
   * A running render is polled again, a finished one shows its result and a
   * project without any render job stays in the idle state with the
   * "Start the final render" button.
   */
  private resume(): void {
    const project = this.current;
    if (!project) {
      this.resuming = false;
      return;
    }
    this.resuming = true;
    this.resultService.getRenderStatus(project.id).subscribe({
      next: (job) => {
        if (this.destroyed) {
          return;
        }
        this.resuming = false;
        this.job = job;
        this.loadLog();
        if (job.status === 'PENDING' || job.status === 'RUNNING') {
          this.poll();
        } else if (job.status === 'SUCCESS') {
          this.loadResult();
        } else if (job.status === 'ERROR') {
          this.error = job.error || 'The last final render failed.';
          this.scrollLog();
        }
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.resuming = false;
        // No render has been started for this project yet.
        if (err.code === 'JOB_NOT_FOUND') {
          return;
        }
        this.error = err.message;
      },
    });
  }

  /** Starts (or resumes) the final render and polls its progress. */
  start(force = false): void {
    if (!this.current || this.starting) {
      return;
    }
    this.starting = true;
    this.resuming = false;
    this.error = null;
    this.cleanupMessage = null;
    this.finalFile = null;
    this.job = null;
    this.entries = [];
    this.resultService.startRender(this.current.id, force).subscribe({
      next: (res) => {
        if (this.destroyed) {
          return;
        }
        this.starting = false;
        this.job = {
          jobId: res.jobId,
          status: res.status as JobStatus,
          progress: res.status === 'SUCCESS' ? 100 : 0,
          message: null,
          error: null,
        };
        this.poll();
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.starting = false;
        this.fail(err.message);
      },
    });
  }

  private poll(): void {
    this.stopPolling();
    this.refresh();
    this.pollTimer = setInterval(() => this.refresh(), POLL_INTERVAL_MS);
  }

  private refresh(): void {
    if (!this.current) {
      return;
    }
    this.loadLog();
    this.resultService.getRenderStatus(this.current.id).subscribe({
      next: (job) => {
        if (this.destroyed) {
          return;
        }
        this.job = job;
        if (job.status === 'SUCCESS') {
          this.stopPolling();
          this.loadLog();
          this.loadResult();
        } else if (job.status === 'ERROR') {
          this.stopPolling();
          this.loadLog();
          this.fail(job.error || 'The final render failed.');
        }
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.stopPolling();
        this.fail(err.message);
      },
    });
  }

  private loadLog(): void {
    if (!this.current) {
      return;
    }
    this.resultService.getRenderLog(this.current.id).subscribe({
      next: (log) => {
        if (this.destroyed) {
          return;
        }
        const grew = log.entries.length !== this.entries.length;
        this.entries = log.entries;
        if (grew) {
          this.scrollLog();
        }
      },
      // The log is informative only: a failing request must not stop the render.
      error: () => undefined,
    });
  }

  private loadResult(): void {
    if (!this.current) {
      return;
    }
    this.resultService.getResult(this.current.id).subscribe({
      next: (result) => {
        if (this.destroyed) {
          return;
        }
        this.project_ = result.project;
        this.finalFile = result.finalFile;
        this.finalize(result.project);
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        // No final video (yet): stay idle so the user can start the render.
        if (err.code === 'FINAL_FILE_NOT_FOUND') {
          this.finalFile = null;
          return;
        }
        this.fail(err.message);
      },
    });
  }

  /** Marks the project as DONE once the final video is available. */
  private finalize(project: Project): void {
    if (project.step >= 3 && project.status === 'DONE') {
      this.notifications.success('Your video is ready.');
      this.completed.emit(project);
      return;
    }
    this.resultService.complete(project.id).subscribe({
      next: (finalized) => {
        if (this.destroyed) {
          return;
        }
        this.project_ = finalized;
        this.notifications.success('Your video is ready.');
        this.completed.emit(finalized);
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        // The video itself is ready; only the final status could not be saved.
        this.notifications.error(err.message);
        this.completed.emit(project);
      },
    });
  }

  /** Deletes the contents of the project `temp` folder. */
  cleanup(): void {
    if (!this.current || this.cleaning) {
      return;
    }
    this.cleaning = true;
    this.resultService.cleanup(this.current.id).subscribe({
      next: (res) => {
        if (this.destroyed) {
          return;
        }
        this.cleaning = false;
        this.cleanupMessage = res.message;
        this.notifications.success(res.message);
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.cleaning = false;
        this.cleanupMessage = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  private fail(message: string): void {
    this.error = message;
    this.notifications.error(message);
    this.scrollLog();
  }

  private scrollLog(): void {
    setTimeout(() => {
      const box = this.logBox?.nativeElement;
      if (box) {
        box.scrollTop = box.scrollHeight;
      }
    });
  }

  private stopPolling(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  trackEntry(index: number, entry: RenderLogEntry): string {
    return `${index}-${entry.time || ''}-${entry.phase}-${entry.title}`;
  }

  logStatusClass(entry: RenderLogEntry): string {
    switch ((entry.status || '').toUpperCase()) {
      case 'FAILED':
        return 'log-status-error';
      case 'SKIPPED':
        return 'log-status-skipped';
      case 'PROCESSING':
        return 'log-status-processing';
      default:
        return 'log-status-applied';
    }
  }

  /** Formats seconds as `M:SS` (or `H:MM:SS` past one hour). */
  formatDuration(seconds: number | null | undefined): string {
    const total = Math.max(0, Math.round(seconds || 0));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor(total / 60) % 60;
    const secs = total % 60;
    const pad = (value: number) => value.toString().padStart(2, '0');
    return hours ? `${hours}:${pad(minutes)}:${pad(secs)}` : `${minutes}:${pad(secs)}`;
  }

  formatSize(bytes: number | null | undefined): string {
    const value = Math.max(0, bytes || 0);
    if (value >= 1024 * 1024 * 1024) {
      return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
    }
    if (value >= 1024 * 1024) {
      return `${(value / (1024 * 1024)).toFixed(1)} MB`;
    }
    if (value >= 1024) {
      return `${(value / 1024).toFixed(1)} KB`;
    }
    return `${value} B`;
  }

  formatResolution(width: number | null | undefined, height: number | null | undefined): string {
    return width && height ? `${width} x ${height}` : '—';
  }

  formatFps(fps: number | null | undefined): string {
    return fps ? `${Math.round(fps * 100) / 100} fps` : '—';
  }
}


