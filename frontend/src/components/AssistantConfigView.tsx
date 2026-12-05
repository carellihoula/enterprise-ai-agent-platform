"use client";

/**
 * AssistantConfigView orchestrator component.
 * Unified view for creating and modifying AI assistants, configuring provider credentials,
 * dynamic model lists, generation temperature, and system instructions.
 */

import React from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Plus, Check, Loader2 } from "lucide-react";
import {
  SUPPORTED_PROVIDERS,
  AssistantConfigViewProps,
  ConfigHeader,
  AssistantIdentityEditor,
  ProviderSelector,
  AgentModelSelector,
  TemperatureSlider,
  ReasoningToggle,
  SystemPromptEditor,
  ToolsEditor,
  PoliciesEditor,
  AgentVisibilitySelector,
  KnowledgeSection,
  SkillsSection,
  SubagentsSection,
  SubagentSettingsEditor,
  RunLimitsEditor,
} from "./assistant-config";
import { useAssistantConfig } from "./assistant-config/useAssistantConfig";

export { SUPPORTED_PROVIDERS };
export type { ProviderDefinition } from "./assistant-config";

export const AssistantConfigView: React.FC<AssistantConfigViewProps> = ({
  config,
  assistantToEdit,
  onSaveConfig,
  onNavigateToPlayground,
  onCreateAssistant,
  onUpdateAssistant,
  onOpenModelsConfig,
  onOpenSkills,
  onOpenSubagents,
  kind = "agent",
}) => {
  const isSubagent = kind === "subagent";
  const {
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
  } = useAssistantConfig({
    config,
    assistantToEdit,
    onSaveConfig,
    onNavigateToPlayground,
    onCreateAssistant,
    onUpdateAssistant,
    kind,
  });

  const canSaveAgent =
    name.trim().length > 0 &&
    activeModel.trim().length > 0 &&
    (selectedProviderId !== "custom" || Boolean(selectedProviderConfigId)) &&
    (!isSubagent || description.trim().length > 0);

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <ConfigHeader
          isEditing={!!assistantToEdit}
          assistantName={assistantToEdit?.name}
          onNavigateToPlayground={onNavigateToPlayground}
          entityLabel={isSubagent ? "Sub-agent" : "Agent"}
          backLabel={isSubagent ? "Back to Sub-agents" : "Back to Agents"}
        />

        {validationError && (
          <Alert variant="destructive" className="py-2.5 px-4 text-xs font-medium">
            {validationError}
          </Alert>
        )}

        {/* 1. Assistant Identity: Name, Description, Avatar, Default flag */}
        <AssistantIdentityEditor
          name={name}
          setName={setName}
          description={description}
          setDescription={setDescription}
          avatar={avatar}
          setAvatar={setAvatar}
          isDefault={isDefault}
          setIsDefault={setIsDefault}
          isSubagent={isSubagent}
        />

        {/* 1b. Agent Access & Sharing; sub-agents are usable by every workspace member */}
        {!isSubagent && (
          <AgentVisibilitySelector
            visibility={visibility}
            setVisibility={setVisibility}
            sharedGroupIds={sharedGroupIds}
            setSharedGroupIds={setSharedGroupIds}
            sharedUserIds={sharedUserIds}
            setSharedUserIds={setSharedUserIds}
          />
        )}

        {/* 2. Provider Selection */}
        <ProviderSelector
          selectedProviderId={selectedProviderId}
          onSelectProvider={handleSelectProvider}
        />

        {/* 3. Model Selection (configured in Models menu) */}
        <AgentModelSelector
          selectedProviderId={selectedProviderId}
          selectedProviderConfigId={selectedProviderConfigId}
          onSelectProviderConfigId={setSelectedProviderConfigId}
          activeModel={activeModel}
          onSelectModel={setActiveModel}
          onOpenModelsConfig={onOpenModelsConfig}
        />

        {/* 5. Temperature Hyperparameter */}
        <TemperatureSlider
          temperature={temperature}
          onTemperatureChange={setTemperature}
        />

        {/* 5b. Native Reasoning Toggle & Default Effort */}
        <ReasoningToggle
          enabled={enableReasoning}
          onChange={setEnableReasoning}
          effort={reasoningEffort}
          onEffortChange={setReasoningEffort}
        />

        {/* 6. System Instructions */}
        <SystemPromptEditor
          systemPrompt={systemPrompt}
          onSystemPromptChange={setSystemPrompt}
        />

        {/* 7. Tools & Actions (including RAG, SQL, MCP, Builtin) */}
        <ToolsEditor
          tools={tools}
          onChange={setTools}
        />

        {/* 7a. Skills the agent loads on demand */}
        <SkillsSection skillIds={skillIds} onChange={setSkillIds} onOpenSkills={onOpenSkills} />

        {/* 7a-bis. Sub-agents for chat agents (one level only), run limits for sub-agents */}
        {isSubagent ? (
          <SubagentSettingsEditor settings={subagentSettings} onChange={setSubagentSettings} />
        ) : (
          <>
            <SubagentsSection
              subagentIds={subagentIds}
              onChange={setSubagentIds}
              onOpenSubagents={onOpenSubagents}
            />
            <RunLimitsEditor limits={runLimits} onChange={setRunLimits} />
          </>
        )}

        {/* 7b. Knowledge base files searched by the agent (RAG) */}
        <KnowledgeSection
          agentId={assistantToEdit?.id ?? null}
          onOpenModelsConfig={onOpenModelsConfig}
        />

        {/* 8. Governance & Policies */}
        <PoliciesEditor
          policies={policies}
          onChange={setPolicies}
        />

        {/* Bottom Actions Footer */}
        <div className="flex items-center justify-end gap-2.5 pt-4 pb-12">
          <Button
            variant="outline"
            size="sm"
            onClick={handleCancelAssistant}
            className="text-xs rounded-md border-zinc-200 text-zinc-700 hover:bg-zinc-50 shadow-none px-4 py-1.5"
          >
            Cancel
          </Button>

          <Button
            size="sm"
            disabled={isSubmitting || !canSaveAgent}
            onClick={handleSubmitAssistant}
            className="bg-zinc-900 hover:bg-zinc-800 text-white text-xs rounded-md font-medium px-4 py-1.5 gap-1.5 shadow-none transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {isSubmitting ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-white" />
            ) : assistantToEdit ? (
              <Check className="w-3.5 h-3.5 text-white" />
            ) : (
              <Plus className="w-3.5 h-3.5 text-white" />
            )}
            <span>
              {isSubmitting
                ? "Saving..."
                : assistantToEdit
                ? "Save Changes"
                : isSubagent
                ? "Create Sub-agent"
                : "Create Agent"}
            </span>
          </Button>
        </div>
      </div>
    </div>
  );
};
