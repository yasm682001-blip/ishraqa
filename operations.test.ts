import assert from "node:assert/strict";
import test from "node:test";
import { attendanceRate, pointsForAttendance, sortSyncOperations } from "./operations.ts";
import { onlyOwned } from "./ownership.ts";

test("offline activity rules", async (t) => {
  await t.test("orders the batch chronologically across timezone offsets", () => {
    const sorted = sortSyncOperations([
      { entity: "attendance", operation_id: "b", occurred_at: "2026-03-01T10:00:00+02:00", payload: {} },
      { entity: "session", operation_id: "a", occurred_at: "2026-03-01T08:30:00Z", payload: {} }
    ]);

    assert.deepEqual(sorted.map((operation) => operation.operation_id), ["b", "a"]);
  });

  await t.test("awards attendance points by status without rewarding absences", () => {
    assert.equal(pointsForAttendance("present"), 2);
    assert.equal(pointsForAttendance("late"), 1);
    assert.equal(pointsForAttendance("excused"), 0);
    assert.equal(pointsForAttendance("absent"), 0);
  });

  await t.test("reports the attendance threshold using attended and late records", () => {
    assert.equal(attendanceRate(["present", "late", "absent", "excused", "absent"]), 40);
    assert.equal(attendanceRate([]), null);
  });

  await t.test("keeps cached records isolated to the signed-in account", () => {
    const records = [
      { id: "mine", cache_owner_id: "user-1" },
      { id: "other", cache_owner_id: "user-2" },
      { id: "legacy" }
    ];
    assert.deepEqual(onlyOwned(records, "user-1"), [records[0]]);
    assert.deepEqual(onlyOwned(records, null), []);
  });
});
