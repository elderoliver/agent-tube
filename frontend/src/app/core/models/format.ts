/**
 * Standard size and position formats ("presets") shared by the template and
 * resource forms.
 *
 * The pixel offsets produced here mirror the placement rules of
 * `app/services/moviepy_service.py` (`_fit_size` / `_resolve_axis`) so a preset
 * picked in the UI lands exactly where the renderer places the resource.
 */

/** Pixel dimension pair. */
export interface SizeRef {
  width: number;
  height: number;
}

/** Pixel offset of the overlay's top-left corner inside the canvas. */
export interface PixelPosition {
  x: number;
  y: number;
}

export interface SizePreset {
  id: string;
  label: string;
  width: number;
  height: number;
}

/** Standard video and social formats offered in the size pickers. */
export const SIZE_PRESETS: SizePreset[] = [
  { id: 'full-hd', label: 'Full HD', width: 1920, height: 1080 },
  { id: 'hd', label: 'HD', width: 1280, height: 720 },
  { id: 'medium', label: 'Medium', width: 854, height: 480 },
  { id: 'small', label: 'Small', width: 640, height: 360 },
  { id: 'square', label: 'Square', width: 1080, height: 1080 },
  { id: 'portrait', label: 'Portrait', width: 1080, height: 1920 },
  { id: 'classic', label: 'Classic 4:3', width: 1024, height: 768 },
];

/** Id of the dynamic preset that stands for the source video resolution. */
export const SOURCE_SIZE_PRESET_ID = 'source';

/**
 * Canvas assumed by the position presets while the real one is unknown (the
 * template has no Size X / Size Y and no source video resolution was passed).
 * Keeps the position picker usable instead of disabling every preset.
 */
export const DEFAULT_CANVAS_SIZE: SizeRef = { width: 1920, height: 1080 };

/**
 * Presets offered for a size picker.
 *
 * When the source video size is known (project-scoped dialogs) every format
 * that would not fit into it is hidden and a "Match source" format is offered
 * first. Without a source (global Configuration) every standard format is
 * listed and the numeric fields stay free for custom sizes.
 */
export function sizePresetsFor(source?: SizeRef | null): SizePreset[] {
  if (!source || source.width <= 0 || source.height <= 0) {
    return [...SIZE_PRESETS];
  }
  return [
    {
      id: SOURCE_SIZE_PRESET_ID,
      label: 'Match source',
      width: Math.round(source.width),
      height: Math.round(source.height),
    },
    ...SIZE_PRESETS.filter(
      (preset) => preset.width <= source.width && preset.height <= source.height,
    ),
  ];
}

/** "1920 × 1080" style label; "—" when the size is unknown. */
export function dimensionLabel(size: SizeRef | null | undefined): string {
  if (!size) {
    return '—';
  }
  return `${size.width} × ${size.height}`;
}

/** Preset matching a width/height pair; `null` when the size is custom. */
export function findSizePreset(
  width: unknown,
  height: unknown,
  presets: SizePreset[] = SIZE_PRESETS,
): SizePreset | null {
  const w = toNumber(width);
  const h = toNumber(height);
  if (w == null || h == null) {
    return null;
  }
  return (
    presets.find(
      (preset) => preset.width === Math.round(w) && preset.height === Math.round(h),
    ) ?? null
  );
}

/**
 * Human-readable size summary for list cards: "Full HD (1920 × 1080)",
 * "Custom (960 × 540)" or "Not set".
 */
export function sizeSummary(
  width: unknown,
  height: unknown,
  presets: SizePreset[] = SIZE_PRESETS,
): string {
  const w = toNumber(width);
  const h = toNumber(height);
  if (w == null && h == null) {
    return 'Not set';
  }
  if (w == null || h == null) {
    return `${w ?? '—'} × ${h ?? '—'}`;
  }
  const preset = findSizePreset(w, h, presets);
  const dims = `${Math.round(w)} × ${Math.round(h)}`;
  return preset ? `${preset.label} (${dims})` : `Custom (${dims})`;
}

/** Relative padding used by the padded position presets (5% of the axis). */
export const POSITION_PADDING_RATIO = 0.05;

/** Smallest padding in pixels, so tiny canvases still keep a visible inset. */
export const POSITION_MIN_PADDING = 16;

/** Padding in pixels for a canvas axis. */
export function positionPadding(canvasAxis: number): number {
  return Math.max(POSITION_MIN_PADDING, Math.round(canvasAxis * POSITION_PADDING_RATIO));
}

/**
 * Anchor of a preset along one axis.
 *
 * `start` / `end` keep the overlay against the edge, `center` splits the free
 * space, and the `*-padding` anchors inset it by {@link positionPadding}.
 */
type AxisAnchor = 'start' | 'center' | 'end' | 'start-padding' | 'end-padding';

export interface PositionPreset {
  id: string;
  label: string;
  /** Pixel offset of an overlay of `overlay` size inside `canvas`. */
  resolve(canvas: SizeRef, overlay: SizeRef): PixelPosition;
}

/** Offset of one axis, clamped like `_resolve_axis` does at render time. */
function axisOffset(anchor: AxisAnchor, canvas: number, overlay: number): number {
  const limit = Math.max(0, canvas - overlay);
  switch (anchor) {
    case 'start':
      return 0;
    case 'start-padding':
      return Math.min(positionPadding(canvas), limit);
    case 'end':
      return limit;
    case 'end-padding':
      return Math.max(0, limit - positionPadding(canvas));
    default:
      // The renderer centres with an integer division, so floor here too.
      return Math.floor(limit / 2);
  }
}

function positionPreset(
  id: string,
  label: string,
  x: AxisAnchor,
  y: AxisAnchor,
): PositionPreset {
  return {
    id,
    label,
    resolve: (canvas: SizeRef, overlay: SizeRef) => ({
      x: axisOffset(x, canvas.width, overlay.width),
      y: axisOffset(y, canvas.height, overlay.height),
    }),
  };
}

/** Standard positions, calculated from the canvas (template/source) and overlay size. */
export const POSITION_PRESETS: PositionPreset[] = [
  positionPreset('center', 'Center', 'center', 'center'),
  positionPreset('top-left', 'Top left', 'start', 'start'),
  positionPreset('top-center', 'Top center', 'center', 'start'),
  positionPreset('top-right', 'Top right', 'end', 'start'),
  positionPreset('middle-left', 'Middle left', 'start', 'center'),
  positionPreset('middle-right', 'Middle right', 'end', 'center'),
  positionPreset('bottom-left', 'Bottom left', 'start', 'end'),
  positionPreset('bottom-center', 'Bottom center', 'center', 'end'),
  positionPreset('bottom-right', 'Bottom right', 'end', 'end'),
  positionPreset('left-padded', 'Left with padding', 'start-padding', 'center'),
  positionPreset('right-padded', 'Right with padding', 'end-padding', 'center'),
];

/** Resolve a preset id into pixel offsets; `null` when the id is unknown. */
export function resolvePositionPreset(
  presetId: string,
  canvas: SizeRef,
  overlay: SizeRef,
  presets: PositionPreset[] = POSITION_PRESETS,
): PixelPosition | null {
  const preset = presets.find((item) => item.id === presetId);
  return preset ? preset.resolve(canvas, overlay) : null;
}

/** Preset matching the stored position; `null` when the position is custom. */
export function findPositionPreset(
  x: unknown,
  y: unknown,
  canvas: SizeRef | null | undefined,
  overlay: SizeRef | null | undefined,
  presets: PositionPreset[] = POSITION_PRESETS,
): PositionPreset | null {
  const posX = toNumber(x);
  const posY = toNumber(y);
  if (!canvas || !overlay || posX == null || posY == null) {
    return null;
  }
  return (
    presets.find((preset) => {
      const offset = preset.resolve(canvas, overlay);
      return offset.x === Math.round(posX) && offset.y === Math.round(posY);
    }) ?? null
  );
}

/**
 * Human-readable position: the preset label when the values match one,
 * otherwise "x, y", or "Not set".
 */
export function positionSummary(
  x: unknown,
  y: unknown,
  canvas: SizeRef | null | undefined,
  overlay: SizeRef | null | undefined,
): string {
  const posX = toNumber(x);
  const posY = toNumber(y);
  if (posX == null && posY == null) {
    return 'Not set';
  }
  const preset = findPositionPreset(posX, posY, canvas, overlay);
  if (preset) {
    return preset.label;
  }
  return `${posX == null ? '—' : Math.round(posX)}, ${posY == null ? '—' : Math.round(posY)}`;
}

/**
 * Resource box clamped to the canvas: an unset (or non-positive) dimension
 * falls back to the canvas axis, exactly like the renderer does before it
 * fits the media into the box.
 */
export function fitBox(width: unknown, height: unknown, canvas: SizeRef): SizeRef {
  const w = toNumber(width);
  const h = toNumber(height);
  return {
    width: Math.min(canvas.width, w != null && w > 0 ? w : canvas.width),
    height: Math.min(canvas.height, h != null && h > 0 ? h : canvas.height),
  };
}

/**
 * Fit `natural` inside `max` keeping the aspect ratio.
 *
 * Mirrors `_fit_size` in `app/services/moviepy_service.py`, including the even
 * rounding required by libx264, so the preset positions stay exact.
 */
export function fitSize(natural: SizeRef, max: SizeRef): SizeRef {
  if (natural.width <= 0 || natural.height <= 0) {
    return {
      width: Math.max(2, Math.round(max.width)),
      height: Math.max(2, Math.round(max.height)),
    };
  }
  const ratio = Math.min(max.width / natural.width, max.height / natural.height);
  return {
    width: evenSize(natural.width * ratio),
    height: evenSize(natural.height * ratio),
  };
}

/** Round down to the nearest even number (minimum 2), like `_even` server-side. */
function evenSize(value: number): number {
  const rounded = Math.round(value);
  return Math.max(2, rounded - (rounded % 2));
}

function toNumber(value: unknown): number | null {
  if (value === null || value === undefined) {
    return null;
  }
  if (typeof value === 'string' && value.trim() === '') {
    return null;
  }
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}
