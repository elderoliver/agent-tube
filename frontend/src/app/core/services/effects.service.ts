import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { AppliedEffect, EffectDefinition } from '../models/effect';
import { ApiService } from './api.service';

export interface EffectPayload {
  effectName: string;
  parameters: string[];
}

@Injectable({ providedIn: 'root' })
export class EffectsService {
  constructor(private api: ApiService) {}

  getCatalog(): Observable<EffectDefinition[]> {
    return this.api.get<EffectDefinition[]>('/effects');
  }

  getTemplateEffects(templateId: number): Observable<AppliedEffect[]> {
    return this.api.get<AppliedEffect[]>(`/templates/${templateId}/effects`);
  }

  addTemplateEffect(templateId: number, effect: EffectPayload): Observable<AppliedEffect> {
    return this.api.post<AppliedEffect>(`/templates/${templateId}/effects`, this.toBody(effect));
  }

  removeTemplateEffect(templateId: number, effectId: number): Observable<null> {
    return this.api.delete<null>(`/templates/${templateId}/effects/${effectId}`);
  }

  getResourceEffects(resourceId: number): Observable<AppliedEffect[]> {
    return this.api.get<AppliedEffect[]>(`/resources/${resourceId}/effects`);
  }

  addResourceEffect(resourceId: number, effect: EffectPayload): Observable<AppliedEffect> {
    return this.api.post<AppliedEffect>(`/resources/${resourceId}/effects`, this.toBody(effect));
  }

  removeResourceEffect(resourceId: number, effectId: number): Observable<null> {
    return this.api.delete<null>(`/resources/${resourceId}/effects/${effectId}`);
  }

  private toBody(effect: EffectPayload): Record<string, string> {
    const body: Record<string, string> = { effectName: effect.effectName };
    effect.parameters.forEach((value, index) => {
      body[`parameter${index + 1}`] = value;
    });
    return body;
  }
}
