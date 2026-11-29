export type SyncEntity = "session" | "attendance" | "evaluation" | "points" | "zad_completion";

export interface SyncOperation {
  entity: SyncEntity;
  operation_id: string;
  occurred_at: string;
  payload: Record<string, unknown>;
}

export function sortSyncOperations(operations: SyncOperation[]): SyncOperation[] {
  return [...operations].sort((left, right) => {
    const timeDifference = Date.parse(left.occurred_at) - Date.parse(right.occurred_at);
    return timeDifference || left.operation_id.localeCompare(right.operation_id);
  });
}

export function pointsForAttendance(status: string): number {
  if (status === "present") return 2;
  if (status === "late") return 1;
  return 0;
}

export function attendanceRate(statuses: string[]): number | null {
  if (!statuses.length) return null;
  return 100 * statuses.filter((status) => status === "present" || status === "late").length / statuses.length;
}
