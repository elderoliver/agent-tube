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

export function effectParameterValues(effect: AppliedEffect): string[] {
  return [effect.parameter1, effect.parameter2, effect.parameter3, effect.parameter4].filter(
    (value): value is string => !!value,
  );
}

export function effectLabel(effect: AppliedEffect, catalog: EffectDefinition[]): string {
  const def = catalog.find((e) => e.name === effect.effectName);
  return def?.label ?? effect.effectName;
}
