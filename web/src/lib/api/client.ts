import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

/**
 * Typed API client. Types are GENERATED from the FastAPI OpenAPI schema:
 * run `pnpm gen:api` after any backend contract change. Never hand-edit schema.d.ts.
 */
export const api = createClient<paths>({ baseUrl: "/", credentials: "include" });

export type Schemas = components["schemas"];
export type HearingDraft = Schemas["HearingDraft"];
export type Capabilities = Schemas["Capabilities"];
export type FieldStatus = Schemas["FieldStatus"];

/** The one mic (POST /api/understand, ARCHITECTURE §8.7). */
export type UnderstandResult = Schemas["UnderstandResult"];
export type UnderstandChoice = Schemas["UnderstandChoice"];
export type NewCaseDraft = Schemas["NewCaseDraft"];
export type PaymentDraft = Schemas["PaymentDraft"];
export type CaseEditDraft = Schemas["CaseEditDraft"];
export type CaseEditField = Schemas["CaseEditField"];
export type QuestionPlan = Schemas["QuestionPlan"];
export type Answer = Schemas["Answer"];
export type InputLanguage = Schemas["InputLanguage"];
