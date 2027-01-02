import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Observable } from 'rxjs';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import {
  OptionalFlag,
  Template,
  flagLabel,
  optionalLabel,
  templateCutsVideo,
  templateKeepsAudio,
} from '../../../core/models/template';
import { TemplateResource, isUrl } from '../../../core/models/resource';
import {
  DEFAULT_CANVAS_SIZE,
  SizeRef,
  fitBox,
  fitSize,
  positionSummary,
  sizeSummary,
} from '../../../core/models/format';
import {
  AppliedEffect,
  EffectDefinition,
  effectIcon as resolveEffectIcon,
  effectLabel,
  effectSummary as buildEffectSummary,
} from '../../../core/models/effect';
import { TemplateService } from '../../../core/services/template.service';
import { ResourceService } from '../../../core/services/resource.service';
import { EffectsService } from '../../../core/services/effects.service';
import { NotificationService } from '../../../core/services/notification.service';
import { AppHeaderComponent } from '../../../core/components/app-header/app-header.component';
import { ConfirmDialogComponent } from '../../../core/components/confirm-dialog/confirm-dialog.component';
import { ResourceFormComponent } from './resource-form.component';
import { EffectFormComponent } from '../effects/effect-form.component';

@Component({
  selector: 'template-resource',
  imports: [
    CommonModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatTooltipModule,
    MatDialogModule,
    AppHeaderComponent,
  ],
  templateUrl: './template-resource.component.html',
  styleUrls: ['./template-resource.component.scss'],
})
export class TemplateResourceComponent implements OnInit {
  templateId: number;
  template: Template | null = null;
  resources: TemplateResource[] = [];
  catalog: EffectDefinition[] = [];
  loading = true;
  error: string | null = null;
  private failedPreviews = new Set<number>();
  /** Natural size of each preview, measured while the card renders it. */
  private naturalSizes = new Map<number, SizeRef>();

  constructor(
    private route: ActivatedRoute,
    private templateService: TemplateService,
    private resourceService: ResourceService,
    private effectsService: EffectsService,
    private dialog: MatDialog,
    private notifications: NotificationService,
  ) {
    this.templateId = Number(this.route.snapshot.paramMap.get('templateId'));
  }

  ngOnInit(): void {
    this.loadCatalog();
    this.load();
  }

  loadCatalog(): void {
    this.effectsService.getCatalog().subscribe({
      next: (catalog) => (this.catalog = catalog),
      error: () => {},
    });
  }

  get templateEffects(): AppliedEffect[] {
    return this.template?.effects ?? [];
  }

  load(): void {
    this.loading = true;
    this.error = null;
    this.templateService.getById(this.templateId).subscribe({
      next: (template) => {
        this.template = template;
        this.resources = template.resources || [];
        this.failedPreviews.clear();
        this.naturalSizes.clear();
        this.loading = false;
      },
      error: (err) => {
        this.loading = false;
        this.error = err.message;
        this.notifications.error(err.message);
      },
    });
  }

  flagLabel = flagLabel;
  optionalLabel = optionalLabel;

  cutsVideo(): OptionalFlag {
    return this.template ? templateCutsVideo(this.template) : null;
  }

  keepsAudio(): OptionalFlag {
    return this.template ? templateKeepsAudio(this.template) : null;
  }

  isUrl(value: string | null | undefined): boolean {
    return isUrl(value);
  }

  /**
   * Resolves the source used to preview a resource.
   * Remote URLs are used as-is; locally uploaded files are served through the
   * resource file endpoint (cache-busted by the updated timestamp).
   */
  previewUrl(resource: TemplateResource): string | null {
    const path = resource.filePath;
    if (!path || this.failedPreviews.has(resource.id)) {
      return null;
    }
    if (isUrl(path)) {
      return path;
    }
    const version = resource.updatedAt ? `?v=${encodeURIComponent(resource.updatedAt)}` : '';
    return `/api/resources/${resource.id}/file${version}`;
  }

  placeholderIcon(resource: TemplateResource): string {
    switch (resource.type) {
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

  fileName(resource: TemplateResource): string {
    const path = (resource.filePath || '').replace(/\\/g, '/');
    const segments = path.split('/').filter((segment) => !!segment);
    return segments.length ? segments[segments.length - 1] : path;
  }

  onPreviewError(resource: TemplateResource): void {
    this.failedPreviews.add(resource.id);
  }

  /**
   * Size of the template canvas, when both dimensions are configured.
   * Position presets are calculated on it.
   */
  get templateSize(): SizeRef | null {
    const template = this.template;
    const width = Number(template?.sizeX);
    const height = Number(template?.sizeY);
    if (!template || !(width > 0) || !(height > 0)) {
      return null;
    }
    return { width, height };
  }

  /** Natural size of a resource preview, measured while it was rendered. */
  onPreviewLoad(resource: TemplateResource, event: Event): void {
    const element = event.target as HTMLImageElement | HTMLVideoElement;
    const width = element instanceof HTMLVideoElement ? element.videoWidth : element.naturalWidth;
    const height =
      element instanceof HTMLVideoElement ? element.videoHeight : element.naturalHeight;
    if (width > 0 && height > 0) {
      this.naturalSizes.set(resource.id, { width, height });
    }
  }

  /**
   * Canvas the position presets are calculated on: the template size, or the
   * assumed standard canvas when it is not configured (matches the dialog).
   */
  get canvasSize(): SizeRef {
    return this.templateSize ?? DEFAULT_CANVAS_SIZE;
  }

  /** Overlay size the renderer will place: resource box with the media fitted in. */
  private overlaySize(resource: TemplateResource): SizeRef {
    const box = fitBox(resource.sizeX, resource.sizeY, this.canvasSize);
    const natural = this.naturalSizes.get(resource.id);
    return natural ? fitSize(natural, box) : box;
  }


  /** "Full HD (1920 × 1080)" / "Custom (…)" / "Not set". */
  sizeLabel(resource: TemplateResource): string {
    return sizeSummary(resource.sizeX, resource.sizeY);
  }

  /** Preset name when the stored offsets match one, otherwise the raw pixels. */
  positionLabel(resource: TemplateResource): string {
    return positionSummary(
      resource.positionX,
      resource.positionY,
      this.canvasSize,
      this.overlaySize(resource),
    );
  }

  templateSizeLabel(): string {
    return sizeSummary(this.template?.sizeX, this.template?.sizeY);
  }

  openCreate(): void {
    const ref = this.dialog.open(ResourceFormComponent, {
      width: '520px',
      data: { templateId: this.templateId, resource: null, templateSize: this.templateSize },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  openEdit(resource: TemplateResource): void {
    const ref = this.dialog.open(ResourceFormComponent, {
      width: '520px',
      data: { templateId: this.templateId, resource, templateSize: this.templateSize },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  remove(resource: TemplateResource): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: {
        title: 'Remove resource',
        message: `Remove this ${resource.type} resource?`,
        confirmLabel: 'Remove',
      },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      this.resourceService.delete(resource.id).subscribe({
        next: () => {
          this.notifications.success('Resource removed');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }

  effectLabel(effect: AppliedEffect): string {
    return effectLabel(effect, this.catalog);
  }

  /** Icon for an applied effect, resolved from the catalog definition when known. */
  effectIcon(effect: AppliedEffect): string {
    const def = this.catalog.find((e) => e.name === effect.effectName);
    return resolveEffectIcon(effect.effectName, def?.category);
  }

  /** "Label: value" summary of the applied parameters, or '' when unknown. */
  effectSummary(effect: AppliedEffect): string {
    return buildEffectSummary(effect, this.catalog);
  }

  countLabel(count: number, singular: string): string {
    return `${count} ${count === 1 ? singular : `${singular}s`}`;
  }

  addTemplateEffect(): void {
    this.openEffectForm('template', this.templateId, null);
  }

  editTemplateEffect(effect: AppliedEffect): void {
    this.openEffectForm('template', this.templateId, effect);
  }

  removeTemplateEffect(effect: AppliedEffect): void {
    this.confirmRemoveEffect(
      `Remove "${this.effectLabel(effect)}" from this template?`,
      () => this.effectsService.removeTemplateEffect(this.templateId, effect.id),
    );
  }

  addResourceEffect(resource: TemplateResource): void {
    this.openEffectForm('resource', resource.id, null);
  }

  editResourceEffect(resource: TemplateResource, effect: AppliedEffect): void {
    this.openEffectForm('resource', resource.id, effect);
  }

  removeResourceEffect(resource: TemplateResource, effect: AppliedEffect): void {
    this.confirmRemoveEffect(
      `Remove "${this.effectLabel(effect)}" from this ${resource.type} resource?`,
      () => this.effectsService.removeResourceEffect(resource.id, effect.id),
    );
  }

  private openEffectForm(
    target: 'template' | 'resource',
    targetId: number,
    applied: AppliedEffect | null,
  ): void {
    const ref = this.dialog.open(EffectFormComponent, {
      width: '560px',
      maxWidth: '92vw',
      data: { target, targetId, applied },
    });
    ref.afterClosed().subscribe((result) => {
      if (result) {
        this.load();
      }
    });
  }

  private confirmRemoveEffect(message: string, request: () => Observable<null>): void {
    const ref = this.dialog.open(ConfirmDialogComponent, {
      width: '420px',
      data: { title: 'Remove effect', message, confirmLabel: 'Remove' },
    });
    ref.afterClosed().subscribe((confirmed) => {
      if (!confirmed) {
        return;
      }
      request().subscribe({
        next: () => {
          this.notifications.success('Effect removed');
          this.load();
        },
        error: (err) => this.notifications.error(err.message),
      });
    });
  }
}
