import { exhaustMap, type Observable, takeWhile, timer } from 'rxjs';

import { isTerminalStatus, type JobDetail } from '../../core/models/job';

export const JOB_POLL_INTERVAL_MS = 2_000;

export function pollJob(
  load: () => Observable<JobDetail>,
  intervalMs = JOB_POLL_INTERVAL_MS,
): Observable<JobDetail> {
  return timer(0, intervalMs).pipe(
    exhaustMap(() => load()),
    takeWhile((job) => !isTerminalStatus(job.status), true),
  );
}
