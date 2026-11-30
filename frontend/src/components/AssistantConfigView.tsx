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
  ProviderCredentials,
  ModelListManager,
  TemperatureSlider,
  ReasoningToggle,
  SystemPromptEditor,
  ToolsEditor,
  PoliciesEditor,
  AgentVisibilitySelector,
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
}) => {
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
    activeModel,
    temperature,
    enableReasoning,
    reasoningEffort,
    systemPrompt,
    knowledge,
    setKnowledge,
    tools,
    setTools,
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
  } = useAssistantConfig({
    config,
    assistantToEdit,
    onSaveConfig,
    onNavigateToPlayground,
    onCreateAssistant,
    onUpdateAssistant,
  });

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <ConfigHeader
          isEditing={!!assistantToEdit}
          assistantName={assistantToEdit?.name}
          onNavigateToPlayground={onNavigateToPlayground}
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
        />

        {/* 1b. Agent Access & Sharing (private / shared / workspace_public) */}
        <AgentVisibilitySelector
          visibility={visibility}
          setVisibility={setVisibility}
          sharedGroupIds={sharedGroupIds}
          setSharedGroupIds={setSharedGroupIds}
          sharedUserIds={sharedUserIds}
          setSharedUserIds={setSharedUserIds}
        />

        {/* 2. Provider Selection */}
        <ProviderSelector
          selectedProviderId={selectedProviderId}
          onSelectProvider={handleSelectProvider}
        />

        {/* 3. Provider Credentials */}
        <ProviderCredentials
          currentProviderDef={currentProviderDef}
          apiKey={currentApiKey}
          setApiKey={setCurrentApiKey}
          baseUrl={currentBaseUrl}
          setBaseUrl={setCurrentBaseUrl}
          maskedKey={maskedKeys[currentProviderDef.id]}
          hasApiKey={hasApiKeys[currentProviderDef.id]}
        />

        {/* 4. Model Catalog */}
        <ModelListManager
          currentProviderDef={currentProviderDef}
          currentModelList={currentModelList}
          activeModel={activeModel}
          newModelInput={newModelInput}
          setNewModelInput={setNewModelInput}
          onSetActiveModel={setActiveModel}
          onAddModel={handleAddModel}
          onRemoveModel={handleRemoveModel}
          onResetProviderModels={handleResetProviderModels}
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
            onClick={onNavigateToPlayground}
            className="text-xs rounded-md border-zinc-200 text-zinc-700 hover:bg-zinc-50 shadow-none px-4 py-1.5"
          >
            Cancel
          </Button>

          <Button
            size="sm"
            disabled={isSubmitting}
            onClick={handleSubmitAssistant}
            className="bg-zinc-900 hover:bg-zinc-800 text-white text-xs rounded-md font-medium px-4 py-1.5 gap-1.5 shadow-none transition-colors"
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
                : "Create Agent"}
            </span>
          </Button>
        </div>
      </div>
    </div>
  );
};
