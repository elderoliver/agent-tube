import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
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

  create(templateId: number, formData: FormData, onProgress?: (pct: number) => void): Observable<TemplateResource> {
    return this.api.postMultipart<TemplateResource>(`/templates/${templateId}/resources`, formData, onProgress);
  }

  update(id: number, formData: FormData, onProgress?: (pct: number) => void): Observable<TemplateResource> {
    return this.api.putMultipart<TemplateResource>(`/resources/${id}`, formData, onProgress);
  }

  delete(id: number): Observable<null> {
    return this.api.delete<null>(`/resources/${id}`);
  }
}
