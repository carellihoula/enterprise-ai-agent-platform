"use client";

/**
 * AssistantConfigView orchestrator component.
 * Unified view for creating and modifying AI assistants, configuring provider credentials,
 * dynamic model lists, generation temperature, and system instructions.
 */

import React, { useState } from "react";
import { Alert } from "@/components/ui/alert";
import { PublishDialog, VersionStatusBadge, VersionsPanel } from "@/components/agent-versions";
import { AgentEvalsPanel } from "@/components/evals/AgentEvalsPanel";
import { useAgentVersions, usePublishAgent } from "@/hooks/useAgentVersions";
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
  ConfigFooter,
  EditorTabs,
  type EditorTab,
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
  onVersionsChanged,
  onOpenEvaluations,
}) => {
  const isSubagent = kind === "subagent";
  const editingId = assistantToEdit?.id ?? null;
  const [tab, setTab] = useState<EditorTab>("config");
  const [isPublishOpen, setIsPublishOpen] = useState(false);
  const versions = useAgentVersions(editingId);
  const publishSaved = usePublishAgent(onVersionsChanged);
  const nextVersionNumber = (versions.data?.versions[0]?.number ?? 0) + 1;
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
    clearDraft,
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
          status={
            assistantToEdit && (
              <VersionStatusBadge
                activeVersionNumber={assistantToEdit.active_version_number}
                hasUnpublishedChanges={assistantToEdit.has_unpublished_changes}
              />
            )
          }
        />

        {editingId && (
          <EditorTabs
            tab={tab}
            onChange={setTab}
            versionCount={versions.data?.versions.length}
            showEvaluations={Boolean(onOpenEvaluations)}
          />
        )}

        {editingId && tab === "evaluations" && onOpenEvaluations ? (
          <AgentEvalsPanel agentId={editingId} onOpenEvaluations={onOpenEvaluations} />
        ) : editingId && tab === "versions" ? (
          <VersionsPanel
            agentId={editingId}
            entityLabel={isSubagent ? "Sub-agent" : "Agent"}
            onAgentChanged={onVersionsChanged}
            onDraftReplaced={async () => {
              // [Rehydrate] Drop unsaved form edits so the form reloads the restored draft
              clearDraft();
            }}
          />
        ) : (
          <>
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

          <ConfigFooter
            isEditing={!!assistantToEdit}
            isSubagent={isSubagent}
            isSubmitting={isSubmitting}
            canSave={canSaveAgent}
            savesDraft={Boolean(assistantToEdit?.active_version_id)}
            onCancel={handleCancelAssistant}
            onSave={() => handleSubmitAssistant()}
            onSaveAndPublish={editingId ? () => setIsPublishOpen(true) : undefined}
            onCreateAndPublish={
              !editingId && !isSubagent
                ? () => handleSubmitAssistant((id) => publishSaved(id, "First version"))
                : undefined
            }
          />
          </>
        )}

        <PublishDialog
          open={isPublishOpen}
          onOpenChange={setIsPublishOpen}
          nextNumber={nextVersionNumber}
          savesFormFirst
          isPublishing={isSubmitting}
          agentId={editingId}
          onPublish={(note) => {
            setIsPublishOpen(false);
            handleSubmitAssistant((id) => publishSaved(id, note));
          }}
        />
      </div>
    </div>
  );
};
