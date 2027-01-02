// CriptEnv Base API Client
// Typed fetch wrapper for the FastAPI backend

import { API_BASE_URL } from "./base-url";
import { API_STALE_TIME_MS, apiCacheKey, queryClient } from "./query-client";

// Use relative URL in development if no public API URL is configured.
const BASE_URL = API_BASE_URL;

// Superseded-response guard: a GET that resolves after a mutation must not
// repopulate the cache with stale data. React Query remains the store; this
// counter only decides whether a response is still allowed to be written.
let cacheGeneration = 0;
const inflightGets = new Map<string, Promise<unknown>>();

// Server-state caching lives in React Query (see query-client.ts). These
// helpers keep the existing call sites working while removing the bespoke
// 15s TTL map that duplicated — and drifted from — React Query
// (audit P0-1/P1-3, Sprint 2 2026-10).

// ─── Error Class ───────────────────────────────────────────────────────────────

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(message: string, status: number, body: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

/** The API's text for an error. `detail` is a string, an object with a `message`, or a list (validation). */
function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  const text = typeof detail === "object" ? (detail as { message?: unknown } | null)?.message : detail;
  return typeof text === "string" && text ? text : `Request failed: ${status}`;
}

/** A create passed a plan limit: the server answers 402 for that and nothing else. */
export function isPlanLimitError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 402;
}

/** Carries the 2FA code that confirms a deletion for accounts with 2FA on. */
export const TWO_FACTOR_HEADER = "X-2FA-Code";

const TWO_FACTOR_REFUSALS = {
  TWO_FACTOR_REQUIRED: "required",
  TWO_FACTOR_INVALID: "invalid",
  TWO_FACTOR_LOCKED: "locked",
} as const;

export type TwoFactorRefusal = (typeof TWO_FACTOR_REFUSALS)[keyof typeof TWO_FACTOR_REFUSALS];

/** Why the API refused a deletion over its 2FA code, or null for any other error. */
export function twoFactorRefusal(error: unknown): TwoFactorRefusal | null {
  if (!(error instanceof ApiError)) return null;
  const code = (error.body as { detail?: { code?: string } } | null)?.detail?.code;
  return TWO_FACTOR_REFUSALS[code as keyof typeof TWO_FACTOR_REFUSALS] ?? null;
}

/** The account password sent with a request was missing or wrong. */
export function passwordRefused(error: unknown): boolean {
  return error instanceof ApiError
    && (error.body as { detail?: { code?: string } } | null)?.detail?.code === "PASSWORD_INCORRECT";
}

/** The projects with other members that stop an account from being deleted, or [] for any other error. */
export function projectsBlockingDeletion(error: unknown): { id: string; name: string }[] {
  if (!(error instanceof ApiError)) return [];
  const detail = (error.body as { detail?: { code?: string; projects?: { id: string; name: string }[] } } | null)?.detail;
  return detail?.code === "ACCOUNT_OWNS_SHARED_PROJECTS" ? (detail.projects ?? []) : [];
}

export const twoFactorHeaders = (code?: string) => (code ? { [TWO_FACTOR_HEADER]: code } : undefined);

// ─── Types ─────────────────────────────────────────────────────────────────────

export interface User {
  id: string;
  email: string;
  name: string;
  kdf_salt: string;
  avatar_url: string | null;
  created_at: string;
  email_verified?: boolean;
  two_factor_enabled?: boolean;
  /** False for an account that only signs in with Google, GitHub or Discord. */
  has_password?: boolean;
}

export interface AuthResponse {
  user: User;
  session: SessionResponse;
}

export interface TwoFactorRequiredResponse {
  requires_two_factor: true;
  expires_at: string;
}

export type SigninResponse = AuthResponse | TwoFactorRequiredResponse;

export interface MessageResponse {
  message: string;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  slug?: string;
  description: string | null;
  vault_config?: ProjectVaultConfig | null;
  current_user_role?: "owner" | "admin" | "developer" | "viewer" | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectVaultConfig {
  version: number;
  kdf: string;
  iterations: number;
  salt: string;
  proof_salt: string;
  verifier_iv: string;
  verifier_ciphertext: string;
  verifier_auth_tag: string;
}

export interface ProjectListResponse {
  projects: Project[];
  total: number;
}

export interface Environment {
  id: string;
  project_id: string;
  name: string;
  display_name: string | null;
  is_default?: boolean;
  /** Only the project's owner and admins reach it; nobody else even sees it listed. */
  restricted?: boolean;
  secrets_count?: number;
  secrets_version?: number;
  /** Set on a child environment: it stores only its overrides and reads the rest from this parent. */
  parent_id?: string | null;
  /** Ephemeral child: deleted automatically at this moment. */
  expires_at?: string | null;
  /** Inherited keys this child hides (its parent keeps them). */
  unset_keys?: string[];
  created_at: string;
  updated_at: string;
}

export interface EnvironmentListResponse {
  environments: Environment[];
  total?: number;
}

/** How a variable reaches providers that tell readable config from write-only secrets (Vercel). */
export type SecretKind = "config" | "secret";

export interface VaultBlob {
  id: string;
  project_id: string;
  environment_id: string;
  key_id: string;
  iv: string;
  ciphertext: string;
  auth_tag: string;
  version: number;
  checksum: string;
  /** null: never chosen (variable from before kinds existed); shown as config, synced without a kind. */
  kind: SecretKind | null;
  created_at: string;
  updated_at: string | null;
}

export interface VaultBlobPush {
  key_id: string;
  iv: string;
  ciphertext: string;
  auth_tag: string;
  checksum: string;
  version: number;
  /** Omitted: the server keeps the kind this key already had (config when new). */
  kind?: SecretKind;
}

export interface VaultPushRequest {
  blobs: VaultBlobPush[];
  vault_proof?: string;
  expected_version?: number;
  /** Child environments only: the inherited keys to hide. Omitted keeps the current ones. */
  unset_keys?: string[];
}

export interface VaultPullResponse {
  /** The environment's own blobs (a child's overrides only). */
  blobs: VaultBlob[];
  version: number;
  unset_keys?: string[];
}

export interface VaultResolvedBlob extends VaultBlob {
  /** `environment_id` is the environment holding the blob: decrypt with that environment's key. */
  source_environment_name: string;
  origin: "local" | "inherited";
}

export interface VaultResolvedResponse {
  blobs: VaultResolvedBlob[];
  version: number;
  environment_id: string;
  environment_name: string;
  unset_keys: string[];
  chain: { id: string; name: string }[];
}

export type VaultAccessAction =
  | "secret.revealed"
  | "secret.copied"
  | "vault.unlocked"
  | "vault.locked"
  | "vault.unlock_failed"
  | "vault.exported";

export interface VaultVersionResponse {
  version: number;
  blob_count: number;
}

export interface Member {
  id: string;
  project_id: string;
  user_id: string;
  role: string;
  created_at: string;
  name?: string;
  email?: string;
  avatar_url?: string | null;
}

export interface MemberListResponse {
  members: Member[];
}

export interface Invite {
  id: string;
  project_id: string;
  email: string;
  role: string;
  invited_by?: string | null;
  token?: string;
  expires_at: string;
  accepted_at?: string | null;
  revoked_at?: string | null;
  status?: string;
  created_at: string;
  invited_by_name?: string | null;
  invited_by_avatar_url?: string | null;
  invitee_name?: string | null;
  invitee_avatar_url?: string | null;
}

export interface InviteListResponse {
  invites: Invite[];
}

export interface SessionResponse {
  id: string;
  user_id: string;
  expires_at: string;
  created_at: string;
  last_accessed_at?: string | null;
  ip_address: string | null;
  user_agent: string | null;
  /** null: a session from before the origin was stored. */
  client?: "web" | "cli" | null;
  /** True when this row is the session making the request. */
  current?: boolean;
}

export interface AuditLog {
  id: string;
  project_id: string;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  meta?: Record<string, unknown> | null;
  metadata?: Record<string, unknown> | null;
  ip_address?: string | null;
  user_agent?: string | null;
  created_at: string;
  actor?: AuditActor | null;
  auth_type?: "session" | "api_key" | "ci_session";
}

export interface AuditActor {
  id: string;
  name: string;
  email: string;
  avatar_url: string | null;
}

export interface AuditLogListResponse {
  logs: AuditLog[];
  total: number;
  page: number;
  per_page: number;
}

export interface CreateProjectRequest {
  name: string;
  description?: string;
  vault_config: ProjectVaultConfig;
  vault_proof: string;
}

export interface UpdateProjectRequest {
  name?: string;
  description?: string;
}

export interface VaultRekeyEnvironmentPayload {
  environment_id: string;
  blobs: VaultBlobPush[];
}

export interface VaultRekeyRequest {
  current_vault_proof: string;
  new_vault_config: ProjectVaultConfig;
  new_vault_proof: string;
  environments: VaultRekeyEnvironmentPayload[];
}

export interface CreateEnvironmentRequest {
  name: string;
  display_name?: string;
  /** Not for production, staging, development or the project's default environment (422). */
  restricted?: boolean;
  /** Inherit from this environment of the project; set once, at creation. */
  parent_id?: string;
  /** Ephemeral child (needs parent_id): deleted this many seconds from now. */
  ttl_seconds?: number;
}

export interface UpdateMemberRequest {
  role: string;
}

export interface CreateInviteRequest {
  email: string;
  role: string;
}

export interface AuditQueryParams {
  page?: number;
  per_page?: number;
  action?: string;
  resource_type?: string;
  auth_type?: "session" | "ci_session" | "api_key";
  actor_id?: string;
  /** ISO date-time; events at or after it. */
  from?: string;
}

// ─── CI Tokens ───────────────────────────────────────────────────────────────

export interface CIToken {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  scopes: string[];
  environment_scope: string | null;
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface CITokenListResponse {
  tokens: CIToken[];
  total: number;
}

export interface CITokenWithPlaintext {
  token: string;
  token_info: CIToken;
}

export interface CreateCITokenRequest {
  name: string;
  description?: string;
  scopes: string[];
  environment_scope?: string;
  expires_at?: string;
}

// ─── API Keys ───────────────────────────────────────────────────────────────

export interface APIKey {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  environment_scope: string | null;
  last_used_at: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface APIKeyListResponse {
  items: APIKey[];
  total: number;
}

export interface APIKeyCreateResponse {
  id: string;
  name: string;
  key: string;
  prefix: string;
  scopes: string[];
  environment_scope: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface CreateAPIKeyRequest {
  name: string;
  description?: string;
  scopes: string[];
  environment_scope?: string;
  expires_in_days?: number;
}

// ─── Secret Expiration / Rotation ───────────────────────────────────────────

export interface SecretExpiration {
  id: string;
  secret_key: string;
  expires_at: string;
  rotation_policy: string;
  notify_days_before: number;
  last_notified_at: string | null;
  rotated_at: string | null;
  created_at: string;
  updated_at: string | null;
  project_id: string;
  environment_id: string;
  is_expired: boolean | null;
  days_until_expiration: number | null;
}

export interface SecretExpirationListResponse {
  items: SecretExpiration[];
  total: number;
  page: number;
  page_size: number;
}

export interface RotationResponse {
  rotation_id: string;
  secret_key: string;
  rotated_at: string;
  new_version: number;
  previous_version: number;
}

export interface RotationHistoryItem {
  id: string;
  secret_key: string;
  previous_version: number;
  new_version: number;
  rotated_by: string | null;
  rotated_by_name?: string | null;
  rotated_at: string;
  reason: string | null;
}

/** A previous value of a secret, without the value. */
export interface SecretVersion {
  id: string;
  version: number;
  replaced_at: string;
  replaced_by_name: string | null;
}

export interface SecretVersionList {
  /** Newest first. */
  items: SecretVersion[];
  /** How many the server keeps per secret. */
  keep: number;
}

export interface SecretVersionBlob extends SecretVersion {
  iv: string;
  ciphertext: string;
  auth_tag: string;
}

export interface RotationHistoryResponse {
  items: RotationHistoryItem[];
  total: number;
}

export interface Notification {
  id: string;
  user_id: string;
  type: string;
  title: string;
  message: string;
  read_at: string | null;
  action_url: string | null;
  meta: Record<string, unknown> | null;
  created_at: string;
}

export interface NotificationListResponse {
  notifications: Notification[];
  total: number;
  unread_count: number;
}

export interface UnreadCountResponse {
  unread_count: number;
}

export interface MarkReadResponse {
  success: boolean;
  id: string;
}

export interface MarkAllReadResponse {
  success: boolean;
  marked_count: number;
}

export interface ExpirationResponse {
  id: string;
  secret_key: string;
  expires_at: string;
  rotation_policy: string;
  notify_days_before: number;
  last_notified_at: string | null;
  rotated_at: string | null;
  created_at: string;
  updated_at: string;
  project_id: string;
  environment_id: string;
  is_expired: boolean | null;
  days_until_expiration: number | null;
}

// ─── Integrations ───────────────────────────────────────────────────────────

export interface Integration {
  id: string;
  project_id: string;
  provider: string;
  name: string;
  status: string;
  last_sync_at: string | null;
  last_error: string | null;
  created_at: string;
  /** Auto-sync binding: CriptEnv environment id → provider target. Only applies while `features` has "auto_sync". */
  auto_sync_targets: Record<string, string>;
  /** Trigger a deploy in the provider after a successful push (needs "sync_redeploy"). */
  redeploy: boolean;
}

export interface IntegrationListResponse {
  integrations: Integration[];
  total: number;
  available_providers: string[];
  /** Sync features of the plan of the project's owner: auto_sync, ci_sync, sync_redeploy. */
  features: string[];
}

/** Omitted fields stay as they are. */
export interface UpdateIntegrationRequest {
  auto_sync_targets?: Record<string, string>;
  redeploy?: boolean;
}

export type IntegrationProvider = "vercel" | "render" | "cloudflare";

export interface IntegrationSyncRequest {
  direction: "push" | "pull";
  /** Provider environment: Vercel target (production, preview, development); ignored by Render and Cloudflare. */
  environment: string;
  /** Push only: plaintext secrets decrypted in the browser. */
  secrets?: { key: string; value: string; kind?: SecretKind }[];
  /** Push only: keys to remove from the provider (the ones deleted in CriptEnv). Needs "auto_sync". */
  delete_keys?: string[];
}

export interface IntegrationSyncResponse {
  success: boolean;
  message: string | null;
  synced_count: number | null;
  /** Pull only: provider values to encrypt client-side before they reach the vault. */
  secrets: { key: string; value: string }[] | null;
  /** Push only: keys removed from Vercel and created again with the other kind. */
  recreated?: string[] | null;
  /** Push only: the provider gets a new deploy about a minute after the last push. */
  deploy_scheduled?: boolean;
}

export interface CreateIntegrationRequest {
  provider: IntegrationProvider;
  name: string;
  /** vercel: project_id (+ team_id); render: service_id; cloudflare: account_id + script_name. */
  config: { api_token: string } & Record<string, string>;
}

// ─── Base Fetch Wrapper ────────────────────────────────────────────────────────

function buildUrl(
  path: string,
  params?: Record<string, string | number | undefined>,
): URL {
  const baseUrl = BASE_URL || (typeof window !== "undefined" ? window.location.origin : "http://localhost");
  const url = new URL(`${baseUrl}${path}`);

  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined) {
        url.searchParams.set(key, String(value));
      }
    }
  }

  return url;
}

function invalidateCache() {
  // Invalidate the whole cache, preserving the previous blunt-but-correct
  // semantics until call sites migrate to targeted query keys.
  cacheGeneration += 1;
  inflightGets.clear();
  void queryClient.invalidateQueries();
}

export function peekCached<T>(
  path: string,
  params?: Record<string, string | number | undefined>,
): T | null {
  const key = buildUrl(path, params).toString();
  const state = queryClient.getQueryState<T>(apiCacheKey(key));

  // Only fresh, non-invalidated data counts — matching the previous
  // "15s TTL, cleared on mutation" contract.
  if (!state || state.isInvalidated || state.data === undefined) {
    return null;
  }

  if (Date.now() - state.dataUpdatedAt > API_STALE_TIME_MS) {
    return null;
  }

  return state.data;
}

export async function upload<T>(
  method: string,
  path: string,
  formData: FormData,
  params?: Record<string, string | number | undefined>,
): Promise<T> {
  const url = buildUrl(path, params);
  const cacheKey = url.toString();

  const fetchPromise = (async () => {
    const res = await fetch(cacheKey, {
      method,
      credentials: "include",
      body: formData,
      // Do NOT set Content-Type header — browser sets it with multipart boundary
    });

    if (res.status === 204) {
      invalidateCache();
      return undefined as T;
    }

    const data = await res.json().catch(() => null);

    if (!res.ok) {
      throw new ApiError(
        errorMessage(data, res.status),
        res.status,
        data,
      );
    }

    invalidateCache();
    return data as T;
  })();

  try {
    return await fetchPromise;
  } catch (error) {
    throw error;
  }
}

async function send<T>(method: string, url: string, body?: unknown, headers?: Record<string, string>): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json", ...headers },
    credentials: "include",
    body: body ? JSON.stringify(body) : undefined,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const data = await res.json().catch(() => null);

  if (!res.ok) {
    throw new ApiError(
      errorMessage(data, res.status),
      res.status,
      data,
    );
  }

  return data as T;
}

/** A GET the server records (audit): every call reaches it, none is answered from the cache. */
export function requestRecorded<T>(path: string): Promise<T> {
  return send("GET", buildUrl(path).toString());
}

export async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  params?: Record<string, string | number | undefined>,
  headers?: Record<string, string>,
): Promise<T> {
  const url = buildUrl(path, params);
  const cacheKey = url.toString();

  const performFetch = () => send<T>(method, cacheKey, body, headers);

  if (method === "GET") {
    const fresh = peekCached<T>(path, params);
    if (fresh !== null) {
      return fresh;
    }

    const pending = inflightGets.get(cacheKey);
    if (pending) {
      return pending as Promise<T>;
    }

    const generation = cacheGeneration;
    const promise = (async () => {
      const data = await performFetch();
      // React Query is the single store for server state: component-level
      // useQuery calls read the very same entry via apiCacheKey().
      if (generation === cacheGeneration) {
        queryClient.setQueryData(apiCacheKey(cacheKey), data);
      }
      return data;
    })();

    inflightGets.set(cacheKey, promise);
    try {
      return await promise;
    } finally {
      if (inflightGets.get(cacheKey) === promise) {
        inflightGets.delete(cacheKey);
      }
    }
  }

  try {
    const result = await performFetch();
    invalidateCache();
    return result;
  } catch (error) {
    // 409 (version moved on) or 404 (deleted elsewhere): the server changed under us,
    // so cached reads are stale.
    if (error instanceof ApiError && (error.status === 409 || error.status === 404)) invalidateCache();
    throw error;
  }
}
