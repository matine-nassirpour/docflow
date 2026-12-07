import { HttpErrorResponse } from '@angular/common/http';
import { computed, DestroyRef, inject, Injectable, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize } from 'rxjs';

import { DocflowApi } from '../api/docflow-api';
import { isReadinessResponse, type ReadinessResponse } from '../models/health';

export type SystemHealthStatus = 'unknown' | 'ready' | 'not_ready' | 'unavailable';

@Injectable({
  providedIn: 'root',
})
export class SystemHealth {
  private readonly api = inject(DocflowApi);
  private readonly destroyRef = inject(DestroyRef);

  private readonly statusState = signal<SystemHealthStatus>('unknown');
  private readonly reportState = signal<ReadinessResponse | null>(null);
  private readonly loadingState = signal(false);

  readonly status = this.statusState.asReadonly();
  readonly report = this.reportState.asReadonly();
  readonly loading = this.loadingState.asReadonly();

  readonly label = computed(() => {
    if (this.loading()) {
      return 'Checking system';
    }

    switch (this.status()) {
      case 'ready':
        return 'System ready';

      case 'not_ready':
        return 'System degraded';

      case 'unavailable':
        return 'Backend unavailable';

      case 'unknown':
        return 'System not checked';
    }
  });

  refresh(): void {
    if (this.loading()) {
      return;
    }

    this.loadingState.set(true);

    this.api
      .getReadiness()
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.loadingState.set(false)),
      )
      .subscribe({
        next: (report) => {
          if (isReadinessResponse(report)) {
            this.applyReport(report);
          } else {
            this.markUnavailable();
          }
        },
        error: (error: unknown) => {
          if (
            error instanceof HttpErrorResponse &&
            error.status === 503 &&
            isReadinessResponse(error.error)
          ) {
            this.applyReport(error.error);
          } else {
            this.markUnavailable();
          }
        },
      });
  }

  private applyReport(report: ReadinessResponse): void {
    this.reportState.set(report);
    this.statusState.set(report.status);
  }

  private markUnavailable(): void {
    this.reportState.set(null);
    this.statusState.set('unavailable');
  }
}
