import { Component, Input, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Project } from '../../../core/models/project';
import { PreEditJobStatus } from '../../../core/models/job';
import { Transcript, TranscriptSegment } from '../../../core/models/transcript';
import { NotificationService } from '../../../core/services/notification.service';
import { ProcessService } from '../../../core/services/process.service';

const POLL_INTERVAL_MS = 2000;

@Component({
  selector: 'pre-edit-process-component',
  imports: [CommonModule, MatButtonModule, MatIconModule, MatProgressBarModule],
  templateUrl: './pre-edit-process.component.html',
  styleUrls: ['./pre-edit-process.component.scss'],
})
export class PreEditProcessComponent implements OnInit, OnDestroy {
  @Input() project: Project | null = null;

  job: PreEditJobStatus | null = null;
  transcript: Transcript | null = null;
  starting = false;
  error: string | null = null;

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private destroyed = false;

  constructor(
    private processService: ProcessService,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    this.start();
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.stopPolling();
  }

  get running(): boolean {
    return this.job?.status === 'PENDING' || this.job?.status === 'RUNNING';
  }

  get progress(): number {
    return this.job?.progress ?? 0;
  }

  get statusMessage(): string {
    if (this.starting) {
      return 'Starting transcription...';
    }
    return this.job?.message || 'Transcribing audio...';
  }

  /** Starts (or resumes) the transcription job and begins polling its status. */
  start(): void {
    if (!this.project || this.starting) {
      return;
    }
    this.starting = true;
    this.error = null;
    this.job = null;
    this.transcript = null;
    this.processService.startPreEdit(this.project.id).subscribe({
      next: () => {
        if (this.destroyed) {
          return;
        }
        this.starting = false;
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
    if (!this.project) {
      return;
    }
    this.processService.getPreEditStatus(this.project.id).subscribe({
      next: (job) => {
        if (this.destroyed) {
          return;
        }
        this.job = job;
        if (job.status === 'SUCCESS') {
          this.stopPolling();
          this.loadTranscript();
        } else if (job.status === 'ERROR') {
          this.stopPolling();
          this.fail(job.error || 'Transcription failed.');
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

  private loadTranscript(): void {
    if (!this.project) {
      return;
    }
    this.processService.getTranscript(this.project.id).subscribe({
      next: (transcript) => {
        if (this.destroyed) {
          return;
        }
        this.transcript = transcript;
        if (!transcript) {
          this.fail('Transcription finished but no transcript file was found.');
        }
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.fail(err.message);
      },
    });
  }

  private fail(message: string): void {
    this.error = message;
    this.notifications.error(message);
  }

  private stopPolling(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  trackSegment(_: number, segment: TranscriptSegment): string {
    return `${segment.start}-${segment.end}`;
  }

  /** Formats seconds as `HH:MM:SS.mmm` (matches the transcript text file). */
  formatTimestamp(seconds: number): string {
    const totalMillis = Math.round(Math.max(0, seconds || 0) * 1000);
    const millis = totalMillis % 1000;
    const totalSeconds = Math.floor(totalMillis / 1000);
    const secs = totalSeconds % 60;
    const minutes = Math.floor(totalSeconds / 60) % 60;
    const hours = Math.floor(totalSeconds / 3600);
    const pad = (value: number, size: number) => value.toString().padStart(size, '0');
    return `${pad(hours, 2)}:${pad(minutes, 2)}:${pad(secs, 2)}.${pad(millis, 3)}`;
  }

  formatDuration(seconds: number): string {
    const safe = Math.max(0, seconds || 0);
    const minutes = Math.floor(safe / 60);
    const secs = Math.floor(safe % 60);
    return `${minutes}:${secs.toString().padStart(2, '0')}`;
  }
}
