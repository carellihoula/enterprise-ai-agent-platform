/**
 * React Query hooks for agent evaluations: datasets, cases, runs, comparisons and summaries.
 */

import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { queryKeys } from "@/lib/queryKeys";
import {
  addEvalCase,
  cancelEvalRun,
  deleteEvalRun,
  createEvalDataset,
  deleteEvalCase,
  deleteEvalDataset,
  fetchEvalAgentSummary,
  fetchEvalComparison,
  fetchEvalDataset,
  fetchEvalDatasets,
  fetchEvalRun,
  fetchEvalRuns,
  importEvalCases,
  launchEvalRun,
  updateEvalCase,
  updateEvalDataset,
} from "@/lib/evalsApi";
import {
  ACTIVE_RUN_STATUSES,
  type EvalCaseInput,
  type EvalDatasetDetail,
  type EvalDatasetSettings,
  type EvalRunBrief,
  type EvalRunCreate,
} from "@/types/eval";

// [Polling] Runs execute in the background; their progress is read every few seconds
const RUN_POLL_MS = 2500;

const isActive = (run: Pick<EvalRunBrief, "status"> | null | undefined) =>
  !!run && ACTIVE_RUN_STATUSES.includes(run.status);

/**
 * Lists datasets, of one agent or of every agent the caller can see.
 */
export function useEvalDatasets(agentId: string | null = null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.evalDatasets(activeWorkspaceId, agentId),
    queryFn: () => fetchEvalDatasets(agentId),
    enabled: activeWorkspaceId !== null,
    refetchInterval: (query) =>
      query.state.data?.some((dataset) => isActive(dataset.last_run)) ? RUN_POLL_MS : false,
  });
}

/**
 * Loads one dataset with its cases.
 */
export function useEvalDataset(datasetId: string | null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.evalDataset(activeWorkspaceId, datasetId ?? "none"),
    queryFn: () => fetchEvalDataset(datasetId as string),
    enabled: activeWorkspaceId !== null && datasetId !== null,
  });
}

/**
 * Lists the runs of a dataset, refreshing while one of them is in progress.
 */
export function useEvalRuns(datasetId: string | null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.evalRuns(activeWorkspaceId, datasetId),
    queryFn: () => fetchEvalRuns(datasetId),
    enabled: activeWorkspaceId !== null,
    refetchInterval: (query) => (query.state.data?.some(isActive) ? RUN_POLL_MS : false),
  });
}

/**
 * Loads a run with every attempt, refreshing until it ends.
 */
export function useEvalRun(runId: string | null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.evalRun(activeWorkspaceId, runId ?? "none"),
    queryFn: () => fetchEvalRun(runId as string),
    enabled: activeWorkspaceId !== null && runId !== null,
    refetchInterval: (query) => (isActive(query.state.data) ? RUN_POLL_MS : false),
  });
}

/**
 * Compares two runs of the same dataset case by case.
 */
/**
 * Compares a reference run with each of the other runs, one comparison per run.
 *
 * Args:
 *   referenceId: Run the others are compared with.
 *   otherIds: Runs compared with the reference, in display order.
 *
 * Returns:
 *   The comparisons in the order of `otherIds`, and the loading and error state.
 */
export function useEvalComparisons(referenceId: string, otherIds: string[]) {
  const { activeWorkspaceId } = useAuth();
  return useQueries({
    queries: otherIds.map((targetId) => ({
      queryKey: queryKeys.evalComparison(activeWorkspaceId, referenceId, targetId),
      queryFn: () => fetchEvalComparison(referenceId, targetId),
      enabled: activeWorkspaceId !== null,
    })),
    combine: (results) => ({
      data: results.every((result) => result.data) ? results.map((result) => result.data!) : null,
      error: results.find((result) => result.error)?.error ?? null,
      isLoading: results.some((result) => result.isLoading),
    }),
  });
}

export function useEvalComparison(baseId: string | null, targetId: string | null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.evalComparison(activeWorkspaceId, baseId ?? "none", targetId ?? "none"),
    queryFn: () => fetchEvalComparison(baseId as string, targetId as string),
    enabled: activeWorkspaceId !== null && baseId !== null && targetId !== null,
    placeholderData: keepPreviousData,
  });
}

/**
 * Summarizes an agent's evaluations: draft against live version, and run history.
 */
export function useEvalAgentSummary(agentId: string | null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.evalAgentSummary(activeWorkspaceId, agentId ?? "none"),
    queryFn: () => fetchEvalAgentSummary(agentId as string),
    enabled: activeWorkspaceId !== null && agentId !== null,
  });
}

/**
 * Mutations on datasets and their cases. Each one stores the returned dataset in the cache
 * and refreshes the dataset lists, whose case counts and revisions changed.
 */
export function useEvalDatasetMutations() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const datasetKey = (id: string) => queryKeys.evalDataset(activeWorkspaceId, id);
  const refreshLists = () =>
    queryClient.invalidateQueries({
      queryKey: [...queryKeys.evals(activeWorkspaceId), "datasets"],
    });
  const store = (dataset: EvalDatasetDetail) => {
    queryClient.setQueryData(datasetKey(dataset.id), dataset);
    void refreshLists();
  };
  const refreshDataset = (id: string) => {
    void queryClient.invalidateQueries({ queryKey: datasetKey(id) });
    void refreshLists();
  };

  const create = useMutation({
    mutationFn: (payload: EvalDatasetSettings & { agent_id: string }) => createEvalDataset(payload),
    onSuccess: store,
  });
  const update = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: EvalDatasetSettings }) =>
      updateEvalDataset(id, payload),
    onSuccess: store,
  });
  const remove = useMutation({
    mutationFn: (id: string) => deleteEvalDataset(id),
    onSuccess: (_data, id) => {
      queryClient.removeQueries({ queryKey: datasetKey(id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.evals(activeWorkspaceId) });
    },
  });
  const addCase = useMutation({
    mutationFn: ({ datasetId, payload }: { datasetId: string; payload: EvalCaseInput }) =>
      addEvalCase(datasetId, payload),
    onSuccess: (_case, { datasetId }) => refreshDataset(datasetId),
  });
  const updateCase = useMutation({
    mutationFn: (args: { datasetId: string; caseId: string; payload: EvalCaseInput }) =>
      updateEvalCase(args.datasetId, args.caseId, args.payload),
    onSuccess: (_case, { datasetId }) => refreshDataset(datasetId),
  });
  const removeCase = useMutation({
    mutationFn: ({ datasetId, caseId }: { datasetId: string; caseId: string }) =>
      deleteEvalCase(datasetId, caseId),
    onSuccess: (_data, { datasetId }) => refreshDataset(datasetId),
  });
  const importCases = useMutation({
    mutationFn: ({ datasetId, cases }: { datasetId: string; cases: EvalCaseInput[] }) =>
      importEvalCases(datasetId, cases),
    onSuccess: store,
  });

  return { create, update, remove, addCase, updateCase, removeCase, importCases };
}

/**
 * Launching and stopping runs. Both refresh every evaluation view of the workspace, since
 * run lists, dataset badges and agent summaries all show the latest run.
 */
export function useEvalRunMutations() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const refreshAll = () =>
    queryClient.invalidateQueries({ queryKey: queryKeys.evals(activeWorkspaceId) });

  const launch = useMutation({
    mutationFn: ({ datasetId, payload }: { datasetId: string; payload: EvalRunCreate }) =>
      launchEvalRun(datasetId, payload),
    onSuccess: refreshAll,
  });
  const cancel = useMutation({
    mutationFn: (runId: string) => cancelEvalRun(runId),
    onSuccess: refreshAll,
  });
  const remove = useMutation({
    mutationFn: (runId: string) => deleteEvalRun(runId),
    onSuccess: (_data, runId) => {
      queryClient.removeQueries({ queryKey: queryKeys.evalRun(activeWorkspaceId, runId) });
      return refreshAll();
    },
  });
  const removeMany = useMutation({
    mutationFn: async (runIds: string[]) => {
      await Promise.all(runIds.map((runId) => deleteEvalRun(runId)));
    },
    onSettled: (_data, _error, runIds) => {
      // [Partial Failure] Refresh even when one deletion failed, so the list shows what is left
      for (const runId of runIds) queryClient.removeQueries({ queryKey: queryKeys.evalRun(activeWorkspaceId, runId) });
      return refreshAll();
    },
  });
  return { launch, cancel, remove, removeMany };
}
