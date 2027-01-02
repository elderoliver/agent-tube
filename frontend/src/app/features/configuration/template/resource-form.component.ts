import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { debounceTime } from 'rxjs';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { RESOURCE_TYPES, TemplateResource, isFileType, isPromptType, isUrl } from '../../../core/models/resource';
import {
  DEFAULT_CANVAS_SIZE,
  POSITION_PRESETS,
  PositionPreset,
  SizePreset,
  SizeRef,
  dimensionLabel,
  findPositionPreset,
  findSizePreset,
  fitBox,
  fitSize,
  resolvePositionPreset,
  sizePresetsFor,
} from '../../../core/models/format';
import { ResourceService } from '../../../core/services/resource.service';
import { NotificationService } from '../../../core/services/notification.service';

export interface ResourceFormData {
  templateId: number;
  resource: TemplateResource | null;
  /**
   * Template size: the canvas the position presets are calculated from.
   * Only set when both Size X and Size Y are configured on the template.
   */
  templateSize?: SizeRef | null;
  /**
   * Resolution of the source video when the dialog is opened from a project.
   * Standard formats that would not fit into it are hidden; when omitted (the
   * global Configuration screen) every standard format is offered.
   */
  sourceSize?: SizeRef | null;
}

@Component({
  selector: 'resource-form',
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    MatProgressBarModule,
  ],
  templateUrl: './resource-form.component.html',
  styleUrls: ['./resource-form.component.scss'],
})
export class ResourceFormComponent {
  form: FormGroup;
  types = RESOURCE_TYPES;
  selectedFile: File | null = null;
  loading = false;
  progress = 0;
  serverError: string | null = null;

  /** Standard formats offered by the size picker (filtered by the source video). */
  readonly sizePresets: SizePreset[];
  /** Standard positions, calculated from the canvas and the resource size. */
  readonly positionPresets = POSITION_PRESETS;

  /** Exposed for the template ("1920 × 1080"), matching the other label helpers. */
  dimensionLabel = dimensionLabel;

  /**
   * Natural size of the media behind the resource, measured in the browser.
   * The renderer fits the media into the configured box, so the exact overlay
   * size is needed to place it with the position presets.
   */
  naturalSize: SizeRef | null = null;

  /** Position preset the user picked; kept in sync when the size changes. */
  private pinnedPositionPresetId: string | null = null;
  private applyingPositionPreset = false;
  private naturalSizeRequest = 0;

  constructor(
    private fb: FormBuilder,
    private dialogRef: MatDialogRef<ResourceFormComponent>,
    private resourceService: ResourceService,
    private notifications: NotificationService,
    @Inject(MAT_DIALOG_DATA) public data: ResourceFormData,
  ) {
    this.form = this.fb.group({
      type: ['IMAGE', Validators.required],
      url: [''],
      prompt: [''],
      sizeX: [null],
      sizeY: [null],
      positionX: [null],
      positionY: [null],
      sortOrder: [null],
      timeIni: [''],
    });
    this.sizePresets = sizePresetsFor(data?.sourceSize ?? null);
    if (data?.resource) {
      this.populate(data.resource);
    }

    const controls = this.form.controls;
    controls['type'].valueChanges
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.loadNaturalSize());
    controls['url'].valueChanges
      .pipe(debounceTime(400), takeUntilDestroyed())
      .subscribe(() => this.loadNaturalSize());
    // A position preset stays attached to the resource, so a new size keeps the
    // overlay anchored where the preset put it.
    controls['sizeX'].valueChanges
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.refreshPinnedPosition());
    controls['sizeY'].valueChanges
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.refreshPinnedPosition());
    controls['positionX'].valueChanges
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.onPositionEdited());
    controls['positionY'].valueChanges
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.onPositionEdited());

    this.loadNaturalSize();
  }

  /** Source video resolution when the dialog knows it (project-scoped). */
  get sourceSize(): SizeRef | null {
    return this.data?.sourceSize ?? null;
  }

  /**
   * Canvas the positions are calculated from when it is really known: the
   * template size, otherwise the source video resolution.
   */
  get knownCanvas(): SizeRef | null {
    return this.data?.templateSize ?? this.data?.sourceSize ?? null;
  }

  /**
   * Canvas the position presets are calculated on. When the template has no
   * size and no source video was passed a standard Full HD canvas is assumed,
   * so the presets stay usable; the hint tells the user about the assumption.
   */
  get canvasSize(): SizeRef {
    return this.knownCanvas ?? DEFAULT_CANVAS_SIZE;
  }

  /**
   * Size of the overlay as the renderer will place it: the resource box
   * (resource size, falling back to the canvas) with the media fitted inside.
   */
  get overlaySize(): SizeRef {
    const box = fitBox(this.form.value.sizeX, this.form.value.sizeY, this.canvasSize);
    return this.naturalSize ? fitSize(this.naturalSize, box) : box;
  }

  /** Standard format matching the current Size X / Size Y values, if any. */
  get activeSizePreset(): SizePreset | null {
    const value = this.form.value;
    return findSizePreset(value.sizeX, value.sizeY, this.sizePresets);
  }

  /** Standard position matching the current Position X / Position Y values, if any. */
  get activePositionPreset(): PositionPreset | null {
    const value = this.form.value;
    // When the overlay fills the canvas several presets resolve to the same
    // offsets (top = middle = bottom), so the one the user picked wins.
    const pinnedId = this.pinnedPositionPresetId;
    const presets = pinnedId
      ? [
          ...this.positionPresets.filter((preset) => preset.id === pinnedId),
          ...this.positionPresets.filter((preset) => preset.id !== pinnedId),
        ]
      : this.positionPresets;
    return findPositionPreset(
      value.positionX,
      value.positionY,
      this.canvasSize,
      this.overlaySize,
      presets,
    );
  }

  /** Fill Size X / Size Y from a standard format. */
  applySizePreset(preset: SizePreset): void {
    this.form.patchValue({ sizeX: preset.width, sizeY: preset.height });
  }

  /** Calculate Position X / Position Y from a standard position. */
  applyPositionPreset(preset: PositionPreset): void {
    this.pinnedPositionPresetId = preset.id;
    this.patchPosition(preset.resolve(this.canvasSize, this.overlaySize));
  }

  get type(): string {
    return this.form.value.type;
  }

  get fileType(): boolean {
    return isFileType(this.type);
  }

  get promptType(): boolean {
    return isPromptType(this.type);
  }

  get isEdit(): boolean {
    return !!this.data?.resource;
  }

  populate(r: TemplateResource): void {
    this.form.patchValue({
      type: r.type,
      prompt: r.prompt ?? '',
      sizeX: r.sizeX ?? null,
      sizeY: r.sizeY ?? null,
      positionX: r.positionX ?? null,
      positionY: r.positionY ?? null,
      sortOrder: r.sortOrder ?? null,
      timeIni: r.timeIni ?? '',
    });
    if (r.filePath && isUrl(r.filePath)) {
      this.form.patchValue({ url: r.filePath });
    }
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedFile = input.files?.length ? input.files[0] : null;
    this.loadNaturalSize();
  }

  /** Write pixel offsets without detaching the pinned position preset. */
  private patchPosition(offset: { x: number; y: number }): void {
    this.applyingPositionPreset = true;
    this.form.patchValue({ positionX: offset.x, positionY: offset.y });
    this.applyingPositionPreset = false;
  }

  /** Recalculate the pinned position preset after a size change. */
  private refreshPinnedPosition(): void {
    if (!this.pinnedPositionPresetId) {
      return;
    }
    const offset = resolvePositionPreset(
      this.pinnedPositionPresetId,
      this.canvasSize,
      this.overlaySize,
    );
    if (offset) {
      this.patchPosition(offset);
    }
  }

  /** A manually typed position is custom, so no preset stays pinned. */
  private onPositionEdited(): void {
    if (!this.applyingPositionPreset) {
      this.pinnedPositionPresetId = null;
    }
  }

  /** Media kind whose natural size can be measured in the browser. */
  private mediaKind(): 'image' | 'video' | null {
    switch (this.type) {
      case 'IMAGE':
      case 'PROMPT_IMAGE':
        return 'image';
      case 'VIDEO':
      case 'PROMPT_VIDEO':
        return 'video';
      default:
        return null;
    }
  }

  /** URL of the media currently attached to the resource, when there is one. */
  private mediaUrl(): string | null {
    const url = (this.form.value.url || '').trim();
    if (url) {
      return url;
    }
    const resource = this.data?.resource;
    const path = resource?.filePath;
    if (!path) {
      return null;
    }
    if (isUrl(path)) {
      return path;
    }
    const version = resource?.updatedAt
      ? `?v=${encodeURIComponent(resource.updatedAt)}`
      : '';
    return `/api/resources/${resource!.id}/file${version}`;
  }

  /**
   * Measure the natural size of the media behind the resource.
   *
   * The renderer fits the media into the configured box, so the measured size
   * is required to calculate the position presets exactly. When it cannot be
   * measured (prompt resources, remote files that refuse to load) the box size
   * is assumed instead.
   */
  private loadNaturalSize(): void {
    const requestId = ++this.naturalSizeRequest;
    const kind = this.mediaKind();
    const objectUrl = this.selectedFile ? URL.createObjectURL(this.selectedFile) : null;
    const src = objectUrl ?? this.mediaUrl();
    const apply = (size: SizeRef | null) => {
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
      if (requestId !== this.naturalSizeRequest) {
        return;
      }
      this.naturalSize = size;
      // The overlay size changed, so a pinned position preset moves with it.
      this.refreshPinnedPosition();
    };
    if (!kind || !src) {
      apply(null);
      return;
    }
    if (kind === 'image') {
      const image = new Image();
      image.onload = () =>
        apply(
          image.naturalWidth > 0 && image.naturalHeight > 0
            ? { width: image.naturalWidth, height: image.naturalHeight }
            : null,
        );
      image.onerror = () => apply(null);
      image.src = src;
      return;
    }
    const video = document.createElement('video');
    video.preload = 'metadata';
    video.onloadedmetadata = () =>
      apply(
        video.videoWidth > 0 && video.videoHeight > 0
          ? { width: video.videoWidth, height: video.videoHeight }
          : null,
      );
    video.onerror = () => apply(null);
    video.src = src;
  }

  /** Always sends the field so a cleared input stores NULL on the server. */
  private appendValue(fd: FormData, key: string, value: unknown): void {
    fd.append(key, value === null || value === undefined ? '' : String(value));
  }

  save(): void {
    this.serverError = null;
    const type = this.type;
    if (this.fileType) {
      const hasFile = !!this.selectedFile;
      const hasUrl = !!(this.form.value.url || '').trim();
      if (hasFile && hasUrl) {
        this.serverError = 'Provide at most one of file or URL.';
        return;
      }
    }

    const fd = new FormData();
    fd.append('type', type);
    // prompt, file_path, timeIni and the numeric fields are all optional/nullable;
    // empty values are sent as blank strings so the server stores NULL.
    fd.append('prompt', (this.form.value.prompt || '').trim());
    if (this.fileType) {
      fd.append('url', (this.form.value.url || '').trim());
    }
    fd.append('timeIni', (this.form.value.timeIni || '').trim());
    this.appendValue(fd, 'sizeX', this.form.value.sizeX);
    this.appendValue(fd, 'sizeY', this.form.value.sizeY);
    this.appendValue(fd, 'positionX', this.form.value.positionX);
    this.appendValue(fd, 'positionY', this.form.value.positionY);
    this.appendValue(fd, 'sortOrder', this.form.value.sortOrder);
    if (this.selectedFile) {
      fd.append('file', this.selectedFile, this.selectedFile.name);
    }

    this.loading = true;
    this.progress = 0;
    const request = this.isEdit
      ? this.resourceService.update(this.data.resource!.id, fd, (p) => (this.progress = p))
      : this.resourceService.create(this.data.templateId, fd, (p) => (this.progress = p));
    request.subscribe({
      next: (resource) => {
        this.loading = false;
        this.notifications.success(this.isEdit ? 'Resource updated' : 'Resource added');
        this.dialogRef.close(resource);
      },
      error: (err) => {
        this.loading = false;
        this.serverError = err.message;
      },
    });
  }

  close(): void {
    this.dialogRef.close();
  }
}
