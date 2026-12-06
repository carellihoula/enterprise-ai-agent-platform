"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { queryKeys } from "@/lib/queryKeys";
import type { CheckResult } from "@/types/instance";

interface SettingsSectionOptions<TBody, TSaved> {
  queryKey: readonly unknown[];
  save: (body: TBody) => Promise<TSaved>;
  test: () => Promise<CheckResult>;
}

/**
 * Save and connection-test actions shared by the SSO and email server forms.
 *
 * Args:
 *   options (SettingsSectionOptions): Cache key of the section, save and test calls.
 *
 * Returns:
 *   Object: `submit`, `runTest`, `busy` and the last `result` to show.
 */
export function useSettingsSection<TBody, TSaved>({
  queryKey,
  save,
  test,
}: SettingsSectionOptions<TBody, TSaved>) {
  const queryClient = useQueryClient();
  const [result, setResult] = useState<CheckResult | null>(null);

  const saveMutation = useMutation({
    mutationFn: save,
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKey, saved);
      // [Derived State] The status page summarizes these settings
      queryClient.invalidateQueries({ queryKey: queryKeys.instanceStatus() });
      setResult({ ok: true, message: "Settings saved." });
    },
    onError: (err) => setResult({ ok: false, message: err.message }),
  });

  const testMutation = useMutation({
    mutationFn: test,
    onSuccess: setResult,
    onError: (err) => setResult({ ok: false, message: err.message }),
  });

  return {
    submit: (body: TBody) => {
      setResult(null);
      saveMutation.mutate(body);
    },
    runTest: () => {
      setResult(null);
      testMutation.mutate();
    },
    saving: saveMutation.isPending,
    testing: testMutation.isPending,
    result,
  };
}
