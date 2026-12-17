import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { Agent, ProviderOption } from '../models/agent';
import { ApiService } from './api.service';

@Injectable({ providedIn: 'root' })
export class AgentService {
  constructor(private api: ApiService) {}

  list(): Observable<Agent[]> {
    return this.api.get<Agent[]>('/agents');
  }

  getById(id: number): Observable<Agent> {
    return this.api.get<Agent>(`/agents/${id}`);
  }

  create(payload: Partial<Agent>): Observable<Agent> {
    return this.api.post<Agent>('/agents', payload);
  }

  update(id: number, payload: Partial<Agent>): Observable<Agent> {
    return this.api.put<Agent>(`/agents/${id}`, payload);
  }

  delete(id: number): Observable<null> {
    return this.api.delete<null>(`/agents/${id}`);
  }

  getProviders(): Observable<ProviderOption[]> {
    return this.api.get<ProviderOption[]>('/agents/providers');
  }
}
