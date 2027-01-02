import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { PropertyRow } from '../../models/media';

export interface ImageViewerData {
  /** Image source (the `resources/{id}/file` preview URL or a remote URL). */
  src: string;
  /** Alternative text of the preview (prompt or action of the resource). */
  alt?: string | null;
  /** Heading shown in the toolbar (usually the file name). */
  title?: string | null;
  /** Property rows of the image listed under the preview (optional). */
  rows?: PropertyRow[];
}

/** Zoom steps of the lightbox; `1` fits the image into the stage. */
const ZOOM_STEPS = [1, 1.5, 2, 3, 4];

@Component({
  selector: 'image-viewer',
  imports: [CommonModule, MatDialogModule, MatButtonModule, MatIconModule, MatTooltipModule],
  template: `
    <div class="viewer-bar">
      <span class="viewer-title">{{ data.title || data.alt || 'Image' }}</span>
      <span class="viewer-spacer"></span>
      <button
        mat-icon-button
        type="button"
        matTooltip="Zoom out"
        aria-label="Zoom out"
        [disabled]="zoomIndex === 0"
        (click)="zoomOut()"
      >
        <mat-icon>zoom_out</mat-icon>
      </button>
      <span class="viewer-zoom">{{ zoomLabel }}</span>
      <button
        mat-icon-button
        type="button"
        matTooltip="Zoom in"
        aria-label="Zoom in"
        [disabled]="zoomIndex === steps.length - 1"
        (click)="zoomIn()"
      >
        <mat-icon>zoom_in</mat-icon>
      </button>
      <button
        mat-icon-button
        type="button"
        matTooltip="Fit to window"
        aria-label="Fit to window"
        [disabled]="zoomIndex === 0"
        (click)="resetZoom()"
      >
        <mat-icon>fit_screen</mat-icon>
      </button>
      <button mat-icon-button type="button" matTooltip="Close" aria-label="Close" (click)="close()">
        <mat-icon>close</mat-icon>
      </button>
    </div>

    <div class="viewer-stage" [class.viewer-stage-zoomed]="zoom > 1">
      <img
        class="viewer-image"
        [class.viewer-image-fit]="zoom === 1"
        [style.width.px]="zoom > 1 ? naturalWidth * zoom : null"
        [src]="data.src"
        [alt]="data.alt || 'Image preview'"
        (load)="onImageLoad($event)"
      />
    </div>

    <div class="viewer-meta" *ngIf="data.rows?.length">
      <span class="viewer-meta-item" *ngFor="let row of data.rows">
        <span class="viewer-meta-label">{{ row.label }}</span>
        <span class="viewer-meta-value">{{ row.value }}</span>
      </span>
    </div>
  `,
  styles: [
    `
      :host {
        display: block;
        width: min(92vw, 1080px);
      }
      .viewer-bar {
        display: flex;
        align-items: center;
        gap: 4px;
        padding: 6px 8px 6px 16px;
        border-bottom: 1px solid var(--app-border);
      }
      .viewer-title {
        overflow: hidden;
        font-size: 14px;
        font-weight: 600;
        color: var(--app-text);
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      .viewer-spacer {
        flex: 1 1 auto;
      }
      .viewer-zoom {
        min-width: 46px;
        font-family: var(--app-font-mono);
        font-size: 12px;
        color: var(--app-text-secondary);
        text-align: center;
      }
      .viewer-stage {
        display: flex;
        align-items: center;
        justify-content: center;
        height: min(72vh, 660px);
        padding: 12px;
        overflow: auto;
        background: var(--app-surface-sunken);
      }
      .viewer-stage-zoomed {
        align-items: flex-start;
        justify-content: flex-start;
      }
      .viewer-image {
        flex: 0 0 auto;
        display: block;
      }
      .viewer-image-fit {
        max-width: 100%;
        max-height: 100%;
      }
      .viewer-meta {
        display: flex;
        flex-wrap: wrap;
        gap: 4px 16px;
        padding: 10px 16px;
        border-top: 1px solid var(--app-border);
      }
      .viewer-meta-item {
        display: inline-flex;
        gap: 6px;
        font-size: 12px;
      }
      .viewer-meta-label {
        color: var(--app-text-muted);
      }
      .viewer-meta-value {
        font-family: var(--app-font-mono);
        color: var(--app-text);
      }
    `,
  ],
})
export class ImageViewerComponent {
  steps = ZOOM_STEPS;
  zoomIndex = 0;
  naturalWidth = 0;

  constructor(
    @Inject(MAT_DIALOG_DATA) public data: ImageViewerData,
    private dialogRef: MatDialogRef<ImageViewerComponent>,
  ) {}

  get zoom(): number {
    return this.steps[this.zoomIndex];
  }

  get zoomLabel(): string {
    return `${Math.round(this.zoom * 100)}%`;
  }

  /** Width of the image at its own resolution, used once zoomed past the fit. */
  onImageLoad(event: Event): void {
    this.naturalWidth = (event.target as HTMLImageElement).naturalWidth;
  }

  zoomIn(): void {
    this.zoomIndex = Math.min(this.steps.length - 1, this.zoomIndex + 1);
  }

  zoomOut(): void {
    this.zoomIndex = Math.max(0, this.zoomIndex - 1);
  }

  resetZoom(): void {
    this.zoomIndex = 0;
  }

  close(): void {
    this.dialogRef.close();
  }
}
