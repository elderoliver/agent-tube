import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { Template } from '../models/template';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class TemplateService {
  constructor(private api: ApiService) {}

  list(type?: number): Observable<Template[]> {
    const qs = type != null ? `?type=${type}` : '';
    return this.api.get<Template[]>(`/templates${qs}`);
  }

  getById(id: number): Observable<Template> {
    return this.api.get<Template>(`/templates/${id}`);
  }

  create(payload: Partial<Template>): Observable<Template> {
    return this.api.post<Template>('/templates', payload);
  }

  update(id: number, payload: Partial<Template>): Observable<Template> {
    return this.api.put<Template>(`/templates/${id}`, payload);
  }

  delete(id: number): Observable<null> {
    return this.api.delete<null>(`/templates/${id}`);
  }
}
