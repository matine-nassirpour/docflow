import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { App } from './app';
import { routes } from './app.routes';
import { DocflowApi } from './core/api/docflow-api';
import type { JobPage, JobStats } from './core/models/job';
import { makeJob } from './features/jobs/job-test-data';

const READY_REPORT = {
  status: 'ready',
  dependencies: {
    postgres: true,
    rabbitmq: true,
    redis: true,
    storage: true,
  },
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

describe('App', () => {
  let http: HttpTestingController;
  let router: Router;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);

    const api = TestBed.inject(DocflowApi);

    vi.spyOn(api, 'listJobs').mockReturnValue(of(EMPTY_PAGE));
    vi.spyOn(api, 'getStats').mockReturnValue(of(EMPTY_STATS));

    vi.spyOn(api, 'getJob').mockImplementation((jobId) =>
      of(
        makeJob('SUCCEEDED', {
          id: jobId,
          celery_task_id: jobId,
        }),
      ),
    );
  });

  afterEach(() => {
    http.verify();
    vi.restoreAllMocks();
  });

  it('should create the application shell', async () => {
    const fixture = TestBed.createComponent(App);

    fixture.detectChanges();

    http.expectOne('/health/ready').flush(READY_REPORT);

    await fixture.whenStable();

    expect(fixture.componentInstance).toBeTruthy();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelector('.brand')?.textContent).toContain('DocFlow');
    expect(element.querySelector('nav')).not.toBeNull();
    expect(element.textContent).toContain('System ready');
  });

  it('should redirect the root route to the dashboard', async () => {
    const fixture = TestBed.createComponent(App);

    fixture.detectChanges();

    http.expectOne('/health/ready').flush(READY_REPORT);

    await router.navigateByUrl('/');

    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;

    expect(router.url).toBe('/dashboard');
    expect(element.querySelector('h1')?.textContent).toBe('Dashboard');
  });

  it('should navigate to the upload feature', async () => {
    const fixture = TestBed.createComponent(App);

    fixture.detectChanges();

    http.expectOne('/health/ready').flush(READY_REPORT);

    await router.navigateByUrl('/upload');

    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;

    expect(router.url).toBe('/upload');
    expect(element.querySelector('h1')?.textContent).toBe('Upload document');
  });

  it('should navigate to a job details route', async () => {
    const fixture = TestBed.createComponent(App);

    fixture.detectChanges();

    http.expectOne('/health/ready').flush(READY_REPORT);

    const jobId = '550e8400-e29b-41d4-a716-446655440000';

    await router.navigateByUrl(`/jobs/${jobId}`);

    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelector('h1')?.textContent).toBe('Job details');
    expect(element.querySelector('.identifier')?.textContent?.trim()).toBe(jobId);
  });

  it('should redirect unknown routes to the dashboard', async () => {
    const fixture = TestBed.createComponent(App);

    fixture.detectChanges();

    http.expectOne('/health/ready').flush(READY_REPORT);

    await router.navigateByUrl('/unknown-route');

    await fixture.whenStable();

    expect(router.url).toBe('/dashboard');
  });

  it('should refresh the system health from the toolbar', async () => {
    const fixture = TestBed.createComponent(App);

    fixture.detectChanges();

    http.expectOne('/health/ready').flush(READY_REPORT);

    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;

    const button = element.querySelector<HTMLButtonElement>('.system-health button');

    expect(button).not.toBeNull();

    button?.click();

    http.expectOne('/health/ready').flush(
      {
        status: 'not_ready',
        dependencies: {
          postgres: false,
          rabbitmq: true,
          redis: true,
          storage: true,
        },
      },
      {
        status: 503,
        statusText: 'Service Unavailable',
      },
    );

    await fixture.whenStable();

    expect(element.textContent).toContain('System degraded');
  });
});
