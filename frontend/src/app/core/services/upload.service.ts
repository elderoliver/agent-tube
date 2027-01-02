import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { Project } from '../models/project';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class UploadService {
  constructor(private api: ApiService) {}

  upload(projectId: number, file: File, onProgress?: (pct: number) => void): Observable<Project> {
    const formData = new FormData();
    formData.append('file', file, file.name);
    return this.api.postMultipart<Project>(`/projects/${projectId}/upload`, formData, onProgress);
  }

  posterUrl(projectId: number): string {
    return `/api/projects/${projectId}/poster`;
  }
}
