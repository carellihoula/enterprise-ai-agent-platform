"use client";

import React, { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

/**
 * Creates the app-wide React Query client.
 *
 * Cached data survives page switches, so returning to a page renders instantly from the
 * cache and refreshes in the background once the data is older than `staleTime`.
 */
function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // [Navigation] Revisiting a page within 30 s shows cached data without refetching
        staleTime: 30_000,
        // [Memory] Unused cache entries are dropped after 10 minutes
        gcTime: 10 * 60_000,
        // [Noise] Admin pages do not need a refetch every time the window regains focus
        refetchOnWindowFocus: false,
        retry: 1,
      },
    },
  });
}

interface QueryProviderProps {
  children: React.ReactNode;
}

/**
 * Provides a single QueryClient per browser session.
 */
export function QueryProvider({ children }: QueryProviderProps) {
  // [Stability] Lazy state keeps one client across re-renders without a module singleton
  const [client] = useState(createQueryClient);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
