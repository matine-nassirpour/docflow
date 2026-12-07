import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import type { JobStatus as ProcessingStatus } from '../../../core/models/job';

const STATUS_LABELS: Record<ProcessingStatus, string> = {
  QUEUED: 'Queued',
  PROCESSING: 'Processing',
  RETRYING: 'Retrying',
  SUCCEEDED: 'Succeeded',
  FAILED: 'Failed',
  REJECTED: 'Rejected',
};

@Component({
  selector: 'app-job-status',
  templateUrl: './job-status.html',
  styleUrl: './job-status.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class JobStatus {
  readonly status = input.required<ProcessingStatus>();

  protected readonly label = computed(() => STATUS_LABELS[this.status()]);
}
