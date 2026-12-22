import { Component, Input, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Project } from '../../../core/models/project';
import { PreEditJobStatus } from '../../../core/models/job';
import { isUrl } from '../../../core/models/resource';
import { GeneratedTemplateResource, PreEditSuggestion } from '../../../core/models/suggestion';
import { Transcript, TranscriptSegment, TranscriptWord } from '../../../core/models/transcript';
import { providerLabel } from '../../../core/models/agent';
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
  /** Answer of the saved AI agent for the current transcript. */
  suggestion: PreEditSuggestion | null = null;
  suggestionError: string | null = null;
  /** Flattened word-level lines used when the transcript mode is `word`. */
  wordLines: TranscriptWord[] = [];
  starting = false;
  error: string | null = null;

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private destroyed = false;
  /** Resource ids whose preview failed to load (shows the placeholder instead). */
  private failedPreviews = new Set<number>();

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
      return 'Starting pre-editing...';
    }
    return this.job?.message || 'Transcribing audio...';
  }

  /** True when the transcript was generated with word-level timestamps. */
  get isWordMode(): boolean {
    return this.transcript?.mode === 'word';
  }

  /** Number of timestamped lines displayed in the transcript panel. */
  get transcriptLineCount(): number {
    return this.isWordMode ? this.wordLines.length : this.transcript?.segments.length ?? 0;
  }

  get hasTranscriptLines(): boolean {
    return this.transcriptLineCount > 0;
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
    this.suggestion = null;
    this.suggestionError = null;
    this.wordLines = [];
    this.failedPreviews.clear();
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
          this.loadSuggestion();
        } else if (job.status === 'ERROR') {
          this.stopPolling();
          this.fail(job.error || 'Pre-editing analysis failed.');
          if (!this.transcript) {
            this.loadTranscript();
          }
          this.loadSuggestion();
        } else if ((job.message || '').startsWith('Generating suggestions') && !this.transcript) {
          // The transcription is already saved while the agent answer is pending.
          this.loadTranscript();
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
        this.wordLines = this.buildWordLines(transcript);
        if (!transcript && !this.error) {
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

  private loadSuggestion(): void {
    if (!this.project) {
      return;
    }
    this.processService.getSuggestion(this.project.id).subscribe({
      next: (suggestion) => {
        if (this.destroyed) {
          return;
        }
        this.suggestion = suggestion;
        this.suggestionError = null;
        this.failedPreviews.clear();
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.suggestionError = err.message;
      },
    });
  }

  providerLabel(vendor: string): string {
    return providerLabel(vendor);
  }

  /**
   * Media kind used to render the resource preview. Prompt resources preview
   * the media downloaded from the SerpAPI result.
   */
  mediaKind(type: string): 'IMAGE' | 'VIDEO' | 'AUDIO' | null {
    switch ((type || '').toUpperCase()) {
      case 'IMAGE':
      case 'PROMPT_IMAGE':
        return 'IMAGE';
      case 'VIDEO':
      case 'PROMPT_VIDEO':
        return 'VIDEO';
      case 'AUDIO':
      case 'PROMPT_AUDIO':
        return 'AUDIO';
      default:
        return null;
    }
  }

  placeholderIcon(type: string): string {
    switch (this.mediaKind(type)) {
      case 'IMAGE':
        return 'image';
      case 'VIDEO':
        return 'movie';
      case 'AUDIO':
        return 'audiotrack';
      default:
        return 'notes';
    }
  }

  isUrl(value: string | null | undefined): boolean {
    return isUrl(value);
  }

  /**
   * Resolves the source used to preview a generated resource.
   * Remote URLs are used as-is; locally stored files (source uploads and
   * downloaded SerpAPI results) are served through the resource file endpoint.
   */
  previewUrl(resource: GeneratedTemplateResource): string | null {
    const path = resource.filePath;
    if (!path || (resource.id != null && this.failedPreviews.has(resource.id))) {
      return null;
    }
    if (isUrl(path)) {
      return path;
    }
    if (resource.id == null) {
      return null;
    }
    const version = resource.updatedAt ? `?v=${encodeURIComponent(resource.updatedAt)}` : '';
    return `/api/resources/${resource.id}/file${version}`;
  }

  fileName(resource: GeneratedTemplateResource): string {
    const segments = (resource.filePath || '')
      .replace(/\\/g, '/')
      .split('/')
      .filter((segment) => !!segment);
    return segments.length ? segments[segments.length - 1] : resource.filePath || '';
  }

  /** Hides a broken preview and falls back to the placeholder icon. */
  onPreviewError(resource: GeneratedTemplateResource): void {
    if (resource.id != null) {
      this.failedPreviews.add(resource.id);
    }
  }

  /**
   * Flattens the word timestamps of every segment into displayable lines.
   * Segments without word timestamps fall back to a single segment line.
   */
  private buildWordLines(transcript: Transcript | null): TranscriptWord[] {
    if (!transcript || transcript.mode !== 'word') {
      return [];
    }
    const lines: TranscriptWord[] = [];
    for (const segment of transcript.segments) {
      if (segment.words && segment.words.length > 0) {
        for (const word of segment.words) {
          lines.push(word);
        }
      } else if (segment.text) {
        lines.push({ start: segment.start, end: segment.end, text: segment.text });
      }
    }
    return lines;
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

  trackWord(index: number, word: TranscriptWord): string {
    return `${index}-${word.start}-${word.end}`;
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
