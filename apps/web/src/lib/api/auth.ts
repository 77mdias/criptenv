import { request, twoFactorHeaders, upload } from './client';
import type { AuthResponse, User, MessageResponse, SessionResponse, SigninResponse } from './client';

export const authApi = {
  signup(body: { email: string; password: string; name: string }): Promise<AuthResponse> {
    // accept_terms: the signup form enforces the explicit checkbox; the API
    // records terms_accepted_at + terms_version as acceptance evidence.
    return request('POST', '/api/auth/signup', { ...body, accept_terms: true });
  },

  signin(body: { email: string; password: string }): Promise<SigninResponse> {
    return request('POST', '/api/auth/signin', body);
  },

  verify2FAChallenge(body: { code: string; remember_device: boolean }): Promise<AuthResponse> {
    return request('POST', '/api/auth/2fa/challenge/verify', body);
  },

  signout(): Promise<MessageResponse> {
    return request('POST', '/api/auth/signout');
  },

  session(): Promise<User> {
    return request('GET', '/api/auth/session');
  },

  getSessions(): Promise<SessionResponse[]> {
    return request('GET', '/api/auth/sessions');
  },

  revokeSession(sessionId: string): Promise<MessageResponse> {
    return request('DELETE', `/api/auth/sessions/${sessionId}`);
  },

  revokeAllSessions(): Promise<MessageResponse & { revoked: number }> {
    return request('POST', '/api/auth/sessions/revoke-all');
  },

  forgotPassword(body: { email: string }): Promise<MessageResponse> {
    return request('POST', '/api/auth/forgot-password', body);
  },

  resetPassword(body: { token: string; new_password: string }): Promise<MessageResponse> {
    return request('POST', '/api/auth/reset-password', body);
  },

  changePassword(body: { current_password: string; new_password: string }): Promise<MessageResponse> {
    return request('POST', '/api/auth/change-password', body);
  },

  /** Changing the e-mail needs the password, and the 2FA code when the account has it. */
  updateProfile(body: { name?: string; email?: string; password?: string }, twoFactorCode?: string): Promise<User> {
    return request('PATCH', '/api/auth/me', body, undefined, twoFactorHeaders(twoFactorCode));
  },

  deleteAccount(twoFactorCode?: string): Promise<MessageResponse> {
    return request('DELETE', '/api/auth/me', undefined, undefined, twoFactorHeaders(twoFactorCode));
  },

  /** The password, when the account has one. */
  setup2FA(body: { password?: string }, twoFactorCode?: string): Promise<{ secret_uri: string; backup_codes: string[] }> {
    return request('POST', '/api/auth/2fa/setup', body, undefined, twoFactorHeaders(twoFactorCode));
  },

  verify2FA(body: { code: string }): Promise<MessageResponse> {
    return request('POST', '/api/auth/2fa/verify', body);
  },

  /** The password, when the account has one, and a code. */
  disable2FA(body: { password?: string }, twoFactorCode?: string): Promise<MessageResponse> {
    return request('POST', '/api/auth/2fa/disable', body, undefined, twoFactorHeaders(twoFactorCode));
  },

  listOAuthAccounts(): Promise<{ provider: string; provider_email: string }[]> {
    return request('GET', '/api/auth/oauth/accounts');
  },

  unlinkOAuthAccount(provider: string): Promise<MessageResponse> {
    return request('DELETE', `/api/auth/oauth/${provider}`);
  },

  sendVerification(body: { email: string }): Promise<MessageResponse & { dev_token?: string; dev_warning?: string }> {
    return request('POST', '/api/auth/send-verification', body);
  },

  verifyEmail(body: { token: string }): Promise<{ message: string; email_verified: boolean }> {
    return request('POST', '/api/auth/verify-email', body);
  },

  uploadAvatar(file: File): Promise<User> {
    const formData = new FormData();
    formData.append('file', file);
    return upload('POST', '/api/auth/me/avatar', formData);
  },

  deleteAvatar(): Promise<User> {
    return request('DELETE', '/api/auth/me/avatar');
  },
};
