import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Router, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';

import { DocflowApi } from '../../core/api/docflow-api';
import { ApiError, toApiError } from '../../core/models/api-error';
import type { JobAccepted } from '../../core/models/job';
import { FileSizePipe } from '../../shared/pipes/file-size-pipe';
import {
  documentFileValidator,
  FILE_ACCEPT,
  getDocumentType,
  MAX_UPLOAD_SIZE_BYTES,
} from './file-validators';

type SubmissionState = 'idle' | 'accepted' | 'publication_unconfirmed' | 'outcome_unknown';

const UPLOAD_REJECTION_STATUSES = new Set([400, 413, 415, 422]);

@Component({
  selector: 'app-upload',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatProgressBarModule,
    RouterLink,
    FileSizePipe,
  ],
  templateUrl: './upload.html',
  styleUrl: './upload.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Upload {
  private readonly api = inject(DocflowApi);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly fileAccept = FILE_ACCEPT;
  protected readonly maxUploadSize = MAX_UPLOAD_SIZE_BYTES;

  protected readonly form = new FormGroup({
    file: new FormControl<File | null>(null, {
      validators: [Validators.required, documentFileValidator()],
    }),
  });

  protected readonly selectedFile = toSignal(this.form.controls.file.valueChanges, {
    initialValue: this.form.controls.file.value,
  });

  protected readonly documentType = computed(() => {
    const file = this.selectedFile();

    return file ? getDocumentType(file.name) : null;
  });

  protected readonly submitting = signal(false);
  protected readonly submissionState = signal<SubmissionState>('idle');
  protected readonly error = signal<ApiError | null>(null);
  protected readonly persistedJobId = signal<string | null>(null);
  protected readonly requestId = signal<string | null>(null);

  protected readonly locked = computed(
    () => this.submitting() || this.submissionState() !== 'idle',
  );

  protected selectFile(input: HTMLInputElement): void {
    if (this.locked()) {
      return;
    }

    const file = input.files?.item(0) ?? null;

    this.form.controls.file.setValue(file);
    this.form.controls.file.markAsTouched();

    this.error.set(null);
    this.requestId.set(null);

    input.value = '';
  }

  protected removeFile(): void {
    if (this.locked()) {
      return;
    }

    this.form.controls.file.reset();

    this.error.set(null);
    this.requestId.set(null);
  }

  protected submit(): void {
    if (this.locked()) {
      return;
    }

    this.form.markAllAsTouched();

    const file = this.form.controls.file.value;

    if (this.form.invalid || file === null) {
      return;
    }

    this.error.set(null);
    this.requestId.set(null);
    this.submitting.set(true);

    this.api
      .uploadDocument(file)
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.submitting.set(false)),
      )
      .subscribe({
        next: (response) => {
          this.handleAccepted(response.body, response.headers.get('X-Request-ID'));
        },
        error: (error: unknown) => {
          this.handleUploadError(toApiError(error));
        },
      });
  }

  protected republish(): void {
    const jobId = this.persistedJobId();

    if (
      this.submitting() ||
      this.submissionState() !== 'publication_unconfirmed' ||
      jobId === null
    ) {
      return;
    }

    this.submitting.set(true);
    this.error.set(null);

    this.api
      .republishJob(jobId)
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.submitting.set(false)),
      )
      .subscribe({
        next: (response) => {
          if (response.body?.job_id !== jobId) {
            this.error.set(
              new ApiError(
                response.status,
                'INVALID_PUBLICATION_RESPONSE',
                'Publication response could not be verified. View the existing job.',
                response.headers.get('X-Request-ID'),
                jobId,
              ),
            );

            return;
          }

          this.handleAccepted(response.body, response.headers.get('X-Request-ID'));
        },
        error: (error: unknown) => {
          const normalized = toApiError(error);

          this.error.set(normalized);
          this.requestId.set(normalized.requestId);
        },
      });
  }

  protected startAnotherUpload(): void {
    if (this.submitting()) {
      return;
    }

    this.submissionState.set('idle');
    this.persistedJobId.set(null);
    this.requestId.set(null);
    this.error.set(null);

    this.form.reset();
  }

  private handleAccepted(accepted: JobAccepted | null, requestId: string | null): void {
    this.requestId.set(requestId);

    if (typeof accepted?.job_id !== 'string' || accepted.job_id.length === 0) {
      this.submissionState.set('outcome_unknown');

      this.error.set(
        new ApiError(
          202,
          'INVALID_ACCEPTED_RESPONSE',
          'The document may have been accepted, but no job reference was returned.',
          requestId,
        ),
      );

      return;
    }

    this.persistedJobId.set(accepted.job_id);
    this.submissionState.set('accepted');
    this.error.set(null);

    void this.router.navigate(['/jobs', accepted.job_id]).catch(() => {
      this.error.set(
        new ApiError(
          0,
          'NAVIGATION_ERROR',
          'The job was accepted. Use the job link to continue.',
          requestId,
          accepted.job_id,
        ),
      );
    });
  }

  private handleUploadError(error: ApiError): void {
    this.error.set(error);
    this.requestId.set(error.requestId);

    if (error.code === 'JOB_PUBLICATION_UNCONFIRMED' && error.jobId !== null) {
      this.persistedJobId.set(error.jobId);
      this.submissionState.set('publication_unconfirmed');

      return;
    }

    if (!UPLOAD_REJECTION_STATUSES.has(error.status)) {
      this.submissionState.set('outcome_unknown');
    }
  }
}
