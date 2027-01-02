import { create } from 'zustand';

import { useCryptoStore } from './crypto';

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  kdf_salt: string;
  avatar_url: string | null;
  email_verified?: boolean;
  two_factor_enabled?: boolean;
  has_password?: boolean;
}

interface AuthState {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  hasCheckedSession: boolean;
  setUser: (user: AuthUser | null) => void;
  setLoading: (isLoading: boolean) => void;
  clearAuth: () => void;
}

export const useAuthStore = create<AuthState>()((set) => ({
  user: null,
  isAuthenticated: false,
  isLoading: true,
  hasCheckedSession: false,

  setUser: (user) => {
    set({ user, isAuthenticated: Boolean(user), isLoading: false, hasCheckedSession: true });
  },

  setLoading: (isLoading) => {
    set({ isLoading });
  },

  clearAuth: () => {
    // The next person to sign in on this tab must not find the vault open.
    useCryptoStore.getState().clearSession();
    set({ user: null, isAuthenticated: false, isLoading: false, hasCheckedSession: true });
  },
}));
