import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { ResourceProperties } from '../models/media';
import { TemplateResource } from '../models/resource';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class ResourceService {
  constructor(private api: ApiService) {}

  listByTemplate(templateId: number): Observable<TemplateResource[]> {
    return this.api.get<TemplateResource[]>(`/templates/${templateId}/resources`);
  }

  getById(id: number): Observable<TemplateResource> {
    return this.api.get<TemplateResource>(`/resources/${id}`);
  }

  /** Reads the size, format, codecs and bitrates of the stored file. */
  getProperties(id: number): Observable<ResourceProperties> {
    return this.api.get<ResourceProperties>(`/resources/${id}/properties`);
  }

  create(templateId: number, formData: FormData, onProgress?: (pct: number) => void): Observable<TemplateResource> {
    return this.api.postMultipart<TemplateResource>(`/templates/${templateId}/resources`, formData, onProgress);
  }

  update(id: number, formData: FormData, onProgress?: (pct: number) => void): Observable<TemplateResource> {
    return this.api.putMultipart<TemplateResource>(`/resources/${id}`, formData, onProgress);
  }

  /** Updates only the search prompt of a resource (used by the pre-edit review). */
  updatePrompt(id: number, prompt: string): Observable<TemplateResource> {
    const formData = new FormData();
    formData.append('prompt', prompt);
    return this.api.putMultipart<TemplateResource>(`/resources/${id}`, formData);
  }

  /** Searches the prompt of a generated resource again for a new SerpAPI result. */
  refresh(id: number): Observable<TemplateResource> {
    return this.api.post<TemplateResource>(`/resources/${id}/refresh`);
  }

  delete(id: number): Observable<null> {
    return this.api.delete<null>(`/resources/${id}`);
  }
}
