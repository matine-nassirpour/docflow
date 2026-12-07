import { ChangeDetectionStrategy, Component, effect, inject, input, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';

import { DocflowApi } from '../../../core/api/docflow-api';
import { ApiError, toApiError } from '../../../core/models/api-error';
import type { ImageResult } from '../../../core/models/processing-result';

@Component({
  selector: 'app-image-result',
  imports: [MatButtonModule, MatProgressBarModule],
  templateUrl: './image-result.html',
  styleUrl: './image-result.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ImageResultView {
  private readonly api = inject(DocflowApi);

  readonly result = input.required<ImageResult>();
  readonly jobId = input.required<string>();
  readonly thumbnailAvailable = input.required<boolean>();

  private readonly refreshVersion = signal(0);

  protected readonly thumbnail = signal<string | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal<ApiError | null>(null);

  constructor() {
    effect((onCleanup) => {
      const jobId = this.jobId();
      const available = this.thumbnailAvailable();

      this.refreshVersion();

      this.thumbnail.set(null);
      this.error.set(null);
      this.loading.set(false);

      if (!available) {
        return;
      }

      this.loading.set(true);

      let objectUrl: string | null = null;

      const subscription = this.api.getThumbnail(jobId).subscribe({
        next: (blob) => {
          this.loading.set(false);

          if (blob.type !== 'image/png' || blob.size === 0) {
            this.error.set(
              new ApiError(
                200,
                'INVALID_THUMBNAIL',
                'The server returned an invalid image thumbnail.',
                null,
              ),
            );

            return;
          }

          try {
            objectUrl = URL.createObjectURL(blob);
            this.thumbnail.set(objectUrl);
          } catch {
            this.error.set(
              new ApiError(
                0,
                'THUMBNAIL_DISPLAY_ERROR',
                'The thumbnail could not be prepared for display.',
                null,
              ),
            );
          }
        },
        error: (error: unknown) => {
          this.loading.set(false);
          this.error.set(toApiError(error));
        },
      });

      onCleanup(() => {
        subscription.unsubscribe();

        if (objectUrl !== null) {
          URL.revokeObjectURL(objectUrl);
        }
      });
    });
  }

  protected reloadThumbnail(): void {
    if (!this.loading()) {
      this.refreshVersion.update((version) => version + 1);
    }
  }

  protected handleImageError(): void {
    this.error.set(
      new ApiError(200, 'THUMBNAIL_DISPLAY_ERROR', 'The thumbnail could not be displayed.', null),
    );

    this.thumbnail.set(null);
  }
}
