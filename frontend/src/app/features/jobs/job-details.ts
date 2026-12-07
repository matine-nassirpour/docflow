import { DatePipe, DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { ActivatedRoute, RouterLink } from '@angular/router';
import {
  catchError,
  distinctUntilChanged,
  EMPTY,
  filter,
  finalize,
  map,
  type Observable,
  startWith,
  Subject,
  switchMap,
  takeUntil,
} from 'rxjs';

import { DocflowApi } from '../../core/api/docflow-api';
import { ApiError, toApiError } from '../../core/models/api-error';
import { isTerminalStatus, type JobDetail } from '../../core/models/job';
import { JobStatus } from '../../shared/components/job-status/job-status';
import { FileSizePipe } from '../../shared/pipes/file-size-pipe';
import { pollJob } from './job-polling';
import { ExcelResultView } from './results/excel-result';
import { ImageResultView } from './results/image-result';
import { PdfResultView } from './results/pdf-result';

type JobAction = 'retry' | 'republish';

@Component({
  selector: 'app-job-details',
  imports: [
    DatePipe,
    DecimalPipe,
    MatButtonModule,
    MatCardModule,
    MatProgressBarModule,
    RouterLink,
    JobStatus,
    FileSizePipe,
    ExcelResultView,
    PdfResultView,
    ImageResultView,
  ],
  templateUrl: './job-details.html',
  styleUrl: './job-details.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class JobDetails {
  private readonly api = inject(DocflowApi);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);

  private readonly refreshRequests = new Subject<void>();

  private readonly routeJobIds = this.route.paramMap.pipe(
    map((params) => params.get('jobId') ?? ''),
    distinctUntilChanged(),
  );

  protected readonly jobId = signal('');
  protected readonly job = signal<JobDetail | null>(null);

  protected readonly checking = signal(false);
  protected readonly polling = signal(false);
  protected readonly loadError = signal<ApiError | null>(null);

  protected readonly action = signal<JobAction | null>(null);
  protected readonly actionError = signal<ApiError | null>(null);
  protected readonly actionMessage = signal<string | null>(null);
  protected readonly childJobId = signal<string | null>(null);

  protected readonly canRetry = computed(
    () =>
      this.job()?.status === 'FAILED' &&
      this.loadError() === null &&
      this.action() === null &&
      this.childJobId() === null,
  );

  protected readonly canRepublish = computed(
    () => this.job()?.status === 'QUEUED' && this.loadError() === null && this.action() === null,
  );

  protected readonly lifecycleMessage = computed(() => {
    switch (this.job()?.status) {
      case 'QUEUED':
        return 'Waiting for an available worker.';

      case 'PROCESSING':
        return 'A worker is processing the document.';

      case 'RETRYING':
        return 'A temporary failure occurred. An automatic retry is scheduled.';

      case 'SUCCEEDED':
        return 'Document processing completed successfully.';

      case 'FAILED':
        return 'Document processing failed. A manual retry is available.';

      case 'REJECTED':
        return 'The document was rejected by the processing rules.';

      default:
        return 'Waiting for job information.';
    }
  });

  constructor() {
    this.connectTracking();
  }

  protected refresh(): void {
    if (!this.jobId() || this.checking() || this.action() !== null) {
      return;
    }

    this.refreshRequests.next();
  }

  protected retry(): void {
    if (this.canRetry()) {
      this.runAction('retry');
    }
  }

  protected republish(): void {
    if (this.canRepublish()) {
      this.runAction('republish');
    }
  }

  private connectTracking(): void {
    this.routeJobIds
      .pipe(
        switchMap((jobId) => {
          this.resetForJob(jobId);

          if (!jobId) {
            return EMPTY;
          }

          return this.refreshRequests.pipe(
            startWith(undefined),
            switchMap(() => this.trackJob(jobId)),
          );
        }),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((job) => {
        this.job.set(job);

        if (isTerminalStatus(job.status)) {
          this.polling.set(false);
        }
      });
  }

  private trackJob(jobId: string): Observable<JobDetail> {
    this.polling.set(true);
    this.loadError.set(null);

    return pollJob(() => {
      this.checking.set(true);

      return this.api.getJob(jobId).pipe(finalize(() => this.checking.set(false)));
    }).pipe(
      catchError((error: unknown) => {
        this.loadError.set(toApiError(error));
        this.polling.set(false);

        return EMPTY;
      }),
    );
  }

  private resetForJob(jobId: string): void {
    this.jobId.set(jobId);
    this.job.set(null);
    this.checking.set(false);
    this.polling.set(false);
    this.loadError.set(null);

    this.action.set(null);
    this.actionError.set(null);
    this.actionMessage.set(null);
    this.childJobId.set(null);
  }

  private runAction(action: JobAction): void {
    const jobId = this.jobId();

    if (!jobId || this.action() !== null) {
      return;
    }

    this.action.set(action);
    this.actionError.set(null);
    this.actionMessage.set(null);

    const request = action === 'retry' ? this.api.retryJob(jobId) : this.api.republishJob(jobId);

    request
      .pipe(
        takeUntil(this.routeJobIds.pipe(filter((currentJobId) => currentJobId !== jobId))),
        takeUntilDestroyed(this.destroyRef),
        finalize(() => {
          if (this.jobId() === jobId) {
            this.action.set(null);
          }
        }),
      )
      .subscribe({
        next: (response) => {
          const acceptedId = response.body?.job_id;

          if (
            typeof acceptedId !== 'string' ||
            acceptedId.length === 0 ||
            (action === 'retry' && acceptedId === jobId) ||
            (action === 'republish' && acceptedId !== jobId)
          ) {
            this.actionError.set(
              new ApiError(
                response.status,
                'INVALID_ACTION_RESPONSE',
                'The operation may have succeeded. Refresh the job before continuing.',
                response.headers.get('X-Request-ID'),
              ),
            );

            this.refreshRequests.next();

            return;
          }

          if (action === 'retry') {
            this.childJobId.set(acceptedId);
            this.actionMessage.set('Retry job is available.');
          } else {
            this.actionMessage.set('Job publication accepted.');
            this.refreshRequests.next();
          }
        },
        error: (error: unknown) => {
          this.handleActionError(action, jobId, toApiError(error));
        },
      });
  }

  private handleActionError(action: JobAction, jobId: string, error: ApiError): void {
    this.actionError.set(error);

    if (
      action === 'retry' &&
      error.code === 'JOB_PUBLICATION_UNCONFIRMED' &&
      error.jobId &&
      error.jobId !== jobId
    ) {
      this.childJobId.set(error.jobId);
      this.actionMessage.set('The retry job exists, but its publication could not be confirmed.');
    }

    if (error.status === 409 || action === 'republish') {
      this.refreshRequests.next();
    }
  }
}
