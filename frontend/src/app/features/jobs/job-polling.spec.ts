import { type Observable, of, Subject, throwError } from 'rxjs';
import { vi } from 'vitest';

import type { JobDetail, JobStatus } from '../../core/models/job';
import { JOB_POLL_INTERVAL_MS, pollJob } from './job-polling';
import { makeJob } from './job-test-data';

describe('pollJob', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
  });

  it('should start immediately and poll every two seconds', () => {
    const load = vi.fn(() => of(makeJob('QUEUED')));

    const subscription = pollJob(load).subscribe();

    try {
      vi.advanceTimersByTime(0);

      expect(load).toHaveBeenCalledTimes(1);

      vi.advanceTimersByTime(JOB_POLL_INTERVAL_MS - 1);

      expect(load).toHaveBeenCalledTimes(1);

      vi.advanceTimersByTime(1);

      expect(load).toHaveBeenCalledTimes(2);

      vi.advanceTimersByTime(JOB_POLL_INTERVAL_MS);

      expect(load).toHaveBeenCalledTimes(3);
    } finally {
      subscription.unsubscribe();
    }
  });

  it('should not overlap slow requests', () => {
    const first = new Subject<JobDetail>();
    const second = new Subject<JobDetail>();

    const load = vi.fn<() => typeof first>().mockReturnValueOnce(first).mockReturnValue(second);

    const subscription = pollJob(load).subscribe();

    try {
      vi.advanceTimersByTime(0);

      expect(load).toHaveBeenCalledTimes(1);

      vi.advanceTimersByTime(6_000);

      expect(load).toHaveBeenCalledTimes(1);

      first.next(makeJob('PROCESSING'));
      first.complete();

      vi.advanceTimersByTime(2_000);

      expect(load).toHaveBeenCalledTimes(2);
    } finally {
      subscription.unsubscribe();
      first.complete();
      second.complete();
    }
  });

  const terminalStatuses: JobStatus[] = ['SUCCEEDED', 'FAILED', 'REJECTED'];

  it.each(terminalStatuses)('should emit %s and then stop polling', (status) => {
    const received: JobStatus[] = [];

    const load = vi
      .fn<() => Observable<JobDetail>>()
      .mockReturnValueOnce(of(makeJob('PROCESSING')))
      .mockReturnValue(of(makeJob(status)));

    const complete = vi.fn();

    const subscription = pollJob(load).subscribe({
      next: (job) => received.push(job.status),
      complete,
    });

    try {
      vi.advanceTimersByTime(0);
      vi.advanceTimersByTime(2_000);
      vi.advanceTimersByTime(10_000);

      expect(received).toEqual(['PROCESSING', status]);
      expect(load).toHaveBeenCalledTimes(2);
      expect(complete).toHaveBeenCalledTimes(1);
      expect(subscription.closed).toBe(true);
    } finally {
      subscription.unsubscribe();
    }
  });

  it('should continue polling through an automatic retry', () => {
    const received: JobStatus[] = [];

    const load = vi
      .fn<() => Observable<JobDetail>>()
      .mockReturnValueOnce(of(makeJob('RETRYING')))
      .mockReturnValueOnce(of(makeJob('PROCESSING')))
      .mockReturnValue(of(makeJob('SUCCEEDED')));

    const subscription = pollJob(load).subscribe({
      next: (job) => received.push(job.status),
    });

    try {
      vi.advanceTimersByTime(4_000);

      expect(received).toEqual(['RETRYING', 'PROCESSING', 'SUCCEEDED']);

      expect(subscription.closed).toBe(true);
    } finally {
      subscription.unsubscribe();
    }
  });

  it('should stop after an HTTP error', () => {
    const failure = new Error('Temporary HTTP failure');

    const load = vi.fn(() => throwError(() => failure));
    const onError = vi.fn();

    const subscription = pollJob(load).subscribe({
      error: onError,
    });

    vi.advanceTimersByTime(0);
    vi.advanceTimersByTime(10_000);

    expect(onError).toHaveBeenCalledWith(failure);
    expect(load).toHaveBeenCalledTimes(1);
    expect(subscription.closed).toBe(true);
  });

  it('should unsubscribe from the pending request on cancellation', () => {
    const response = new Subject<JobDetail>();
    const load = vi.fn(() => response);

    const subscription = pollJob(load).subscribe();

    vi.advanceTimersByTime(0);

    expect(response.observed).toBe(true);

    subscription.unsubscribe();

    expect(response.observed).toBe(false);

    vi.advanceTimersByTime(10_000);

    expect(load).toHaveBeenCalledTimes(1);

    response.complete();
  });
});
