export interface EffectParameter {
  key: string;
  label: string;
  type: 'number' | 'text' | 'select';
  default?: string | null;
  min?: number | null;
  max?: number | null;
  options?: string[] | null;
}

export interface EffectDefinition {
  name: string;
  label: string;
  description: string;
  category: string;
  target: string;
  parameters: EffectParameter[];
}

export interface AppliedEffect {
  id: number;
  effectName: string;
  parameter1?: string | null;
  parameter2?: string | null;
  parameter3?: string | null;
  parameter4?: string | null;
}

export const EFFECT_CATEGORY_LABELS: Record<string, string> = {
  visual: 'Visual',
  transition: 'Transition',
  time: 'Time',
  audio: 'Audio',
};

export const EFFECT_CATEGORY_ICONS: Record<string, string> = {
  visual: 'palette',
  transition: 'animation',
  time: 'schedule',
  audio: 'audiotrack',
};

/** Friendly icon per catalog effect, falling back to the category icon. */
export const EFFECT_ICONS: Record<string, string> = {
  EFFECT_ZOOM: 'zoom_in',
  EFFECT_RESIZE: 'aspect_ratio',
  EFFECT_SCROLL: 'open_with',
  EFFECT_BLACK_WHITE: 'contrast',
  EFFECT_LUMINOSITY_CONTRAST: 'brightness_6',
  EFFECT_FADE_IN: 'gradient',
  EFFECT_FADE_OUT: 'gradient',
  EFFECT_CROSSFADE_IN: 'blur_on',
  EFFECT_CROSSFADE_OUT: 'blur_on',
  EFFECT_SLIDE_IN: 'arrow_forward',
  EFFECT_SLIDE_OUT: 'arrow_forward',
  EFFECT_BLINK: 'visibility',
  EFFECT_ACCELERATE: 'fast_forward',
  EFFECT_DECELERATE: 'slow_motion_video',
  EFFECT_VOLUME: 'volume_up',
  EFFECT_AUDIO_FADE_IN: 'graphic_eq',
  EFFECT_AUDIO_FADE_OUT: 'graphic_eq',
  EFFECT_MIRROR_X: 'flip',
  EFFECT_MIRROR_Y: 'flip',
  EFFECT_MARGIN: 'border_style',
  EFFECT_FREEZE: 'ac_unit',
  EFFECT_TIME_MIRROR: 'replay',
  EFFECT_CUT_VIDEO: 'content_cut',
  EFFECT_GAMMA: 'brightness_medium',
  EFFECT_INVERT_COLORS: 'invert_colors',
  EFFECT_MULTIPLY_COLOR: 'color_lens',
  EFFECT_PAINTING: 'brush',
  EFFECT_AUDIO_LOOP: 'repeat',
  EFFECT_AUDIO_NORMALIZE: 'graphic_eq',
  EFFECT_MASK_COLOR: 'opacity',
};

export function effectCategoryLabel(category: string): string {
  return EFFECT_CATEGORY_LABELS[category] ?? category;
}

export function effectCategoryIcon(category: string): string {
  return EFFECT_CATEGORY_ICONS[category] ?? 'auto_awesome';
}

export function effectTargetLabel(target: string): string {
  return target === 'audio' ? 'Audio' : target === 'video' ? 'Video' : 'Both';
}

export function effectTargetIcon(target: string): string {
  switch (target) {
    case 'audio':
      return 'audiotrack';
    case 'video':
      return 'movie';
    default:
      return 'perm_media';
  }
}

export function effectIcon(effectName: string, category?: string | null): string {
  return EFFECT_ICONS[effectName] ?? effectCategoryIcon(category ?? '');
}

export function effectParameterValues(effect: AppliedEffect): string[] {
  return [effect.parameter1, effect.parameter2, effect.parameter3, effect.parameter4].filter(
    (value): value is string => !!value,
  );
}

export function effectLabel(effect: AppliedEffect, catalog: EffectDefinition[]): string {
  const def = catalog.find((e) => e.name === effect.effectName);
  return def?.label ?? effect.effectName;
}

/** Returns the applied parameters as "Label: value" pairs, or '' when unknown. */
export function effectSummary(effect: AppliedEffect, catalog: EffectDefinition[]): string {
  const def = catalog.find((e) => e.name === effect.effectName);
  if (!def) {
    return '';
  }
  if (!def.parameters.length) {
    return 'No parameters';
  }
  const values = [effect.parameter1, effect.parameter2, effect.parameter3, effect.parameter4];
  return def.parameters
    .map((param, index) => {
      const value = (values[index] ?? '').trim();
      return `${param.label}: ${value || param.default || '—'}`;
    })
    .join(' · ');
}
