export interface HealthResponse {
  status: 'ok';
}

export interface ReadinessResponse {
  status: 'ready' | 'not_ready';
  dependencies: Record<string, boolean>;
}

export function isReadinessResponse(value: unknown): value is ReadinessResponse {
  if (typeof value !== 'object' || value === null) {
    return false;
  }

  if (!('status' in value) || !('dependencies' in value)) {
    return false;
  }

  if (value.status !== 'ready' && value.status !== 'not_ready') {
    return false;
  }

  const dependencies = value.dependencies;

  return (
    typeof dependencies === 'object' &&
    dependencies !== null &&
    !Array.isArray(dependencies) &&
    Object.values(dependencies).every((item: unknown) => typeof item === 'boolean')
  );
}
