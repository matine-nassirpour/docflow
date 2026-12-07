import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';

import type { JobAccepted, JobPage, JobStats } from '../models/job';
import { DocflowApi } from './docflow-api';

const JOB_ID = '550e8400-e29b-41d4-a716-446655440000';
const REQUEST_ID = '66a4e7e8-c185-47b6-a357-31a06326bd13';

const ACCEPTED: JobAccepted = {
  job_id: JOB_ID,
  status_url: `/api/v1/jobs/${JOB_ID}`,
};

const EMPTY_PAGE: JobPage = {
  items: [],
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
};

const EMPTY_STATS: JobStats = {
  total_jobs: 0,
  queued: 0,
  processing: 0,
  retrying: 0,
  succeeded: 0,
  failed: 0,
  rejected: 0,
  total_documents: 0,
  average_duration_ms: null,
  success_rate: 0,
};

describe('DocflowApi', () => {
  let api: DocflowApi;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });

    api = TestBed.inject(DocflowApi);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should upload a single multipart file', async () => {
    const file = new File(['sample'], 'report.pdf', {
      type: 'application/pdf',
    });

    const result = firstValueFrom(api.uploadDocument(file));

    const request = http.expectOne('/api/v1/documents');

    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeInstanceOf(FormData);
    expect(request.request.headers.has('Content-Type')).toBe(false);

    const body = request.request.body as FormData;
    const uploaded = body.get('file');

    expect(uploaded).toBeInstanceOf(File);
    expect((uploaded as File).name).toBe('report.pdf');
    expect(Array.from(body.keys())).toEqual(['file']);

    request.flush(ACCEPTED, {
      status: 202,
      statusText: 'Accepted',
      headers: { 'X-Request-ID': REQUEST_ID },
    });

    const response = await result;

    expect(response.status).toBe(202);
    expect(response.body).toEqual(ACCEPTED);
    expect(response.headers.get('X-Request-ID')).toBe(REQUEST_ID);
  });

  it('should list jobs without optional filters', async () => {
    const result = firstValueFrom(api.listJobs());

    const request = http.expectOne('/api/v1/jobs');

    expect(request.request.method).toBe('GET');
    expect(request.request.params.keys()).toEqual([]);

    request.flush(EMPTY_PAGE);

    expect(await result).toEqual(EMPTY_PAGE);
  });

  it('should send pagination and document filters', async () => {
    const result = firstValueFrom(
      api.listJobs({
        page: 2,
        page_size: 10,
        status: 'SUCCEEDED',
        document_type: 'EXCEL',
        search: ' sales ',
      }),
    );

    const request = http.expectOne((candidate) => candidate.url === '/api/v1/jobs');

    expect(request.request.params.get('page')).toBe('2');
    expect(request.request.params.get('page_size')).toBe('10');
    expect(request.request.params.get('status')).toBe('SUCCEEDED');
    expect(request.request.params.get('document_type')).toBe('EXCEL');
    expect(request.request.params.get('search')).toBe('sales');

    request.flush({
      ...EMPTY_PAGE,
      page: 2,
      page_size: 10,
    });

    expect((await result).page).toBe(2);
  });

  it('should omit whitespace-only searches', async () => {
    const result = firstValueFrom(api.listJobs({ search: '   ' }));

    const request = http.expectOne('/api/v1/jobs');

    expect(request.request.params.has('search')).toBe(false);

    request.flush(EMPTY_PAGE);

    expect(await result).toEqual(EMPTY_PAGE);
  });

  it('should retrieve job details', async () => {
    const result = firstValueFrom(api.getJob(JOB_ID));

    const request = http.expectOne(`/api/v1/jobs/${JOB_ID}`);

    expect(request.request.method).toBe('GET');

    const payload = {
      id: JOB_ID,
      parent_job_id: null,
      status: 'QUEUED',
      attempt_count: 0,
      worker_name: null,
      created_at: '2026-12-07T08:00:00Z',
      started_at: null,
      finished_at: null,
      duration_ms: null,
      document: {
        id: '550e8400-e29b-41d4-a716-446655440001',
        original_filename: 'report.pdf',
        document_type: 'PDF',
        mime_type: 'application/pdf',
        size_bytes: 1024,
        created_at: '2026-12-07T08:00:00Z',
      },
      celery_task_id: JOB_ID,
      result: null,
      error_code: null,
      error_message: null,
      thumbnail_url: null,
    };

    request.flush(payload);

    expect((await result).id).toBe(JOB_ID);
  });

  it('should retrieve statistics', async () => {
    const result = firstValueFrom(api.getStats());

    const request = http.expectOne('/api/v1/jobs/stats');

    expect(request.request.method).toBe('GET');

    request.flush(EMPTY_STATS);

    expect(await result).toEqual(EMPTY_STATS);
  });

  it.each(['retry', 'republish'] as const)('should submit a %s request', async (operation) => {
    const result = firstValueFrom(
      operation === 'retry' ? api.retryJob(JOB_ID) : api.republishJob(JOB_ID),
    );

    const request = http.expectOne(`/api/v1/jobs/${JOB_ID}/${operation}`);

    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeNull();

    request.flush(ACCEPTED, {
      status: 202,
      statusText: 'Accepted',
    });

    expect((await result).body).toEqual(ACCEPTED);
  });

  it('should retrieve a binary thumbnail', async () => {
    const result = firstValueFrom(api.getThumbnail(JOB_ID));

    const request = http.expectOne(`/api/v1/jobs/${JOB_ID}/thumbnail`);

    expect(request.request.method).toBe('GET');
    expect(request.request.responseType).toBe('blob');

    const blob = new Blob(['sample'], { type: 'image/png' });

    request.flush(blob);

    expect(await result).toBe(blob);
  });

  it('should retrieve application liveness', async () => {
    const result = firstValueFrom(api.getLiveness());

    const request = http.expectOne('/health/live');

    request.flush({ status: 'ok' });

    expect(await result).toEqual({ status: 'ok' });
  });

  it('should retrieve infrastructure readiness', async () => {
    const result = firstValueFrom(api.getReadiness());

    const request = http.expectOne('/health/ready');

    const payload = {
      status: 'ready',
      dependencies: {
        postgres: true,
        rabbitmq: true,
        redis: true,
        storage: true,
      },
    };

    request.flush(payload);

    expect(await result).toEqual(payload);
  });
});
