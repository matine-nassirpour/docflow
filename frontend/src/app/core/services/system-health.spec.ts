import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { SystemHealth } from './system-health';

const READY_REPORT = {
  status: 'ready',
  dependencies: {
    postgres: true,
    rabbitmq: true,
    redis: true,
    storage: true,
  },
};

describe('SystemHealth', () => {
  let service: SystemHealth;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });

    service = TestBed.inject(SystemHealth);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should start with an unknown health status', () => {
    expect(service.status()).toBe('unknown');
    expect(service.report()).toBeNull();
    expect(service.loading()).toBe(false);
    expect(service.label()).toBe('System not checked');
  });

  it('should update its signals after a successful readiness check', () => {
    service.refresh();

    expect(service.loading()).toBe(true);
    expect(service.label()).toBe('Checking system');

    http.expectOne('/health/ready').flush(READY_REPORT);

    expect(service.loading()).toBe(false);
    expect(service.status()).toBe('ready');
    expect(service.report()).toEqual(READY_REPORT);
    expect(service.label()).toBe('System ready');
  });

  it('should distinguish degraded infrastructure from network failures', () => {
    service.refresh();

    const report = {
      status: 'not_ready',
      dependencies: {
        postgres: false,
        rabbitmq: true,
        redis: true,
        storage: true,
      },
    };

    http.expectOne('/health/ready').flush(report, {
      status: 503,
      statusText: 'Service Unavailable',
    });

    expect(service.status()).toBe('not_ready');
    expect(service.report()).toEqual(report);
    expect(service.label()).toBe('System degraded');
    expect(service.loading()).toBe(false);
  });

  it('should handle an unreachable backend', () => {
    service.refresh();

    http.expectOne('/health/ready').error(new ProgressEvent('error'));

    expect(service.status()).toBe('unavailable');
    expect(service.report()).toBeNull();
    expect(service.label()).toBe('Backend unavailable');
    expect(service.loading()).toBe(false);
  });

  it('should handle an invalid readiness response', () => {
    service.refresh();

    http.expectOne('/health/ready').flush({
      status: 'unexpected',
    });

    expect(service.status()).toBe('unavailable');
    expect(service.report()).toBeNull();
    expect(service.loading()).toBe(false);
  });

  it('should handle a generic HTTP 503 response', () => {
    service.refresh();

    http.expectOne('/health/ready').flush('Service unavailable', {
      status: 503,
      statusText: 'Service Unavailable',
    });

    expect(service.status()).toBe('unavailable');
    expect(service.loading()).toBe(false);
  });

  it('should not start overlapping readiness checks', () => {
    service.refresh();
    service.refresh();
    service.refresh();

    const request = http.expectOne('/health/ready');

    request.flush(READY_REPORT);

    expect(service.status()).toBe('ready');
    expect(service.loading()).toBe(false);
  });

  it('should recover after a temporary failure', () => {
    service.refresh();

    http.expectOne('/health/ready').error(new ProgressEvent('error'));

    expect(service.status()).toBe('unavailable');

    service.refresh();

    http.expectOne('/health/ready').flush(READY_REPORT);

    expect(service.status()).toBe('ready');
    expect(service.loading()).toBe(false);
  });
});
