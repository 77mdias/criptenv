import { request, requestRecorded } from "./client";
import type {
  SecretExpirationListResponse,
  RotationResponse,
  RotationHistoryResponse,
  SecretVersionBlob,
  SecretVersionList,
  ExpirationResponse,
} from "./client";

export const rotationApi = {
  listExpiring(
    projectId: string,
    options: { days?: number; includeExpired?: boolean } = {},
  ): Promise<SecretExpirationListResponse> {
    return request(
      "GET",
      `/api/v1/projects/${projectId}/secrets/expiring`,
      undefined,
      {
        days: options.days ?? 30,
        include_expired: options.includeExpired ? "true" : undefined,
      },
    );
  },

  listVersions(projectId: string, envId: string, secretKey: string): Promise<SecretVersionList> {
    return request("GET", `/api/v1/projects/${projectId}/environments/${envId}/secrets/${encodeURIComponent(secretKey)}/versions`);
  },

  /** One previous value, encrypted. The server records the read before answering. */
  readVersion(projectId: string, envId: string, secretKey: string, versionId: string): Promise<SecretVersionBlob> {
    return requestRecorded(`/api/v1/projects/${projectId}/environments/${envId}/secrets/${encodeURIComponent(secretKey)}/versions/${versionId}`);
  },

  rotateSecret(
    projectId: string,
    envId: string,
    secretKey: string,
    body: {
      new_value: string;
      iv: string;
      auth_tag: string;
      reason?: string;
      /** The vault version this was based on: 409 when it moved on meanwhile. */
      expected_version?: number;
    },
  ): Promise<RotationResponse> {
    return request(
      "POST",
      `/api/v1/projects/${projectId}/environments/${envId}/secrets/${encodeURIComponent(secretKey)}/rotate`,
      body,
    );
  },

  setExpiration(
    projectId: string,
    envId: string,
    secretKey: string,
    body: {
      secret_key: string;
      expires_at: string;
      rotation_policy: string;
      notify_days_before: number;
    },
  ): Promise<ExpirationResponse> {
    return request(
      "POST",
      `/api/v1/projects/${projectId}/environments/${envId}/secrets/${encodeURIComponent(secretKey)}/expiration`,
      body,
    );
  },

  deleteExpiration(
    projectId: string,
    envId: string,
    secretKey: string,
  ): Promise<{ message: string; secret_key: string }> {
    return request(
      "DELETE",
      `/api/v1/projects/${projectId}/environments/${envId}/secrets/${encodeURIComponent(secretKey)}/expiration`,
    );
  },

  getRotationHistory(
    projectId: string,
    envId: string,
    secretKey: string,
  ): Promise<RotationHistoryResponse> {
    return request(
      "GET",
      `/api/v1/projects/${projectId}/environments/${envId}/secrets/${encodeURIComponent(secretKey)}/rotation/history`,
    );
  },
};
