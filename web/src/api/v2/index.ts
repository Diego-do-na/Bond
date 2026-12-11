/**
 * Entry point of the v2 API for screens: `import { api } from "../api/v2"`.
 *
 * With `VITE_BOND_MOCK=1` it uses the fixture-backed mock (no backend needed);
 * otherwise the real HTTP + SSE client.
 */

import { createV2Client } from "./client";
import { createV2MockClient } from "./mock";
import type { BondV2Client } from "./types";

export const isMock: boolean = import.meta.env.VITE_BOND_MOCK === "1";

export const api: BondV2Client = isMock ? createV2MockClient() : createV2Client();

export { createV2Client, readSse } from "./client";
export { createV2MockClient, fixture, parseQuestion, periodLabel, shiftPeriod } from "./mock";
export type { AskContext, V2MockOptions } from "./mock";
export * from "./types";
