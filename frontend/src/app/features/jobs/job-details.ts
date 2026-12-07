import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { map } from 'rxjs';

@Component({
  selector: 'app-job-details',
  imports: [MatButtonModule, MatCardModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page-heading">
      <div>
        <h1>Job details</h1>
        <p>Inspect a persistent processing job.</p>
      </div>
      <a mat-stroked-button routerLink="/dashboard">Back to dashboard</a>
    </div>

    <mat-card appearance="outlined">
      <mat-card-header>
        <mat-card-title>Processing job</mat-card-title>
      </mat-card-header>
      <mat-card-content>
        <p class="identifier">{{ jobId() }}</p>
        <p>Processing status, results and retry actions will appear here.</p>
      </mat-card-content>
    </mat-card>
  `,
  styles: `
    .identifier {
      overflow-wrap: anywhere;
      font-family: monospace;
    }
  `,
})
export class JobDetails {
  private readonly route = inject(ActivatedRoute);

  protected readonly jobId = toSignal(
    this.route.paramMap.pipe(map((params) => params.get('jobId') ?? '')),
    {
      initialValue: '',
    },
  );
}
