/**
 * Workspace skills library: cached list and mutations that keep the cache in sync.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import {
  createSkill,
  deleteSkill,
  fetchSkills,
  importSkill,
  parseSkillText,
  updateSkill,
} from "@/lib/skillsApi";
import { queryKeys } from "@/lib/queryKeys";
import type { Skill, SkillPayload } from "@/types/skill";

const NO_SKILLS: Skill[] = [];

/**
 * Lists the workspace skills and exposes create, update, import and delete.
 */
export function useSkills() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const key = queryKeys.skills(activeWorkspaceId);

  const query = useQuery({
    queryKey: key,
    queryFn: fetchSkills,
    enabled: activeWorkspaceId !== null,
  });

  // [Cache] The server returns the saved skill, so the list is patched without a refetch
  const upsert = (skill: Skill) =>
    queryClient.setQueryData<Skill[]>(key, (prev = []) =>
      [...prev.filter((item) => item.id !== skill.id), skill].sort((a, b) => a.name.localeCompare(b.name)),
    );

  const create = useMutation({ mutationFn: createSkill, onSuccess: upsert });
  const importFile = useMutation({ mutationFn: importSkill, onSuccess: upsert });
  const update = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: SkillPayload }) => updateSkill(id, payload),
    onSuccess: upsert,
  });
  const remove = useMutation({
    mutationFn: deleteSkill,
    // [Agents] The server detaches the skill from agents; ids left in an open agent form are
    // dropped when that agent is saved
    onSuccess: (_data, id) =>
      queryClient.setQueryData<Skill[]>(key, (prev = []) => prev.filter((item) => item.id !== id)),
  });

  return {
    skills: query.data ?? NO_SKILLS,
    isLoading: query.isLoading,
    error: query.error ? query.error.message : null,
    createSkill: (payload: SkillPayload) => create.mutateAsync(payload),
    updateSkill: (id: string, payload: SkillPayload) => update.mutateAsync({ id, payload }),
    importSkill: (file: File) => importFile.mutateAsync(file),
    deleteSkill: (id: string) => remove.mutateAsync(id),
  };
}

/**
 * Splits a pasted SKILL.md text with the server's strict parser, without saving anything.
 */
export function useParseSkillText() {
  return useMutation({ mutationFn: parseSkillText });
}
