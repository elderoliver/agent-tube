import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { PropertyRow, ResourceProperties, propertyRows } from '../../models/media';

/**
 * Panel with the technical properties of a resource file: image size, video
 * codec and bitrates, audio channels, format and file size.
 *
 * The parent owns the state: it decides whether the panel is shown and passes
 * the answer of `GET /api/resources/{id}/properties`, or the loading / error
 * state of that request.
 */
@Component({
  selector: 'resource-properties',
  imports: [CommonModule, MatProgressSpinnerModule],
  template: `
    <div class="properties-state" *ngIf="loading">
      <mat-spinner diameter="16" class="properties-spinner"></mat-spinner>
      <span>Reading file properties…</span>
    </div>
    <div class="properties-error" *ngIf="error">{{ error }}</div>
    <ng-container *ngIf="properties">
      <div class="property-grid" *ngIf="rows.length; else noRows">
        <span class="property-cell" *ngFor="let row of rows">
          <span class="property-label">{{ row.label }}</span>
          <span class="property-value">{{ row.value }}</span>
        </span>
      </div>
      <ng-template #noRows>
        <span class="properties-empty" *ngIf="!loading">No readable properties.</span>
      </ng-template>
      <span class="properties-warning" *ngIf="properties.warning">{{ properties.warning }}</span>
    </ng-container>
  `,
  styles: [
    `
      /* The panel is a full width row below the resource card it belongs to. */
      :host {
        flex: 1 1 100%;
        display: flex;
        flex-direction: column;
        gap: 6px;
        /* Lines the panel up with the text column (96px preview + 8px gap). */
        margin-left: 104px;
        padding: 8px 10px;
        background: var(--app-surface-sunken);
        border: 1px solid var(--app-border-subtle);
        border-radius: var(--app-radius-sm);
      }
      .properties-state {
        display: flex;
        align-items: center;
        gap: 6px;
        color: var(--app-text-secondary);
        font-size: 12px;
      }
      .properties-spinner {
        flex: 0 0 auto;
        --mdc-circular-progress-active-indicator-color: var(--app-accent-cyan);
      }
      .properties-error,
      .properties-warning,
      .properties-empty {
        font-size: 12px;
      }
      .properties-error,
      .properties-warning {
        color: var(--app-warning);
      }
      .properties-empty {
        color: var(--app-text-muted);
      }
      .property-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
        gap: 8px 18px;
      }
      .property-cell {
        display: flex;
        flex-direction: column;
        gap: 2px;
        min-width: 0;
      }
      .property-label {
        color: var(--app-text-muted);
        font-size: 11px;
        text-transform: uppercase;
      }
      .property-value {
        color: var(--app-text);
        font-family: var(--app-font-mono);
        font-size: 12px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
    `,
  ],
})
export class ResourcePropertiesComponent {
  @Input() properties: ResourceProperties | null = null;
  @Input() loading = false;
  @Input() error: string | null = null;

  /** Label/value rows of the properties that were read. */
  get rows(): PropertyRow[] {
    return this.properties ? propertyRows(this.properties) : [];
  }
}
