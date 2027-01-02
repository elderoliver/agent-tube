import { Component, Input, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Observable, forkJoin, of } from 'rxjs';
import { catchError, map, switchMap } from 'rxjs/operators';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTooltipModule } from '@angular/material/tooltip';
import { Project } from '../../../core/models/project';
import { PreEditJobStatus } from '../../../core/models/job';
import {
  PropertyRow,
  ResourceProperties,
  propertyRows as buildPropertyRows,
} from '../../../core/models/media';
import { isPromptType, isUrl } from '../../../core/models/resource';
import {
  GeneratedTemplate,
  GeneratedTemplateEffect,
  GeneratedTemplateResource,
  PreEditSuggestion,
} from '../../../core/models/suggestion';
import { Transcript, TranscriptSegment, TranscriptWord } from '../../../core/models/transcript';
import { providerLabel } from '../../../core/models/agent';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { ImageViewerComponent } from '../../../core/components/image-viewer/image-viewer.component';
import { ResourcePropertiesComponent } from '../../../core/components/resource-properties/resource-properties.component';
import { EffectsService } from '../../../core/services/effects.service';
import { NotificationService } from '../../../core/services/notification.service';
import { ProcessService } from '../../../core/services/process.service';
import { ResourceService } from '../../../core/services/resource.service';
import { TemplateService } from '../../../core/services/template.service';

const POLL_INTERVAL_MS = 2000;

@Component({
  selector: 'pre-edit-process-component',
  imports: [
    CommonModule,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressBarModule,
    MatProgressSpinnerModule,
    MatTooltipModule,
    ResourcePropertiesComponent,
  ],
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
  /** True while the state of an earlier pre-editing run is being restored. */
  resuming = true;
  error: string | null = null;
  /** Resource whose prompt is currently edited inline during the review. */
  editingPromptId: number | null = null;
  /** Value of the inline prompt editor. */
  promptDraft = '';

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private destroyed = false;
  /** Resource ids whose preview failed to load (shows the placeholder instead). */
  private failedPreviews = new Set<number>();
  /** Keys of in-flight review edits (used to disable their buttons). */
  private pending = new Set<string>();
  /** Resource ids whose collapsible Properties panel is expanded. */
  private openProperties = new Set<number>();
  /** File properties already read, keyed by resource id. */
  private properties = new Map<number, ResourceProperties>();
  /** Resource ids whose properties request is still running. */
  private loadingProperties = new Set<number>();
  /** Failure message of the properties request, keyed by resource id. */
  private propertiesFailures = new Map<number, string>();

  constructor(
    private processService: ProcessService,
    private resourceService: ResourceService,
    private templateService: TemplateService,
    private effectsService: EffectsService,
    private dialog: MatDialog,
    private notifications: NotificationService,
  ) {}

  ngOnInit(): void {
    // Opening the step never starts the process: only `start()` (the button) does.
    this.resume();
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.stopPolling();
  }

  get running(): boolean {
    return this.job?.status === 'PENDING' || this.job?.status === 'RUNNING';
  }

  /** True when the pre-editing result is complete (transcript and suggestion). */
  get hasResult(): boolean {
    return !!this.transcript && !!this.suggestion;
  }

  /**
   * True when the process settings were never saved for this project. The
   * pre-editing process cannot start before they exist.
   */
  get settingsMissing(): boolean {
    const status = this.project?.status || '';
    return !status || status === 'CREATED' || status === 'UPLOADED';
  }

  /** True when nothing was pre-edited yet: the user has to start the process. */
  get canStart(): boolean {
    return !this.resuming && !this.running && !this.starting && !this.hasResult && !this.error;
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

  /**
   * Restores the state of an earlier pre-editing run without starting a new one.
   *
   * A running job is polled again, a finished one always shows its saved
   * transcript and AI suggestions, and a project without any pre-editing job
   * stays in the idle state with the "Start pre-editing" button.
   */
  private resume(): void {
    const project = this.project;
    if (!project) {
      this.resuming = false;
      return;
    }
    this.resuming = true;
    this.processService.getPreEditStatus(project.id).subscribe({
      next: (job) => {
        if (this.destroyed) {
          return;
        }
        this.resuming = false;
        this.job = job;
        if (job.status === 'PENDING' || job.status === 'RUNNING') {
          this.poll();
        } else if (job.status === 'SUCCESS') {
          this.stopPolling();
          this.loadTranscript();
          this.loadSuggestion();
        } else if (job.status === 'ERROR') {
          // An earlier run may have finished before the last one failed: its
          // transcript and suggestions are still shown when they exist.
          this.stopPolling();
          this.loadResult(job.error || 'Pre-editing analysis failed.');
        }
      },
      error: (err) => {
        if (this.destroyed) {
          return;
        }
        this.resuming = false;
        // No pre-editing has been started for this project yet. A transcript
        // or suggestion may still be stored from an earlier run: show it
        // instead of the start card.
        if (err.code === 'JOB_NOT_FOUND') {
          this.loadResult(null);
          return;
        }
        this.fail(err.message);
      },
    });
  }

  /**
   * Loads the saved transcript and AI suggestion. When `errorMessage` is given
   * and nothing was saved, the error is displayed instead.
   */
  private loadResult(errorMessage: string | null): void {
    const project = this.project;
    if (!project) {
      return;
    }
    forkJoin({
      transcript: this.processService.getTranscript(project.id).pipe(catchError(() => of(null))),
      suggestion: this.processService.getSuggestion(project.id).pipe(catchError(() => of(null))),
    }).subscribe(({ transcript: savedTranscript, suggestion: savedSuggestion }) => {
      if (this.destroyed) {
        return;
      }
      this.transcript = savedTranscript;
      this.wordLines = this.buildWordLines(savedTranscript);
      this.suggestion = savedSuggestion;
      this.suggestionError = null;
      this.clearResourceDetails();
      if (errorMessage && !savedTranscript && !savedSuggestion) {
        this.fail(errorMessage);
      }
    });
  }

  /** Starts (or resumes) the transcription job and begins polling its status. */
  start(): void {
    if (!this.project || this.starting) {
      return;
    }
    this.starting = true;
    this.resuming = false;
    this.error = null;
    this.job = null;
    this.transcript = null;
    this.suggestion = null;
    this.suggestionError = null;
    this.wordLines = [];
    this.clearResourceDetails();
    this.cancelEditPrompt();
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
        this.clearResourceDetails();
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

  /** Media name shown by the search loader (e.g. `image`, `video`, `audio`). */
  searchingLabel(resource: GeneratedTemplateResource): string {
    return (this.mediaKind(resource.type) || 'media').toLowerCase();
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
   * Opens the lightbox with the preview of an image resource. The property
   * rows are attached when they were already read for the review card.
   */
  openImageViewer(resource: GeneratedTemplateResource): void {
    const src = this.previewUrl(resource);
    if (!src) {
      return;
    }
    const properties = this.propertiesOf(resource);
    this.dialog.open(ImageViewerComponent, {
      data: {
        src,
        alt: resource.prompt || resource.action || 'Resource preview',
        title: this.fileName(resource) || resource.prompt || resource.action || 'Image',
        rows: properties ? this.propertyRows(properties) : [],
      },
      maxWidth: '96vw',
      maxHeight: '96vh',
    });
  }

  /** True when the stored file can be inspected: only local files can be probed. */
  canShowProperties(resource: GeneratedTemplateResource): boolean {
    return resource.id != null && !isUrl(resource.filePath);
  }

  /** True while the Properties panel of the resource is expanded. */
  isPropertiesOpen(resource: GeneratedTemplateResource): boolean {
    return resource.id != null && this.openProperties.has(resource.id);
  }

  /** True while the properties of the resource are being read. */
  isPropertiesLoading(resource: GeneratedTemplateResource): boolean {
    return resource.id != null && this.loadingProperties.has(resource.id);
  }

  /** Properties already read for the resource, if any. */
  propertiesOf(resource: GeneratedTemplateResource): ResourceProperties | null {
    if (resource.id == null) {
      return null;
    }
    return this.properties.get(resource.id) ?? null;
  }

  /** Failure message of the last properties request of the resource. */
  propertiesError(resource: GeneratedTemplateResource): string | null {
    if (resource.id == null) {
      return null;
    }
    return this.propertiesFailures.get(resource.id) ?? null;
  }

  /** Label/value rows shown in the Properties panel and the image lightbox. */
  propertyRows(properties: ResourceProperties): PropertyRow[] {
    return buildPropertyRows(properties);
  }

  /**
   * Expands or collapses the Properties panel of a resource. The file is read
   * on the first expand and cached until the media of the resource changes.
   */
  toggleProperties(resource: GeneratedTemplateResource): void {
    const id = resource.id;
    if (id == null) {
      return;
    }
    if (this.openProperties.has(id)) {
      this.openProperties.delete(id);
      return;
    }
    this.openProperties.add(id);
    if (this.properties.has(id) || this.loadingProperties.has(id)) {
      return;
    }
    this.loadProperties(id);
  }

  /** Reads the properties of a resource and keeps the answer for its card. */
  private loadProperties(id: number): void {
    this.loadingProperties.add(id);
    this.propertiesFailures.delete(id);
    this.resourceService.getProperties(id).subscribe({
      next: (properties) => {
        this.loadingProperties.delete(id);
        if (this.destroyed) {
          return;
        }
        this.properties.set(id, properties);
      },
      error: (err) => {
        this.loadingProperties.delete(id);
        if (this.destroyed) {
          return;
        }
        this.propertiesFailures.set(id, err.message || 'The properties could not be read.');
      },
    });
  }

  /**
   * Drops the cached properties of a resource whose media was replaced and
   * reads them again while its panel stays open.
   */
  private forgetProperties(id: number): void {
    this.properties.delete(id);
    this.propertiesFailures.delete(id);
    if (this.openProperties.has(id) && !this.loadingProperties.has(id)) {
      this.loadProperties(id);
    }
  }

  /**
   * Drops the per-resource details of the review cards (failed previews and the
   * cached properties) whenever a new suggestion replaces the shown one, so a
   * resource that is gone or whose media changed starts from scratch.
   */
  private clearResourceDetails(): void {
    this.failedPreviews.clear();
    this.openProperties.clear();
    this.properties.clear();
    this.propertiesFailures.clear();
  }

  /** True when the resource prompt can be edited and searched again. */
  canEditPrompt(resource: GeneratedTemplateResource): boolean {
    return resource.id != null && isPromptType(resource.type);
  }

  /** True when the prompt of the resource can be searched again. */
  canRefresh(resource: GeneratedTemplateResource): boolean {
    return this.canEditPrompt(resource) && !!resource.prompt;
  }

  /** True while the review action identified by `key` is still running. */
  isBusy(key: string): boolean {
    return this.pending.has(key);
  }

  /**
   * True while the media of the resource is being searched: either the edited
   * prompt is being saved and searched, or the user pressed Refresh.
   */
  isSearching(resource: GeneratedTemplateResource): boolean {
    if (resource.id == null) {
      return false;
    }
    return (
      this.isBusy(this.resourceKey(resource, 'prompt')) ||
      this.isBusy(this.resourceKey(resource, 'refresh'))
    );
  }

  resourceKey(resource: GeneratedTemplateResource, action: string): string {
    return `resource-${resource.id}-${action}`;
  }

  templateKey(template: GeneratedTemplate, action: string): string {
    return `template-${template.id}-${action}`;
  }

  effectKey(resource: GeneratedTemplateResource, effect: GeneratedTemplateEffect, action: string): string {
    return `resource-${resource.id}-effect-${effect.id ?? effect.effectName}-${action}`;
  }

  templateEffectKey(template: GeneratedTemplate, effect: GeneratedTemplateEffect, action: string): string {
    return `template-${template.id}-effect-${effect.id ?? effect.effectName}-${action}`;
  }

  /** Opens the inline prompt editor seeded with the current prompt. */
  startEditPrompt(resource: GeneratedTemplateResource): void {
    if (resource.id == null) {
      return;
    }
    this.editingPromptId = resource.id;
    this.promptDraft = resource.prompt ?? '';
  }

  cancelEditPrompt(): void {
    this.editingPromptId = null;
    this.promptDraft = '';
  }

  onPromptInput(event: Event): void {
    this.promptDraft = (event.target as HTMLInputElement).value;
  }

  /**
   * Saves the edited prompt and searches it right away for a new media result.
   *
   * Saving a prompt drops the previous search result, so the resource is
   * refreshed automatically: the user never has to press Refresh to resolve an
   * edited prompt. A failed search is reported as an error notification while
   * the updated prompt is kept.
   */
  savePrompt(resource: GeneratedTemplateResource): void {
    if (resource.id == null) {
      return;
    }
    const prompt = this.promptDraft.trim();
    if (!prompt) {
      this.notifications.error('The prompt cannot be empty.');
      return;
    }
    if (prompt === (resource.prompt ?? '').trim()) {
      this.cancelEditPrompt();
      return;
    }
    const id = resource.id;
    const saveKey = this.resourceKey(resource, 'prompt');
    if (this.pending.has(saveKey)) {
      return;
    }
    const searchKey = this.resourceKey(resource, 'refresh');
    this.pending.add(saveKey);
    this.pending.add(searchKey);
    this.resourceService
      .updatePrompt(id, prompt)
      .pipe(
        // The new prompt is searched automatically for a new media result. A
        // failed search is caught so the saved prompt still completes the flow.
        switchMap(() =>
          this.resourceService.refresh(id).pipe(
            map(() => null as string | null),
            catchError((err) => of((err.message as string) || 'No result was found.')),
          ),
        ),
      )
      .subscribe({
        next: (searchError) => {
          this.pending.delete(saveKey);
          this.pending.delete(searchKey);
          if (this.destroyed) {
            return;
          }
          this.failedPreviews.delete(id);
          this.forgetProperties(id);
          this.cancelEditPrompt();
          this.loadSuggestion();
          if (searchError) {
            this.notifications.error(searchError);
            return;
          }
          this.notifications.success('Prompt updated and new result downloaded');
        },
        error: (err) => {
          this.pending.delete(saveKey);
          this.pending.delete(searchKey);
          if (this.destroyed) {
            return;
          }
          this.notifications.error(err.message);
        },
      });
  }

  /** Searches the prompt again and downloads a fresh SerpAPI result. */
  refreshResource(resource: GeneratedTemplateResource): void {
    if (resource.id == null) {
      return;
    }
    const id = resource.id;
    this.mutate(
      this.resourceKey(resource, 'refresh'),
      this.resourceService.refresh(id),
      'Resource refreshed',
      () => {
        this.failedPreviews.delete(id);
        this.forgetProperties(id);
      },
    );
  }

  removeResource(resource: GeneratedTemplateResource): void {
    if (resource.id == null) {
      return;
    }
    this.confirmRemove(
      'Remove resource',
      `Delete the generated resource "${resource.prompt || this.fileName(resource)}"? Its effects are removed as well.`,
      'Remove',
      this.resourceService.delete(resource.id),
      this.resourceKey(resource, 'delete'),
      'Resource removed',
    );
  }

  removeTemplate(template: GeneratedTemplate): void {
    this.confirmRemove(
      'Remove template',
      `Delete the generated template "${template.templateName}" with all of its resources and effects?`,
      'Remove',
      this.templateService.delete(template.id),
      this.templateKey(template, 'delete'),
      'Template removed',
    );
  }

  removeResourceEffect(
    resource: GeneratedTemplateResource,
    effect: GeneratedTemplateEffect,
  ): void {
    if (resource.id == null || effect.id == null) {
      return;
    }
    this.confirmRemove(
      'Remove effect',
      `Remove the effect "${effect.effectName}" from this resource?`,
      'Remove',
      this.effectsService.removeResourceEffect(resource.id, effect.id),
      this.effectKey(resource, effect, 'delete'),
      'Effect removed',
    );
  }

  removeTemplateEffect(template: GeneratedTemplate, effect: GeneratedTemplateEffect): void {
    if (effect.id == null) {
      return;
    }
    this.confirmRemove(
      'Remove effect',
      `Remove the effect "${effect.effectName}" from the template "${template.templateName}"?`,
      'Remove',
      this.effectsService.removeTemplateEffect(template.id, effect.id),
      this.templateEffectKey(template, effect, 'delete'),
      'Effect removed',
    );
  }

  /** Asks for confirmation before running a destructive review action. */
  private confirmRemove(
    title: string,
    message: string,
    confirmLabel: string,
    request: Observable<unknown>,
    key: string,
    success: string,
  ): void {
    if (this.pending.has(key)) {
      return;
    }
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: { title, message, confirmLabel },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed || this.destroyed) {
        return;
      }
      this.mutate(key, request, success);
    });
  }

  /**
   * Runs a review edit and reloads the suggestion afterwards, because the
   * backend derives it from the stored rows on every request.
   */
  private mutate(
    key: string,
    request: Observable<unknown>,
    success: string,
    after?: () => void,
  ): void {
    if (this.pending.has(key)) {
      return;
    }
    this.pending.add(key);
    request.subscribe({
      next: () => {
        this.pending.delete(key);
        if (this.destroyed) {
          return;
        }
        after?.();
        this.notifications.success(success);
        this.loadSuggestion();
      },
      error: (err) => {
        this.pending.delete(key);
        if (this.destroyed) {
          return;
        }
        this.notifications.error(err.message);
      },
    });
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
