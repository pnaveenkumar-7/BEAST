import { describe, expect, it } from "vitest";
import { createApiError, mapBackendErrorCode } from "../src";

describe("backend error-code mapping", () => {
  it("reads details.code through FastAPI-style wrappers", () => {
    expect(
      mapBackendErrorCode({
        detail: { details: { code: "APPROVAL_FLAG_MISMATCH" } },
      }),
    ).toBe("APPROVAL_FLAG_MISMATCH");
    expect(
      mapBackendErrorCode({
        error: { detail: { details: { code: "DELETE_PREVIEW_REQUIRED" } } },
      }),
    ).toBe("DELETE_PREVIEW_REQUIRED");
    expect(mapBackendErrorCode({ detail: "plain message" })).toBeUndefined();
  });

  it("uses safe mapped messages and keeps the machine code", () => {
    const approval = createApiError(
      422,
      JSON.stringify({
        detail: {
          details: { code: "APPROVAL_FLAG_MISMATCH", token: "should-not-leak" },
        },
      }),
    );
    expect(approval.code).toBe("APPROVAL_FLAG_MISMATCH");
    expect(approval.message).toMatch(/requires approval/);
    expect(approval.message).not.toContain("should-not-leak");

    const deleteError = createApiError(
      409,
      JSON.stringify({ details: { code: "DELETE_PREVIEW_REQUIRED" } }),
    );
    expect(deleteError.code).toBe("DELETE_PREVIEW_REQUIRED");
    expect(deleteError.message).toMatch(/Preview the delete operation/);
  });
});
