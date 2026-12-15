import { useState, useEffect, useRef, useCallback } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { ModelConfigState } from "@/types/chat";
import {
  Agent,
  AgentCreatePayload,
  AgentKind,
  AgentUpdatePayload,
  AgentVisibility,
  AgentRunLimits,
  DEFAULT_RUN_LIMITS,
  DEFAULT_SUBAGENT_SETTINGS,
  KnowledgeSource,
  ReasoningEffort,
  SubagentSettings,
} from "@/types/agent";
import { SUPPORTED_PROVIDERS, ProviderDefinition } from "./types";

interface UseAssistantConfigProps {
  config: ModelConfigState;
  assistantToEdit?: Agent | null;
  onSaveConfig: (updatedConfig: ModelConfigState) => void;
  onNavigateToPlayground: () => void;
  onCreateAssistant?: (payload: any) => Promise<{ id: string } | void>;
  onUpdateAssistant?: (id: string, payload: any) => Promise<void>;
  /** `subagent` edits a sub-agent: description required, run limits, no chat-only settings. */
  kind?: AgentKind;
}

/**
 * Custom hook managing assistant creation/editing, provider credentials, and hyperparameters
 * stored directly within the Assistant model.
 */
export function useAssistantConfig({
  config,
  assistantToEdit,
  onSaveConfig,
  onNavigateToPlayground,
  onCreateAssistant,
  onUpdateAssistant,
  kind = "agent",
}: UseAssistantConfigProps) {
  const { activeWorkspaceId } = useAuth();
  const isSubagent = kind === "subagent";
  // [Draft Isolation] Sub-agent and agent drafts never overwrite each other
  const draftPrefix = isSubagent ? "subagent_config_draft" : "agent_config_draft";
  const draftKey = `${draftPrefix}:${activeWorkspaceId || "default"}:${assistantToEdit?.id || "new"}`;
  const hydratedKeyRef = useRef<string | null>(null);

  const [name, setName] = useState<string>(assistantToEdit?.name || "");
  const [description, setDescription] = useState<string>(assistantToEdit?.description || "");
  const [avatar, setAvatar] = useState<string>(assistantToEdit?.avatar || "bot");
  const [isDefault, setIsDefault] = useState<boolean>(assistantToEdit?.is_default || false);
  const [visibility, setVisibility] = useState<AgentVisibility>(
    assistantToEdit?.visibility || "private",
  );
  const [sharedGroupIds, setSharedGroupIds] = useState<string[]>(
    assistantToEdit?.shared_group_ids || [],
  );
  const [sharedUserIds, setSharedUserIds] = useState<string[]>(
    assistantToEdit?.shared_user_ids || [],
  );

  const initProvId = assistantToEdit?.model?.provider_id || assistantToEdit?.provider_id || config.providerId || "groq";
  const initModelName = assistantToEdit?.model?.model_name || assistantToEdit?.model_name || config.modelName || "";
  const initApiKey = assistantToEdit?.model?.api_key || assistantToEdit?.masked_api_key;

  const [selectedProviderId, setSelectedProviderId] = useState<string>(initProvId);
  const [selectedProviderConfigId, setSelectedProviderConfigId] = useState<string | null>(
    assistantToEdit?.provider_config_id ?? null,
  );
  const [activeModel, setActiveModel] = useState<string>(initModelName);
  const [temperature, setTemperature] = useState<number>(
    Math.min(assistantToEdit?.model?.temperature ?? assistantToEdit?.temperature ?? config.temperature ?? 0.7, 1.0),
  );
  const [enableReasoning, setEnableReasoning] = useState<boolean>(
    assistantToEdit?.model?.enable_reasoning ?? assistantToEdit?.enable_reasoning ?? config.enableReasoning ?? false,
  );
  const [reasoningEffort, setReasoningEffort] = useState<ReasoningEffort>(
    assistantToEdit?.model?.reasoning_effort ?? assistantToEdit?.reasoning_effort ?? config.reasoningEffort ?? "medium",
  );
  const [systemPrompt, setSystemPrompt] = useState<string>(
    assistantToEdit?.instructions || (assistantToEdit as any)?.system_prompt || "",
  );
  const [knowledge, setKnowledge] = useState<KnowledgeSource[]>(
    assistantToEdit?.knowledge || []
  );
  const [tools, setTools] = useState<Array<Record<string, unknown>>>(
    assistantToEdit?.tools || []
  );
  const [skillIds, setSkillIds] = useState<string[]>(assistantToEdit?.skill_ids || []);
  const [subagentIds, setSubagentIds] = useState<string[]>(assistantToEdit?.subagent_ids || []);
  const [subagentSettings, setSubagentSettings] = useState<SubagentSettings>(
    assistantToEdit?.subagent_settings ?? DEFAULT_SUBAGENT_SETTINGS,
  );
  const [runLimits, setRunLimits] = useState<AgentRunLimits>(
    assistantToEdit?.run_limits ?? DEFAULT_RUN_LIMITS,
  );
  const [policies, setPolicies] = useState<Record<string, unknown>>(
    (assistantToEdit?.policies as Record<string, unknown>) || {}
  );

  const [apiKeys, setApiKeys] = useState<Record<string, string>>(() => {
    if (initProvId && initApiKey) {
      return { [initProvId]: initApiKey };
    }
    return {};
  });
  const [baseUrls, setBaseUrls] = useState<Record<string, string>>({
    custom: "http://localhost:11434/v1",
    openrouter: "https://openrouter.ai/api/v1",
  });
  const [maskedKeys, setMaskedKeys] = useState<Record<string, string>>(() => {
    if (initProvId && initApiKey) {
      return { [initProvId]: initApiKey };
    }
    return {};
  });
  const [hasApiKeys, setHasApiKeys] = useState<Record<string, boolean>>(() => {
    if (initProvId && (initApiKey || assistantToEdit?.has_api_key)) {
      return { [initProvId]: true };
    }
    return {};
  });
  const [providerModels, setProviderModels] = useState<Record<string, string[]>>(() => {
    const initialModels: Record<string, string[]> = {};
    SUPPORTED_PROVIDERS.forEach((prov) => {
      initialModels[prov.id] = [];
    });
    if (initProvId && initModelName) {
      initialModels[initProvId] = [initModelName];
    }
    return initialModels;
  });
  const [newModelInput, setNewModelInput] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  // [Sync] Restore unsaved localStorage draft if present, otherwise hydrate from assistantToEdit
  useEffect(() => {
    hydratedKeyRef.current = null;
    if (typeof window !== "undefined") {
      try {
        const rawDraft = window.localStorage.getItem(draftKey);
        if (rawDraft) {
          const d = JSON.parse(rawDraft);
          if (typeof d.name === "string") setName(d.name);
          if (typeof d.description === "string") setDescription(d.description);
          if (typeof d.avatar === "string") setAvatar(d.avatar);
          if (typeof d.isDefault === "boolean") setIsDefault(d.isDefault);
          if (typeof d.visibility === "string") setVisibility(d.visibility);
          if (Array.isArray(d.sharedGroupIds)) setSharedGroupIds(d.sharedGroupIds);
          if (Array.isArray(d.sharedUserIds)) setSharedUserIds(d.sharedUserIds);
          if (typeof d.selectedProviderId === "string") setSelectedProviderId(d.selectedProviderId);
          if ("selectedProviderConfigId" in d) setSelectedProviderConfigId(d.selectedProviderConfigId ?? null);
          if (typeof d.activeModel === "string") setActiveModel(d.activeModel);
          if (typeof d.temperature === "number") setTemperature(d.temperature);
          if (typeof d.enableReasoning === "boolean") setEnableReasoning(d.enableReasoning);
          if (typeof d.reasoningEffort === "string") setReasoningEffort(d.reasoningEffort);
          if (typeof d.systemPrompt === "string") setSystemPrompt(d.systemPrompt);
          if (Array.isArray(d.knowledge)) setKnowledge(d.knowledge);
          if (Array.isArray(d.tools)) setTools(d.tools);
          if (Array.isArray(d.skillIds)) setSkillIds(d.skillIds);
          if (Array.isArray(d.subagentIds)) setSubagentIds(d.subagentIds);
          if (d.subagentSettings && typeof d.subagentSettings === "object") {
            setSubagentSettings({ ...DEFAULT_SUBAGENT_SETTINGS, ...d.subagentSettings });
          }
          if (d.runLimits && typeof d.runLimits === "object") {
            setRunLimits({ ...DEFAULT_RUN_LIMITS, ...d.runLimits });
          }
          if (d.policies && typeof d.policies === "object") setPolicies(d.policies);
          hydratedKeyRef.current = draftKey;
          return;
        }
      } catch {
        // Ignore malformed localStorage draft
      }
    }

    if (assistantToEdit) {
      const provId = assistantToEdit.model?.provider_id || assistantToEdit.provider_id || "groq";
      const modelName = assistantToEdit.model?.model_name || assistantToEdit.model_name || "";
      const temp = assistantToEdit.model?.temperature ?? assistantToEdit.temperature ?? 0.7;
      const maskedKey = assistantToEdit.model?.api_key || assistantToEdit.masked_api_key;
      const baseUrl = assistantToEdit.model?.base_url || assistantToEdit.base_url;

      setName(assistantToEdit.name);
      setDescription(assistantToEdit.description || "");
      setAvatar(assistantToEdit.avatar || "bot");
      setSelectedProviderId(provId);
      setSelectedProviderConfigId(assistantToEdit.provider_config_id ?? null);
      setActiveModel(modelName);
      setTemperature(temp);
      setEnableReasoning(
        assistantToEdit.model?.enable_reasoning ?? assistantToEdit.enable_reasoning ?? false,
      );
      setReasoningEffort(
        assistantToEdit.model?.reasoning_effort ?? assistantToEdit.reasoning_effort ?? "medium",
      );
      setSystemPrompt(assistantToEdit.instructions || (assistantToEdit as any).system_prompt || "");
      setIsDefault(assistantToEdit.is_default || false);
      setVisibility(assistantToEdit.visibility || "private");
      setSharedGroupIds(assistantToEdit.shared_group_ids || []);
      setSharedUserIds(assistantToEdit.shared_user_ids || []);
      setKnowledge(assistantToEdit.knowledge || []);
      setTools(assistantToEdit.tools || []);
      setSkillIds(assistantToEdit.skill_ids || []);
      setSubagentIds(assistantToEdit.subagent_ids || []);
      setSubagentSettings(assistantToEdit.subagent_settings ?? DEFAULT_SUBAGENT_SETTINGS);
      setRunLimits(assistantToEdit.run_limits ?? DEFAULT_RUN_LIMITS);
      setPolicies((assistantToEdit.policies as Record<string, unknown>) || {});
      if (modelName) {
        setProviderModels((prev) => {
          const list = prev[provId] || [];
          if (!list.includes(modelName)) {
            return {
              ...prev,
              [provId]: [modelName, ...list],
            };
          }
          return prev;
        });
      }
      if (maskedKey) {
        setMaskedKeys((prev) => ({
          ...prev,
          [provId]: maskedKey,
        }));
        setHasApiKeys((prev) => ({
          ...prev,
          [provId]: true,
        }));
        setApiKeys((prev) => ({
          ...prev,
          [provId]: maskedKey,
        }));
      } else {
        setHasApiKeys((prev) => ({
          ...prev,
          [provId]: false,
        }));
        setApiKeys((prev) => ({
          ...prev,
          [provId]: "",
        }));
      }
      if (baseUrl) {
        setBaseUrls((prev) => ({
          ...prev,
          [provId]: baseUrl,
        }));
      }
    } else {
      setName("");
      setDescription("");
      setAvatar("bot");
      setIsDefault(false);
      setSelectedProviderConfigId(null);
      setVisibility("private");
      setSharedGroupIds([]);
      setSharedUserIds([]);
      setActiveModel("");
      setApiKeys({});
      setEnableReasoning(false);
      setReasoningEffort("medium");
      setSystemPrompt("");
      setKnowledge([]);
      setTools([]);
      setSkillIds([]);
      setSubagentIds([]);
      setSubagentSettings(DEFAULT_SUBAGENT_SETTINGS);
      setRunLimits(DEFAULT_RUN_LIMITS);
      setPolicies({});
    }
    hydratedKeyRef.current = draftKey;
  }, [assistantToEdit, draftKey]);

  // [Draft Persistence] Auto-save in-progress edits silently to localStorage
  useEffect(() => {
    if (typeof window === "undefined" || hydratedKeyRef.current !== draftKey) return;
    try {
      window.localStorage.setItem(
        draftKey,
        JSON.stringify({
          name,
          description,
          avatar,
          isDefault,
          visibility,
          sharedGroupIds,
          sharedUserIds,
          selectedProviderId,
          selectedProviderConfigId,
          activeModel,
          temperature,
          enableReasoning,
          reasoningEffort,
          systemPrompt,
          knowledge,
          tools,
          skillIds,
          subagentIds,
          subagentSettings,
          runLimits,
          policies,
        }),
      );
    } catch {
      // Ignore storage quota errors
    }
  }, [
    draftKey,
    name,
    description,
    avatar,
    isDefault,
    visibility,
    sharedGroupIds,
    sharedUserIds,
    selectedProviderId,
    selectedProviderConfigId,
    activeModel,
    temperature,
    enableReasoning,
    reasoningEffort,
    systemPrompt,
    knowledge,
    tools,
    skillIds,
    subagentIds,
    subagentSettings,
    runLimits,
    policies,
  ]);

  const clearDraft = useCallback(() => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(draftKey);
    }
  }, [draftKey]);

  const handleCancelAssistant = useCallback(() => {
    clearDraft();
    onNavigateToPlayground();
  }, [clearDraft, onNavigateToPlayground]);

  const currentProviderDef: ProviderDefinition =
    SUPPORTED_PROVIDERS.find((p) => p.id === selectedProviderId) || SUPPORTED_PROVIDERS[0];
  const currentModelList: string[] = providerModels[selectedProviderId] || [];

  const handleSelectProvider = (provId: string) => {
    setSelectedProviderId(provId);
    const modelsForProv = providerModels[provId] || [];
    setActiveModel(modelsForProv.length > 0 ? modelsForProv[0] : "");
  };

  const handleAddModel = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = newModelInput.trim();
    if (!trimmed) return;
    const currentList = providerModels[selectedProviderId] || [];
    if (currentList.includes(trimmed)) {
      setActiveModel(trimmed);
      setNewModelInput("");
      return;
    }
    const updatedList = [...currentList, trimmed];
    setProviderModels((prev) => ({ ...prev, [selectedProviderId]: updatedList }));
    setActiveModel(trimmed);
    setNewModelInput("");
  };

  const handleRemoveModel = (modelToRemove: string) => {
    const currentList = providerModels[selectedProviderId] || [];
    const updatedList = currentList.filter((m) => m !== modelToRemove);
    setProviderModels((prev) => ({ ...prev, [selectedProviderId]: updatedList }));
    if (activeModel === modelToRemove) {
      setActiveModel(updatedList[0] || "");
    }
  };

  const handleResetProviderModels = () => {
    setProviderModels((prev) => ({ ...prev, [selectedProviderId]: [] }));
    setActiveModel("");
  };

  const currentApiKey = apiKeys[selectedProviderId] || "";
  const setCurrentApiKey = (val: string) =>
    setApiKeys((prev) => ({ ...prev, [selectedProviderId]: val }));

  const currentBaseUrl =
    baseUrls[selectedProviderId] ||
    (selectedProviderId === "openrouter"
      ? "https://openrouter.ai/api/v1"
      : "http://localhost:11434/v1");
  const setCurrentBaseUrl = (val: string) =>
    setBaseUrls((prev) => ({ ...prev, [selectedProviderId]: val }));

  // [Submit Action] Handle Create vs Modify Agent; `afterSave` runs on the saved agent
  // (publishing) before leaving, and a failure there keeps the editor open with the message
  const handleSubmitAssistant = async (afterSave?: (agentId: string) => Promise<void>) => {
    const finalModelName = activeModel || currentModelList[0] || "";
    if (!name.trim()) {
      setValidationError("Please specify an Agent Name");
      return;
    }
    if (!finalModelName) {
      setValidationError("Please add and select at least one Model ID for this provider");
      return;
    }
    if (isSubagent && !description.trim()) {
      setValidationError("Describe when agents should delegate to this sub-agent");
      return;
    }
    setValidationError(null);
    setIsSubmitting(true);

    try {
      const rawKey = apiKeys[selectedProviderId]?.trim();
      const maskedKey = maskedKeys[selectedProviderId];
      const isCustomUrl = selectedProviderId === "custom" || selectedProviderId === "openrouter";
      const baseUrlInput = isCustomUrl ? baseUrls[selectedProviderId]?.trim() : undefined;

      // [Credential Guard] Distinguish between unchanged masked key, newly typed key, and cleared key
      let apiKeyToSubmit: string | undefined = undefined;
      if (rawKey !== undefined) {
        if (rawKey === maskedKey || (maskedKey && rawKey.includes("•"))) {
          // Key unchanged from masked representation: omit to preserve DB ciphertext
          apiKeyToSubmit = undefined;
        } else if (rawKey === "") {
          // Explicitly cleared by the user
          apiKeyToSubmit = "";
        } else {
          // New plaintext key entered
          apiKeyToSubmit = rawKey;
        }
      }

      const modelPayload = {
        provider_id: selectedProviderId,
        model_name: finalModelName,
        temperature,
        enable_reasoning: enableReasoning,
        reasoning_effort: reasoningEffort,
        base_url: baseUrlInput,
        api_key: apiKeyToSubmit || undefined,
      };

      let createdId: string | undefined;
      if (assistantToEdit && onUpdateAssistant) {
        await onUpdateAssistant(assistantToEdit.id, {
          name: name.trim(),
          description: description.trim(),
          avatar,
          instructions: systemPrompt.trim(),
          model: modelPayload,
          provider_config_id: selectedProviderId === "custom" ? selectedProviderConfigId : null,
          knowledge,
          tools,
          skill_ids: skillIds,
          ...(isSubagent
            ? { subagent_settings: subagentSettings }
            : { subagent_ids: subagentIds, run_limits: runLimits }),
          policies,
          is_default: isDefault,
          visibility,
          shared_group_ids: visibility === "shared" || visibility === "groups" ? sharedGroupIds : [],
          shared_user_ids: visibility === "shared" || visibility === "groups" ? sharedUserIds : [],
        });
      } else if (onCreateAssistant) {
        const created = await onCreateAssistant({
          name: name.trim(),
          description: description.trim(),
          avatar,
          instructions: systemPrompt.trim(),
          model: modelPayload,
          provider_config_id: selectedProviderId === "custom" ? selectedProviderConfigId : null,
          knowledge,
          tools,
          skill_ids: skillIds,
          ...(isSubagent
            ? { subagent_settings: subagentSettings }
            : { subagent_ids: subagentIds, run_limits: runLimits }),
          policies,
          is_default: isDefault,
          visibility,
          shared_group_ids: visibility === "shared" || visibility === "groups" ? sharedGroupIds : [],
          shared_user_ids: visibility === "shared" || visibility === "groups" ? sharedUserIds : [],
        });
        createdId = created ? created.id : undefined;
      }

      // [Playground Sync] Sub-agents are never chatted with, so they leave the playground as is
      if (!isSubagent) onSaveConfig({
        providerId: selectedProviderId,
        modelName: finalModelName,
        temperature,
        enableReasoning,
        reasoningEffort,
        systemPrompt: systemPrompt.trim(),
        baseUrl: baseUrlInput,
        availableModels: currentModelList,
      });

      clearDraft();
      // [Publish] Both "Save & publish" and "Create & publish" publish once the agent is saved
      const savedId = assistantToEdit?.id ?? createdId;
      if (afterSave && savedId) await afterSave(savedId);
      onNavigateToPlayground();
    } catch (err: any) {
      setValidationError(err.message || "Failed to save agent");
    } finally {
      setIsSubmitting(false);
    }
  };

  return {
    name,
    setName,
    description,
    setDescription,
    avatar,
    setAvatar,
    isDefault,
    setIsDefault,
    visibility,
    setVisibility,
    sharedGroupIds,
    setSharedGroupIds,
    sharedUserIds,
    setSharedUserIds,
    selectedProviderId,
    selectedProviderConfigId,
    setSelectedProviderConfigId,
    activeModel,
    temperature,
    enableReasoning,
    reasoningEffort,
    systemPrompt,
    knowledge,
    setKnowledge,
    tools,
    setTools,
    skillIds,
    setSkillIds,
    subagentIds,
    setSubagentIds,
    subagentSettings,
    setSubagentSettings,
    runLimits,
    setRunLimits,
    policies,
    setPolicies,
    currentApiKey,
    setCurrentApiKey,
    currentBaseUrl,
    setCurrentBaseUrl,
    maskedKeys,
    hasApiKeys,
    currentProviderDef,
    currentModelList,
    newModelInput,
    isSubmitting,
    validationError,
    setTemperature,
    setEnableReasoning,
    setReasoningEffort,
    setSystemPrompt,
    setNewModelInput,
    setActiveModel,
    handleSelectProvider,
    handleAddModel,
    handleRemoveModel,
    handleResetProviderModels,
    handleSubmitAssistant,
    handleCancelAssistant,
    clearDraft,
  };
}
