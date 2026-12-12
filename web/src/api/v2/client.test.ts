import { describe, expect, it, vi } from "vitest";
import { createV2Client } from "./client";

describe("createV2Client", () => {
  it("sends the proposal suppression choice in the dismiss request body", async () => {
    const fetchFn = vi.fn<typeof fetch>().mockImplementation(
      async () =>
        new Response(JSON.stringify({ proposal_id: "pr-1", status: "dismissed", result: {} }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
    );
    const client = createV2Client({ baseUrl: "/api", fetchFn });

    await client.dismissProposal("pr-1", true);
    await client.dismissProposal("pr-2");

    expect(fetchFn.mock.calls.map(([url, init]) => [url, JSON.parse(init?.body as string)])).toEqual([
      ["/api/v2/proposals/pr-1/dismiss", { suppress: true }],
      ["/api/v2/proposals/pr-2/dismiss", { suppress: false }],
    ]);
  });
});
