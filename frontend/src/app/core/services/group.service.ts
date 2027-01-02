import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { TemplateGroup, GroupItem } from '../models/group';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class GroupService {
  constructor(private api: ApiService) {}

  list(): Observable<TemplateGroup[]> {
    return this.api.get<TemplateGroup[]>('/groups');
  }

  getById(id: number): Observable<TemplateGroup> {
    return this.api.get<TemplateGroup>(`/groups/${id}`);
  }

  create(payload: Partial<TemplateGroup>): Observable<TemplateGroup> {
    return this.api.post<TemplateGroup>('/groups', payload);
  }

  update(id: number, payload: Partial<TemplateGroup>): Observable<TemplateGroup> {
    return this.api.put<TemplateGroup>(`/groups/${id}`, payload);
  }

  delete(id: number): Observable<null> {
    return this.api.delete<null>(`/groups/${id}`);
  }

  listItems(groupId: number): Observable<GroupItem[]> {
    return this.api.get<GroupItem[]>(`/groups/${groupId}/items`);
  }

  addItem(groupId: number, templateId: number, sortOrder = 0): Observable<GroupItem> {
    return this.api.post<GroupItem>(`/groups/${groupId}/items`, { templateId, sortOrder });
  }

  updateItem(groupId: number, itemId: number, sortOrder: number): Observable<GroupItem> {
    return this.api.put<GroupItem>(`/groups/${groupId}/items/${itemId}`, { sortOrder });
  }

  removeItem(groupId: number, itemId: number): Observable<null> {
    return this.api.delete<null>(`/groups/${groupId}/items/${itemId}`);
  }
}
