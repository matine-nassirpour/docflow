import type { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    redirectTo: 'dashboard',
  },
  {
    path: 'dashboard',
    title: 'Dashboard | DocFlow',
    loadComponent: () =>
      import('./features/dashboard/dashboard').then((module) => module.Dashboard),
  },
  {
    path: 'upload',
    title: 'Upload document | DocFlow',
    loadComponent: () => import('./features/upload/upload').then((module) => module.Upload),
  },
  {
    path: 'jobs/:jobId',
    title: 'Job details | DocFlow',
    loadComponent: () => import('./features/jobs/job-details').then((module) => module.JobDetails),
  },
  {
    path: '**',
    redirectTo: 'dashboard',
  },
];
