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
import { FormControl, FormGroup, ReactiveFormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatPaginatorModule, type PageEvent } from '@angular/material/paginator';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { MatTableModule } from '@angular/material/table';
import { RouterLink } from '@angular/router';
import { catchError, map, of, Subject, switchMap, timer } from 'rxjs';

import { DocflowApi } from '../../core/api/docflow-api';
import { type ApiError, toApiError } from '../../core/models/api-error';
import {
  DEFAULT_PAGE_SIZE,
  DOCUMENT_TYPES,
  JOB_STATUSES,
  MAX_SEARCH_LENGTH,
  type DocumentType,
  type JobFilters,
  type JobPage,
  type JobStats,
  type JobStatus as ProcessingStatus,
} from '../../core/models/job';
import { JobStatus } from '../../shared/components/job-status/job-status';
import { FileSizePipe } from '../../shared/pipes/file-size-pipe';

const SEARCH_DEBOUNCE_MS = 300;

interface HistoryRequest {
  filters: JobFilters;
  delayMs: number;
}

type HistoryResult = { kind: 'success'; page: JobPage } | { kind: 'error'; error: ApiError };

type StatisticsResult = { kind: 'success'; stats: JobStats } | { kind: 'error'; error: ApiError };

@Component({
  selector: 'app-dashboard',
  imports: [
    DatePipe,
    DecimalPipe,
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatPaginatorModule,
    MatProgressBarModule,
    MatSelectModule,
    MatTableModule,
    RouterLink,
    JobStatus,
    FileSizePipe,
  ],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Dashboard {
  private readonly api = inject(DocflowApi);
  private readonly destroyRef = inject(DestroyRef);

  private readonly historyRequests = new Subject<HistoryRequest>();
  private readonly statisticsRequests = new Subject<void>();

  protected readonly documentTypes = DOCUMENT_TYPES;
  protected readonly jobStatuses = JOB_STATUSES;
  protected readonly maxSearchLength = MAX_SEARCH_LENGTH;
  protected readonly pageSizeOptions = [10, 20, 50, 100];

  protected readonly displayedColumns = [
    'document',
    'type',
    'size',
    'status',
    'worker',
    'duration',
    'created',
    'actions',
  ];

  protected readonly filters = new FormGroup({
    search: new FormControl('', { nonNullable: true }),
    status: new FormControl<ProcessingStatus | ''>('', {
      nonNullable: true,
    }),
    documentType: new FormControl<DocumentType | ''>('', {
      nonNullable: true,
    }),
  });

  protected readonly pageIndex = signal(0);
  protected readonly pageSize = signal(DEFAULT_PAGE_SIZE);

  protected readonly history = signal<JobPage | null>(null);
  protected readonly historyLoading = signal(false);
  protected readonly historyError = signal<ApiError | null>(null);

  protected readonly stats = signal<JobStats | null>(null);
  protected readonly statsLoading = signal(false);
  protected readonly statsError = signal<ApiError | null>(null);

  protected readonly jobs = computed(() => this.history()?.items ?? []);
  protected readonly total = computed(() => this.history()?.total ?? 0);

  protected readonly activeJobs = computed(() => {
    const stats = this.stats();

    return stats ? stats.queued + stats.processing + stats.retrying : 0;
  });

  constructor() {
    this.connectHistory();
    this.connectStatistics();
    this.connectFilters();

    this.refresh();
  }

  protected refresh(): void {
    this.refreshStatistics();
    this.requestHistory();
  }

  protected refreshStatistics(): void {
    this.statsLoading.set(true);
    this.statsError.set(null);

    this.statisticsRequests.next();
  }

  protected refreshHistory(): void {
    this.requestHistory();
  }

  protected changePage(event: PageEvent): void {
    const sizeChanged = event.pageSize !== this.pageSize();

    this.pageIndex.set(sizeChanged ? 0 : event.pageIndex);
    this.pageSize.set(event.pageSize);

    this.requestHistory();
  }

  protected clearFilters(): void {
    this.filters.reset(
      {
        search: '',
        status: '',
        documentType: '',
      },
      { emitEvent: false },
    );

    this.pageIndex.set(0);

    this.requestHistory();
  }

  private connectFilters(): void {
    this.filters.controls.search.valueChanges
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => {
        this.pageIndex.set(0);
        this.requestHistory(SEARCH_DEBOUNCE_MS);
      });

    this.filters.controls.status.valueChanges
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => {
        this.pageIndex.set(0);
        this.requestHistory();
      });

    this.filters.controls.documentType.valueChanges
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => {
        this.pageIndex.set(0);
        this.requestHistory();
      });
  }

  private connectHistory(): void {
    this.historyRequests
      .pipe(
        switchMap(({ filters, delayMs }) =>
          (delayMs > 0 ? timer(delayMs) : of(0)).pipe(
            switchMap(() => this.api.listJobs(filters)),
            map((page): HistoryResult => ({
              kind: 'success',
              page,
            })),
            catchError((error: unknown) =>
              of<HistoryResult>({
                kind: 'error',
                error: toApiError(error),
              }),
            ),
          ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((result) => {
        if (result.kind === 'success') {
          this.history.set(result.page);
        } else {
          this.history.set(null);
          this.historyError.set(result.error);
        }

        this.historyLoading.set(false);
      });
  }

  private connectStatistics(): void {
    this.statisticsRequests
      .pipe(
        switchMap(() =>
          this.api.getStats().pipe(
            map((stats): StatisticsResult => ({
              kind: 'success',
              stats,
            })),
            catchError((error: unknown) =>
              of<StatisticsResult>({
                kind: 'error',
                error: toApiError(error),
              }),
            ),
          ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((result) => {
        if (result.kind === 'success') {
          this.stats.set(result.stats);
        } else {
          this.stats.set(null);
          this.statsError.set(result.error);
        }

        this.statsLoading.set(false);
      });
  }

  private requestHistory(delayMs = 0): void {
    const values = this.filters.getRawValue();

    const filters: JobFilters = {
      page: this.pageIndex() + 1,
      page_size: this.pageSize(),
    };

    const search = values.search.trim();

    if (search) {
      filters.search = search;
    }

    if (values.status) {
      filters.status = values.status;
    }

    if (values.documentType) {
      filters.document_type = values.documentType;
    }

    this.historyLoading.set(true);
    this.historyError.set(null);

    this.historyRequests.next({
      filters,
      delayMs,
    });
  }
}
