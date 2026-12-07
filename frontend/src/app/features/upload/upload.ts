import { ChangeDetectionStrategy, Component } from '@angular/core';
import { MatCardModule } from '@angular/material/card';

@Component({
  selector: 'app-upload',
  imports: [MatCardModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page-heading">
      <div>
        <h1>Upload document</h1>
        <p>Submit a document for asynchronous processing.</p>
      </div>
    </div>

    <mat-card appearance="outlined">
      <mat-card-header>
        <mat-card-title>Supported documents</mat-card-title>
      </mat-card-header>
      <mat-card-content>
        <p>Excel (.xlsx), PDF (.pdf), PNG (.png) and JPEG (.jpg, .jpeg).</p>
        <p>The document upload form will be available in the next development stage.</p>
      </mat-card-content>
    </mat-card>
  `,
})
export class Upload {}
