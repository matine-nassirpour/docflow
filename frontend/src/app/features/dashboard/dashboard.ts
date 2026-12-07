import { ChangeDetectionStrategy, Component } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-dashboard',
  imports: [MatButtonModule, MatCardModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page-heading">
      <div>
        <h1>Dashboard</h1>
        <p>Monitor and manage your document processing jobs.</p>
      </div>
      <a mat-flat-button routerLink="/upload">Upload document</a>
    </div>

    <mat-card appearance="outlined">
      <mat-card-header>
        <mat-card-title>Processing overview</mat-card-title>
      </mat-card-header>
      <mat-card-content>
        <p>Job statistics, filters and processing history will appear here.</p>
      </mat-card-content>
    </mat-card>
  `,
})
export class Dashboard {}
