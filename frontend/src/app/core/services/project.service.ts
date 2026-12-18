import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { Project, ProjectSettings, ProjectTemplate } from '../models/project';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class ProjectService {
  constructor(private api: ApiService) {}

  list(): Observable<Project[]> {
    return this.api.get<Project[]>('/projects');
  }

  create(name: string): Observable<Project> {
    return this.api.post<Project>('/projects', { name });
  }

  getById(id: number): Observable<Project> {
    return this.api.get<Project>(`/projects/${id}`);
  }

  update(id: number, fields: Partial<Project>): Observable<Project> {
    return this.api.put<Project>(`/projects/${id}`, fields);
  }

  saveSettings(id: number, fields: ProjectSettings): Observable<Project> {
    return this.api.put<Project>(`/projects/${id}/settings`, fields);
  }

  assignGroup(id: number, groupId: number, templateIds: number[]): Observable<Project> {
    return this.api.post<Project>(`/projects/${id}/group`, { groupId, templateIds });
  }

  getSelection(id: number): Observable<ProjectTemplate[]> {
    return this.api.get<ProjectTemplate[]>(`/projects/${id}/selection`);
  }
}
