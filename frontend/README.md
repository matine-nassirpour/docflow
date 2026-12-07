# DocFlow Frontend

Responsive Angular single-page application for [DocFlow](../README.md), providing document upload, processing history, job tracking and specialized document results.

## Technology stack

- Angular 22 with standalone components and lazy-loaded routes
- TypeScript 6 with strict compiler and template checking
- Angular Material and CDK 22, SCSS and a local SVG brand asset
- Angular Signals, RxJS, typed Reactive Forms and HttpClient
- Vitest and jsdom through the Angular unit-test builder
- ESLint, Angular ESLint, Stylelint, Prettier, Husky and lint-staged
- Node.js `^24.18` and pnpm `12.26.0`

Exact dependency resolutions are maintained in `pnpm-lock.yaml`.

## User interface

| Route          | Feature                                                                                        |
| -------------- | ---------------------------------------------------------------------------------------------- |
| `/dashboard`   | Global job statistics, processing history, server-side pagination, filename search and filters |
| `/upload`      | Single-file selection, validation, multipart submission and publication recovery               |
| `/jobs/:jobId` | Live job status, document metadata, lifecycle timestamps, results and recovery actions         |

The root route and unknown routes redirect to the dashboard. The responsive application shell includes navigation and a readiness indicator that can be refreshed manually.

## Application structure

```text
src/app/
├── core/
│   ├── api/             # Typed DocflowApi HTTP service
│   ├── interceptors/    # HTTP error normalization
│   ├── models/          # API contracts and discriminated results
│   └── services/        # System readiness state
├── features/
│   ├── dashboard/       # Statistics, history and filtering
│   ├── upload/          # Typed form, validators and submission state
│   └── jobs/            # Job details, polling and document result views
├── layout/shell/        # Responsive application shell
├── shared/
│   ├── components/      # Reusable job status presentation
│   └── pipes/           # Binary file size formatting
├── app.config.ts        # Dependency providers
└── app.routes.ts        # Lazy-loaded feature routes
```

The application uses a feature-oriented structure with local state rather than a global state-management framework. Standalone components declare their own dependencies and use `OnPush` change detection.

## Reactive state and HTTP integration

```mermaid
flowchart LR
    UI[Feature components] --> API[DocflowApi]
    API --> HTTP[HttpClient]
    HTTP --> Interceptor[API error interceptor]
    Interceptor --> Proxy[Angular dev proxy]
    Proxy --> FastAPI[FastAPI]
    FastAPI --> State[RxJS and local Signals]
    State --> UI
```

`DocflowApi` centralizes document submission, job listing, statistics, job details, retry, republication, thumbnail retrieval and health requests. API models preserve the backend JSON field names, nullable values and discriminated document result types. HttpClient typing describes the expected contract; it is not a general runtime schema validator.

The functional error interceptor converts API failures into `ApiError` objects containing the HTTP status, business error code, message, request ID and optional persisted job ID. Readiness responses retain their separate HTTP contract. Mutating requests are not retried automatically.

### Dashboard

Statistics and job history have independent loading and error states. The table consumes server-paginated data rather than applying a second client-side pagination layer. Search waits 300 ms after the last input, and `switchMap` cancels obsolete request subscriptions immediately. Filter changes reset the page index; statistics remain global. Refresh is manual.

### Document upload

The form uses `FormControl<File | null>` with custom filename, extension, size and empty-file validators. The browser sends the selected `File` through `FormData`, allowing it to generate the multipart boundary.

The default size limit is 10 MiB, matching the backend's default configuration. Client validation improves usability; binary validation and security enforcement remain server responsibilities.

Submission state prevents overlapping uploads within the current form. HTTP 202 triggers navigation to the accepted job. If publication is uncertain and a persisted job ID is available, the UI offers to inspect or republish that job without uploading the file again. Ambiguous network failures prompt the user to check history before starting another upload.

### Job tracking and results

Job details poll the API every two seconds. `exhaustMap` prevents overlapping reads, `switchMap` replaces the tracking session when the route changes or refresh is requested, and inclusive `takeWhile` emits the final terminal result before stopping. Tracking stops after a read error and can be restarted manually. Subscriptions are cleaned up when the component is destroyed.

| Result | Presentation                                                                         |
| ------ | ------------------------------------------------------------------------------------ |
| Excel  | Worksheet count and Material table of row/column statistics                          |
| PDF    | Page count, metadata and bounded extracted text displayed through safe interpolation |
| Image  | Original dimensions, format, color mode and binary PNG thumbnail                     |

Image thumbnails are fetched as `Blob` objects through the API. Angular effects manage their Object URLs, cancel obsolete requests and revoke URLs during reload or destruction. Internal storage keys are not used to construct browser resource paths.

Failed jobs expose a manual retry action and a link to the returned child. Queued jobs expose an explicit republication action. Parent links are available from the persisted job metadata.

## Run locally

Start the backend stack first using the [root quick start](../README.md#quick-start).

From the repository root:

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend start
```

Open <http://localhost:4200>.

The Angular development proxy forwards `/api/**` and `/health/**` to `http://127.0.0.1:8000`. API requests use relative URLs so the browser does not need a separate backend origin. Restart the dev server after changing the proxy configuration.

## Development and quality commands

Run these commands from `frontend/`:

| Command                 | Purpose                                                    |
| ----------------------- | ---------------------------------------------------------- |
| `pnpm start`            | Start the Angular development server                       |
| `pnpm run build`        | Create the optimized frontend build                        |
| `pnpm run watch`        | Watch development build                                    |
| `pnpm run test`         | Run unit tests in watch mode                               |
| `pnpm run test:ci`      | Run the complete unit-test suite once                      |
| `pnpm run lint`         | ESLint and Angular ESLint                                  |
| `pnpm run stylelint`    | SCSS linting                                               |
| `pnpm run format:check` | Check Prettier formatting                                  |
| `pnpm run typecheck`    | Strict application and template compilation check          |
| `pnpm run check`        | Combined lint, style, format and application typing checks |

The test suite can also be explicitly type-checked with:

```bash
pnpm exec ngc --noEmit -p tsconfig.spec.json
```

### Tests

Vitest tests cover typed HTTP requests, multipart payloads, error normalization, readiness signals, routing, file validation, binary size formatting, dashboard filtering and cancellation, upload recovery, job polling, result presentation and Object URL cleanup.

HTTP tests use `HttpTestingController` to simulate backend responses. Timer-based tests use Vitest fake timers. These frontend tests do not require a live Docker stack.

Run an individual test file using:

```bash
pnpm exec ng test --watch=false --include="src/app/features/jobs/job-polling.spec.ts"
```

### Git hooks

The package's `prepare` script initializes repository-wide Husky hooks. Pre-commit coordinates Python pre-commit checks and frontend lint-staged; pre-push runs backend checks, frontend checks, Vitest and the Angular build. The complete pre-push workflow requires the backend integration infrastructure described in the [backend documentation](../backend/README.md#testing-and-quality).

## Scope and trade-offs

The current application is a client-rendered SPA served locally by Angular CLI. It does not include SSR, NgRx, WebSockets, a containerized frontend or a Playwright browser suite. The dashboard uses manual refresh and job details use polling rather than a persistent real-time connection. Polling observes snapshots and may miss short-lived intermediate states.

Upload locking is local to the form instance. Leaving a page can cancel the browser subscription without undoing a server-side mutation. The backend remains authoritative for validation, job state and retry eligibility.

The application is intended for local demonstration with synthetic data; there is no authentication or production deployment configuration.
