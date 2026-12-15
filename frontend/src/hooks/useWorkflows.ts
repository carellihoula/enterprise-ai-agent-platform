/**
 * React Query hooks for workflows and their runs.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { queryKeys } from "@/lib/queryKeys";
import {
  cancelWorkflowRun,
  createWorkflow,
  deleteWorkflow,
  fetchWorkflow,
  fetchWorkflowRun,
  fetchWorkflowRuns,
  fetchWorkflows,
  launchWorkflowRun,
  updateWorkflow,
} from "@/lib/workflowsApi";
import {
  ACTIVE_WORKFLOW_RUN_STATUSES,
  type WorkflowDetail,
  type WorkflowRunDetail,
  type WorkflowUpdate,
} from "@/types/workflow";

// [Polling] Runs execute in the background; their progress is read every second and a half
const RUN_POLL_MS = 1500;

const isActive = (run: { status: string } | null | undefined) =>
  !!run && (ACTIVE_WORKFLOW_RUN_STATUSES as string[]).includes(run.status);

/**
 * Lists the workflows of the active workspace.
 */
export function useWorkflows() {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.workflows(activeWorkspaceId),
    queryFn: fetchWorkflows,
    enabled: activeWorkspaceId !== null,
    refetchInterval: (query) =>
      query.state.data?.some((workflow) => isActive(workflow.last_run)) ? RUN_POLL_MS * 2 : false,
  });
}

/**
 * Loads one workflow with its graph.
 */
export function useWorkflow(workflowId: string) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.workflow(activeWorkspaceId, workflowId),
    queryFn: () => fetchWorkflow(workflowId),
    enabled: activeWorkspaceId !== null,
  });
}

/**
 * Lists the latest runs of a workflow.
 */
export function useWorkflowRuns(workflowId: string) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.workflowRuns(activeWorkspaceId, workflowId),
    queryFn: () => fetchWorkflowRuns(workflowId),
    enabled: activeWorkspaceId !== null,
  });
}

/**
 * Loads one run, polling while it executes; the history refreshes once it ends.
 */
export function useWorkflowRun(workflowId: string, runId: string | null) {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: queryKeys.workflowRun(activeWorkspaceId, workflowId, runId ?? "none"),
    queryFn: async () => {
      const run = await fetchWorkflowRun(workflowId, runId as string);
      if (!isActive(run)) {
        // [History] The list shows the final status as soon as the run ends. `exact` matters:
        // the runs key is a prefix of this run's key, so a prefix match would refetch this
        // query, which invalidates again, in an endless loop
        queryClient.invalidateQueries({ queryKey: queryKeys.workflowRuns(activeWorkspaceId, workflowId), exact: true });
        queryClient.invalidateQueries({ queryKey: queryKeys.workflows(activeWorkspaceId), exact: true });
      }
      return run;
    },
    enabled: activeWorkspaceId !== null && runId !== null,
    refetchInterval: (query) => (isActive(query.state.data) ? RUN_POLL_MS : false),
  });
}

/**
 * Creates, saves and deletes workflows, keeping the cached list and detail in step.
 */
export function useWorkflowMutations() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const storeDetail = (workflow: WorkflowDetail) => {
    queryClient.setQueryData(queryKeys.workflow(activeWorkspaceId, workflow.id), workflow);
    queryClient.invalidateQueries({ queryKey: queryKeys.workflows(activeWorkspaceId), exact: true });
  };

  const create = useMutation({
    mutationFn: ({ name, description }: { name: string; description: string | null }) =>
      createWorkflow(name, description),
    onSuccess: storeDetail,
  });
  const update = useMutation({
    mutationFn: ({ workflowId, payload }: { workflowId: string; payload: WorkflowUpdate }) =>
      updateWorkflow(workflowId, payload),
    onSuccess: storeDetail,
  });
  const remove = useMutation({
    mutationFn: (workflowId: string) => deleteWorkflow(workflowId),
    onSuccess: (_, workflowId) => {
      queryClient.removeQueries({ queryKey: queryKeys.workflow(activeWorkspaceId, workflowId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows(activeWorkspaceId), exact: true });
    },
  });
  return { create, update, remove };
}

/**
 * Starts and stops runs of one workflow.
 */
export function useWorkflowRunMutations(workflowId: string) {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const storeRun = (run: WorkflowRunDetail) => {
    queryClient.setQueryData(queryKeys.workflowRun(activeWorkspaceId, workflowId, run.id), run);
    queryClient.invalidateQueries({ queryKey: queryKeys.workflowRuns(activeWorkspaceId, workflowId), exact: true });
    queryClient.invalidateQueries({ queryKey: queryKeys.workflows(activeWorkspaceId), exact: true });
  };

  const launch = useMutation({
    mutationFn: (input: string) => launchWorkflowRun(workflowId, input),
    onSuccess: storeRun,
  });
  const cancel = useMutation({
    mutationFn: (runId: string) => cancelWorkflowRun(workflowId, runId),
    onSuccess: storeRun,
  });
  return { launch, cancel };
}
