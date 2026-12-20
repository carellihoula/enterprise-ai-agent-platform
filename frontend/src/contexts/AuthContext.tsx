"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { clearViewState } from "@/lib/viewStateStore";
import {
  clearAuthSession,
  createWorkspace,
  fetchBootstrapStatus,
  setupInstance,
  fetchCurrentUser,
  loginUser,
  logoutUser,
  refreshAuthToken,
  registerUser,
  setActiveWorkspaceId as setApiWorkspaceId,
  setAuthSession,
  setOnUnauthorizedCallback,
  verifyEmail,
} from "@/lib/api";
import { AuthTokenResponse, RegisterResponse, UserSummary, WorkspaceSummary } from "@/types/auth";

const ACTIVE_WORKSPACE_STORAGE_KEY = "platform_active_workspace_id";

interface AuthContextValue {
  user: UserSummary | null;
  workspaces: WorkspaceSummary[];
  activeWorkspaceId: string | null;
  activeWorkspace: WorkspaceSummary | null;
  activeRole: string | null;
  permissions: string[];
  isLoading: boolean;
  needsSetup: boolean;
  /** `self_hosted` for an instance run by its owner, `saas` otherwise. */
  deploymentMode: "saas" | "self_hosted";
  /** Label of the enterprise sign-in button, null when single sign-on is not set up. */
  ssoLabel: string | null;
  /** Social sign-in providers that are configured. */
  socialProviders: string[];
  authMode: string;
  allowPublicSignup: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (params: {
    email: string;
    password: string;
    fullName?: string;
    workspaceName?: string;
    planTier?: string;
    invitationToken?: string;
  }) => Promise<RegisterResponse>;
  verifyEmailWithToken: (token: string) => Promise<void>;
  /** Creates the first administrator of a self-hosted instance and signs them in. */
  completeSetup: (params: {
    setupCode: string;
    organizationName: string;
    fullName: string;
    email: string;
    password: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (workspaceId: string) => Promise<void>;
  createNewWorkspace: (name: string, planTier?: string) => Promise<WorkspaceSummary>;
  refreshProfile: () => Promise<void>;
  hasPermission: (permission: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [activeRole, setActiveRole] = useState<string | null>(null);
  const [permissions, setPermissions] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [deploymentMode, setDeploymentMode] = useState<"saas" | "self_hosted">("saas");
  const [ssoLabel, setSsoLabel] = useState<string | null>(null);
  const [socialProviders, setSocialProviders] = useState<string[]>([]);
  const [authMode, setAuthMode] = useState("local");
  const [allowPublicSignup, setAllowPublicSignup] = useState(true);

  const queryClient = useQueryClient();

  const resetLocalState = useCallback(() => {
    clearAuthSession();
    // [Security] Never let the next user on this browser see cached workspace data
    queryClient.clear();
    clearViewState();
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(ACTIVE_WORKSPACE_STORAGE_KEY);
      // [Security] Clear any unsaved agent config drafts on logout
      for (let i = window.localStorage.length - 1; i >= 0; i--) {
        const key = window.localStorage.key(i);
        if (key?.startsWith("agent_config_draft:")) {
          window.localStorage.removeItem(key);
        }
      }
    }
    setUser(null);
    setWorkspaces([]);
    setActiveWorkspaceId(null);
    setActiveRole(null);
    setPermissions([]);
  }, [queryClient]);

  const syncFromMe = useCallback(async () => {
    const me = await fetchCurrentUser();
    setUser(me.user);
    setWorkspaces(me.workspaces);
    setActiveWorkspaceId(me.active_workspace_id);
    setActiveRole(me.active_role);
    setPermissions(me.permissions);
  }, []);

  const applyTokenResponse = useCallback(
    async (data: AuthTokenResponse) => {
      const savedId =
        typeof window !== "undefined"
          ? window.localStorage.getItem(ACTIVE_WORKSPACE_STORAGE_KEY)
          : null;
      const hasSaved = savedId && data.workspaces.some((w) => w.id === savedId);
      const resolvedWorkspaceId = hasSaved ? savedId : data.active_workspace_id;

      setAuthSession(data.access_token, resolvedWorkspaceId);
      if (typeof window !== "undefined" && resolvedWorkspaceId) {
        window.localStorage.setItem(ACTIVE_WORKSPACE_STORAGE_KEY, resolvedWorkspaceId);
      }
      setUser(data.user);
      setWorkspaces(data.workspaces);
      setActiveWorkspaceId(resolvedWorkspaceId);
      setNeedsSetup(false);
      await syncFromMe();
    },
    [syncFromMe],
  );

  useEffect(() => {
    // [Least Privilege] Rights removed elsewhere: a 403 from the instance API means this
    // account is no longer an administrator, so the stale profile and cached data must go
    return queryClient.getQueryCache().subscribe((event) => {
      const { query } = event;
      if (event.type !== "updated" || query.queryKey[0] !== "instance") return;
      const error = query.state.error as { status?: number } | null;
      if (query.state.status === "error" && error?.status === 403) {
        queryClient.removeQueries({ queryKey: ["instance"] });
        void syncFromMe().catch(() => undefined);
      }
    });
  }, [queryClient, syncFromMe]);

  useEffect(() => {
    // [Least Privilege] Instance data cached while an administrator never outlives the rights
    if (user && !user.is_instance_admin) queryClient.removeQueries({ queryKey: ["instance"] });
  }, [queryClient, user]);

  useEffect(() => {
    setOnUnauthorizedCallback(() => {
      resetLocalState();
    });
    return () => setOnUnauthorizedCallback(null);
  }, [resetLocalState]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const status = await fetchBootstrapStatus();
        if (!active) return;
        setNeedsSetup(status.needs_setup);
        setDeploymentMode(status.deployment_mode === "self_hosted" ? "self_hosted" : "saas");
        setSsoLabel(status.sso_label ?? null);
        setSocialProviders(status.social_providers ?? []);
        setAuthMode(status.auth_mode || "local");
        setAllowPublicSignup(status.allow_public_signup);

        if (!status.needs_setup) {
          try {
            const refreshed = await refreshAuthToken();
            if (!active) return;
            await applyTokenResponse(refreshed);
          } catch {
            // No active HttpOnly refresh cookie yet
          }
        }
      } catch {
        // Backend offline or unreachable
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [applyTokenResponse]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await loginUser(email, password);
      await applyTokenResponse(data);
    },
    [applyTokenResponse],
  );

  const register = useCallback(
    async (params: {
      email: string;
      password: string;
      fullName?: string;
      workspaceName?: string;
      planTier?: string;
      invitationToken?: string;
    }) => {
      return registerUser(params);
    },
    [],
  );

  const completeSetup = useCallback(
    async (params: {
      setupCode: string;
      organizationName: string;
      fullName: string;
      email: string;
      password: string;
    }) => {
      const data = await setupInstance(params);
      await applyTokenResponse(data);
    },
    [applyTokenResponse],
  );

  const verifyEmailWithToken = useCallback(
    async (token: string) => {
      const data = await verifyEmail(token);
      await applyTokenResponse(data);
    },
    [applyTokenResponse],
  );

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      resetLocalState();
    }
  }, [resetLocalState]);

  const switchWorkspace = useCallback(
    async (workspaceId: string) => {
      // [API Sync] Update the HTTP header state before calling /auth/me so the backend resolves the new workspace
      setApiWorkspaceId(workspaceId);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(ACTIVE_WORKSPACE_STORAGE_KEY, workspaceId);
      }
      setActiveWorkspaceId(workspaceId);
      await syncFromMe();
    },
    [syncFromMe],
  );

  const createNewWorkspace = useCallback(
    async (name: string, planTier = "team"): Promise<WorkspaceSummary> => {
      const ws = await createWorkspace(name, planTier);
      await switchWorkspace(ws.id);
      return ws;
    },
    [switchWorkspace],
  );

  const hasPermission = useCallback(
    (permission: string) => permissions.includes(permission),
    [permissions],
  );

  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId) ?? null;

  return (
    <AuthContext.Provider
      value={{
        user,
        workspaces,
        activeWorkspaceId,
        activeWorkspace,
        activeRole,
        permissions,
        isLoading,
        needsSetup,
        deploymentMode,
        ssoLabel,
        socialProviders,
        authMode,
        allowPublicSignup,
        login,
        register,
        verifyEmailWithToken,
        completeSetup,
        logout,
        switchWorkspace,
        createNewWorkspace,
        refreshProfile: syncFromMe,
        hasPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
