import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse, HttpEvent, HttpEventType } from '@angular/common/http';
import { Observable, throwError } from 'rxjs';
import { catchError, filter, map } from 'rxjs/operators';

export interface ApiError {
  code: string;
  message: string;
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly baseUrl = '/api';

  constructor(private http: HttpClient) {}

  get<T>(path: string): Observable<T> {
    return this.http.get<{ data: T }>(this.url(path)).pipe(
      map((res) => res.data),
      catchError((err: HttpErrorResponse) => throwError(() => this.toApiError(err))),
    );
  }

  post<T>(path: string, body?: unknown): Observable<T> {
    return this.http.post<{ data: T }>(this.url(path), body).pipe(
      map((res) => res.data),
      catchError((err: HttpErrorResponse) => throwError(() => this.toApiError(err))),
    );
  }

  put<T>(path: string, body?: unknown): Observable<T> {
    return this.http.put<{ data: T }>(this.url(path), body).pipe(
      map((res) => res.data),
      catchError((err: HttpErrorResponse) => throwError(() => this.toApiError(err))),
    );
  }

  delete<T>(path: string): Observable<T> {
    return this.http.delete<{ data?: T }>(this.url(path)).pipe(
      map((res) => (res?.data ?? null) as T),
      catchError((err: HttpErrorResponse) => throwError(() => this.toApiError(err))),
    );
  }

  postMultipart<T>(path: string, formData: FormData, onProgress?: (pct: number) => void): Observable<T> {
    return this.upload<T>('POST', path, formData, onProgress);
  }

  putMultipart<T>(path: string, formData: FormData, onProgress?: (pct: number) => void): Observable<T> {
    return this.upload<T>('PUT', path, formData, onProgress);
  }

  private upload<T>(method: string, path: string, formData: FormData, onProgress?: (pct: number) => void): Observable<T> {
    return this.http
      .request<{ data: T }>(method, this.url(path), {
        body: formData,
        reportProgress: true,
        observe: 'events',
      })
      .pipe(
        map((event: HttpEvent<{ data: T }>) => {
          if (event.type === HttpEventType.UploadProgress) {
            const total = event.total || 0;
            onProgress?.(total ? Math.round((event.loaded / total) * 100) : 0);
            return null;
          }
          if (event.type === HttpEventType.Response) {
            return event.body ? event.body.data : (null as unknown as T);
          }
          return null;
        }),
        filter((value): value is T => value !== null),
        catchError((err: HttpErrorResponse) => throwError(() => this.toApiError(err))),
      );
  }

  private url(path: string): string {
    return `${this.baseUrl}${path}`;
  }

  private toApiError(err: HttpErrorResponse): ApiError {
    const body = err?.error as { error?: ApiError } | undefined;
    if (body?.error?.code) {
      return { code: body.error.code, message: body.error.message };
    }
    return { code: `HTTP_${err.status}`, message: err.message || 'Request failed.' };
  }
}
