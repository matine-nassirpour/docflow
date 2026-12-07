import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { type ComponentFixture, TestBed } from '@angular/core/testing';
import { MatPaginator } from '@angular/material/paginator';
import { By } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import { vi } from 'vitest';

import { apiErrorInterceptor } from '../../core/interceptors/api-error-interceptor';
import type { JobPage, JobStats, JobSummary } from '../../core/models/job';
import { Dashboard } from './dashboard';
import { FormGroupDirective } from '@angular/forms';

const JOB_ID = '550e8400-e29b-41d4-a716-446655440000';
const REQUEST_ID = '66a4e7e8-c185-47b6-a357-31a06326bd13';

const SAMPLE_JOB: JobSummary = {
  id: JOB_ID,
  parent_job_id: null,
  status: 'SUCCEEDED',
  attempt_count: 1,
  worker_name: 'worker-1',
  created_at: '2026-12-07T08:00:00Z',
  started_at: '2026-12-07T08:00:01Z',
  finished_at: '2026-12-07T08:00:02Z',
  duration_ms: 124,
  document: {
    id: '550e8400-e29b-41d4-a716-446655440001',
    original_filename: 'sales.xlsx',
    document_type: 'EXCEL',
    mime_type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    size_bytes: 4096,
    created_at: '2026-12-07T08:00:00Z',
  },
};

const SAMPLE_PAGE: JobPage = {
  items: [SAMPLE_JOB],
  page: 1,
  page_size: 20,
  total: 45,
  total_pages: 3,
};

const EMPTY_PAGE: JobPage = {
  items: [],
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
};

const SAMPLE_STATS: JobStats = {
  total_jobs: 45,
  queued: 2,
  processing: 1,
  retrying: 0,
  succeeded: 40,
  failed: 1,
  rejected: 1,
  total_documents: 44,
  average_duration_ms: 124,
  success_rate: 95.24,
};

describe('Dashboard', () => {
  let fixture: ComponentFixture<Dashboard>;
  let http: HttpTestingController;

  function historyRequest() {
    return http.expectOne((request) => request.url === '/api/v1/jobs');
  }

  function flushInitialRequests(page = SAMPLE_PAGE): void {
    http.expectOne('/api/v1/jobs/stats').flush(SAMPLE_STATS);

    historyRequest().flush(page);

    fixture.detectChanges();
  }

  function root(): HTMLElement {
    return fixture.nativeElement as HTMLElement;
  }

  function search(value: string): void {
    const input = root().querySelector<HTMLInputElement>('input[formControlName="search"]');

    if (!input) {
      throw new Error('Search input not found');
    }

    input.value = value;
    input.dispatchEvent(new Event('input'));
  }

  function clickButton(label: string): void {
    const button = Array.from(root().querySelectorAll('button')).find(
      (candidate) => candidate.textContent?.trim() === label,
    );

    if (!button) {
      throw new Error(`Button not found: ${label}`);
    }

    button.click();
    fixture.detectChanges();
  }

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Dashboard],
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([apiErrorInterceptor])),
        provideHttpClientTesting(),
      ],
    }).compileComponents();

    http = TestBed.inject(HttpTestingController);

    fixture = TestBed.createComponent(Dashboard);
    fixture.detectChanges();
  });

  afterEach(() => {
    vi.useRealTimers();
    http.verify();
  });

  it('should load statistics and the first page on initialization', () => {
    const stats = http.expectOne('/api/v1/jobs/stats');
    const history = historyRequest();

    expect(stats.request.method).toBe('GET');
    expect(history.request.params.get('page')).toBe('1');
    expect(history.request.params.get('page_size')).toBe('20');

    stats.flush(SAMPLE_STATS);
    history.flush(SAMPLE_PAGE);

    fixture.detectChanges();

    expect(root().textContent).toContain('sales.xlsx');
    expect(root().textContent).toContain('95.24%');
    expect(root().textContent).toContain('Succeeded');
  });

  it('should display an empty history', () => {
    flushInitialRequests(EMPTY_PAGE);

    expect(root().textContent).toContain('No matching jobs');
  });

  it('should render a link to the processing job', () => {
    flushInitialRequests();

    const link = root().querySelector<HTMLAnchorElement>('.document-link');

    expect(link?.getAttribute('href')).toBe(`/jobs/${JOB_ID}`);
  });

  it('should display an error without losing statistics', () => {
    http.expectOne('/api/v1/jobs/stats').flush(SAMPLE_STATS);

    historyRequest().flush(
      {
        code: 'DATABASE_UNAVAILABLE',
        message: 'Database temporarily unavailable',
        job_id: null,
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
        headers: { 'X-Request-ID': REQUEST_ID },
      },
    );

    fixture.detectChanges();

    expect(root().textContent).toContain('Unable to load processing history');
    expect(root().textContent).toContain(REQUEST_ID);
    expect(root().textContent).toContain('Total jobs');
  });

  it('should display history even when statistics fail', () => {
    http.expectOne('/api/v1/jobs/stats').flush(null, {
      status: 500,
      statusText: 'Internal Server Error',
    });

    historyRequest().flush(SAMPLE_PAGE);

    fixture.detectChanges();

    expect(root().textContent).toContain('Unable to load statistics');
    expect(root().textContent).toContain('sales.xlsx');
  });

  it('should refresh both data sources', () => {
    flushInitialRequests();

    clickButton('Refresh');

    http.expectOne('/api/v1/jobs/stats').flush(SAMPLE_STATS);
    historyRequest().flush(SAMPLE_PAGE);
  });

  it('should request a new page from the server', () => {
    flushInitialRequests();

    const paginator = fixture.debugElement.query(By.directive(MatPaginator))
      .componentInstance as MatPaginator;

    paginator.page.emit({
      pageIndex: 1,
      pageSize: 20,
      previousPageIndex: 0,
      length: 45,
    });

    const request = historyRequest();

    expect(request.request.params.get('page')).toBe('2');
    expect(request.request.params.get('page_size')).toBe('20');

    request.flush({
      ...SAMPLE_PAGE,
      page: 2,
    });

    http.expectNone('/api/v1/jobs/stats');
  });

  it('should reset the page when the page size changes', () => {
    flushInitialRequests();

    const paginator = fixture.debugElement.query(By.directive(MatPaginator))
      .componentInstance as MatPaginator;

    paginator.page.emit({
      pageIndex: 2,
      pageSize: 10,
      previousPageIndex: 0,
      length: 45,
    });

    const request = historyRequest();

    expect(request.request.params.get('page')).toBe('1');
    expect(request.request.params.get('page_size')).toBe('10');

    request.flush({
      ...SAMPLE_PAGE,
      page_size: 10,
      total_pages: 5,
    });
  });

  it('should debounce filename searches', () => {
    flushInitialRequests();

    vi.useFakeTimers();

    search('s');
    vi.advanceTimersByTime(100);

    search('sa');
    vi.advanceTimersByTime(100);

    search('sales');
    vi.advanceTimersByTime(299);

    http.expectNone((request) => request.url === '/api/v1/jobs');

    vi.advanceTimersByTime(1);

    const request = historyRequest();

    expect(request.request.params.get('search')).toBe('sales');
    expect(request.request.params.get('page')).toBe('1');

    request.flush(SAMPLE_PAGE);
  });

  it('should cancel an outdated history request immediately', () => {
    flushInitialRequests();

    clickButton('Refresh history');

    const previous = historyRequest();

    vi.useFakeTimers();

    search('report');

    expect(previous.cancelled).toBe(true);

    vi.advanceTimersByTime(300);

    const current = historyRequest();

    expect(current.request.params.get('search')).toBe('report');

    current.flush(EMPTY_PAGE);
  });

  it('should clear the pending search when filters are cleared', () => {
    flushInitialRequests();

    vi.useFakeTimers();

    search('sales');

    clickButton('Clear filters');

    const request = historyRequest();

    expect(request.request.params.has('search')).toBe(false);
    expect(request.request.params.get('page')).toBe('1');

    request.flush(SAMPLE_PAGE);

    vi.advanceTimersByTime(300);

    http.expectNone((candidate) => candidate.url === '/api/v1/jobs');
  });

  it('should recover from an HTTP error on refresh', () => {
    http.expectOne('/api/v1/jobs/stats').flush(SAMPLE_STATS);

    historyRequest().flush(null, {
      status: 503,
      statusText: 'Service Unavailable',
    });

    fixture.detectChanges();

    clickButton('Refresh history');

    historyRequest().flush(SAMPLE_PAGE);

    fixture.detectChanges();

    expect(root().textContent).toContain('sales.xlsx');
    expect(root().textContent).not.toContain('Unable to load processing history');
  });

  it('should cancel pending history requests on destruction', () => {
    http.expectOne('/api/v1/jobs/stats').flush(SAMPLE_STATS);

    const request = historyRequest();

    fixture.destroy();

    expect(request.cancelled).toBe(true);
  });

  it('should combine status and document type filters', () => {
    flushInitialRequests();

    const form = fixture.debugElement
      .query(By.directive(FormGroupDirective))
      .injector.get(FormGroupDirective).form;

    form.get('status')?.setValue('SUCCEEDED');

    const statusRequest = historyRequest();

    expect(statusRequest.request.params.get('status')).toBe('SUCCEEDED');
    expect(statusRequest.request.params.get('page')).toBe('1');

    statusRequest.flush(SAMPLE_PAGE);

    form.get('documentType')?.setValue('EXCEL');

    const combinedRequest = historyRequest();

    expect(combinedRequest.request.params.get('status')).toBe('SUCCEEDED');
    expect(combinedRequest.request.params.get('document_type')).toBe('EXCEL');
    expect(combinedRequest.request.params.get('page')).toBe('1');

    combinedRequest.flush(SAMPLE_PAGE);
  });
});
