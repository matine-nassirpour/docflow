import { HttpClient, HttpParams, type HttpResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import type { Observable } from 'rxjs';

import type { HealthResponse, ReadinessResponse } from '../models/health';
import type { JobAccepted, JobDetail, JobFilters, JobPage, JobStats } from '../models/job';

const API_BASE_URL = '/api/v1';

@Injectable({
  providedIn: 'root',
})
export class DocflowApi {
  private readonly http = inject(HttpClient);

  uploadDocument(file: File): Observable<HttpResponse<JobAccepted>> {
    const body = new FormData();

    body.append('file', file, file.name);

    return this.http.post<JobAccepted>(`${API_BASE_URL}/documents`, body, {
      observe: 'response',
    });
  }

  listJobs(filters: JobFilters = {}): Observable<JobPage> {
    let params = new HttpParams();

    if (filters.page !== undefined) {
      params = params.set('page', filters.page);
    }

    if (filters.page_size !== undefined) {
      params = params.set('page_size', filters.page_size);
    }

    if (filters.status !== undefined) {
      params = params.set('status', filters.status);
    }

    if (filters.document_type !== undefined) {
      params = params.set('document_type', filters.document_type);
    }

    const search = filters.search?.trim();

    if (search) {
      params = params.set('search', search);
    }

    return this.http.get<JobPage>(`${API_BASE_URL}/jobs`, { params });
  }

  getJob(jobId: string): Observable<JobDetail> {
    return this.http.get<JobDetail>(this.jobUrl(jobId));
  }

  getStats(): Observable<JobStats> {
    return this.http.get<JobStats>(`${API_BASE_URL}/jobs/stats`);
  }

  retryJob(jobId: string): Observable<HttpResponse<JobAccepted>> {
    return this.http.post<JobAccepted>(`${this.jobUrl(jobId)}/retry`, null, {
      observe: 'response',
    });
  }

  republishJob(jobId: string): Observable<HttpResponse<JobAccepted>> {
    return this.http.post<JobAccepted>(`${this.jobUrl(jobId)}/republish`, null, {
      observe: 'response',
    });
  }

  getThumbnail(jobId: string): Observable<Blob> {
    return this.http.get(`${this.jobUrl(jobId)}/thumbnail`, {
      responseType: 'blob',
    });
  }

  getLiveness(): Observable<HealthResponse> {
    return this.http.get<HealthResponse>('/health/live');
  }

  getReadiness(): Observable<ReadinessResponse> {
    return this.http.get<ReadinessResponse>('/health/ready', {
      timeout: 30_000,
    });
  }

  private jobUrl(jobId: string): string {
    return `${API_BASE_URL}/jobs/${encodeURIComponent(jobId)}`;
  }
}
