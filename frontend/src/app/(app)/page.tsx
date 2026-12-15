"use client";

/**
 * Enterprise AI Agent Platform - Main Application Shell.
 * Orchestrator integrating global Header, Sidebar, Command Palette,
 * Dashboard, Multi-Assistant Catalog, and the conversational Agent Playground.
 */

import React, { useState, useEffect } from "react";
import { Sidebar, NavTabId } from "@/components/Sidebar";
import { Header } from "@/components/Header";
import { CommandPalette } from "@/components/CommandPalette";
import { DashboardView } from "@/components/dashboard/DashboardView";
import { MemberHome } from "@/components/dashboard/MemberHome";
import { ContextToggleButton, ConversationContextPanel } from "@/components/conversation-context";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { TAB_PERMISSIONS, useNavAccess } from "@/hooks/useNavAccess";
import { AgentConfigView } from "@/components/AgentConfigView";
import { Button } from "@/components/ui/button";
import { PRESET_PROVIDERS, ModelConfigState } from "@/types/chat";
import { Agent } from "@/types/agent";
import { useChatSession } from "@/hooks/useChatSession";
import { useAgents } from "@/hooks/useAgents";
import { AssistantsListView as AgentsListView, AssistantPickerModal as AgentPickerModal } from "@/components/assistants";
import { McpConfigView } from "@/components/mcp";
import { ModelsConfigView } from "@/components/models";
import { BuiltinToolsView } from "@/components/tools";
import { PublicEntry } from "@/components/landing";
import { WorkspaceSettingsView } from "@/components/workspace";
import { SkillsView } from "@/components/skills";
import { SubagentsView } from "@/components/subagents";
import { EvaluationsView } from "@/components/evals";
import { WorkflowsView } from "@/components/workflows";
import { ProfileView } from "@/components/profile";
import { ObservabilityAccessGuard, TracesView, UsageView } from "@/components/observability";
import { useAuth } from "@/contexts/AuthContext";
import { acceptWorkspaceInvitation } from "@/lib/api";
import { toast } from "@/components/ui/toast";
import {
  EngineSubBar,
  ChatPlaygroundView,
  ModulePlaceholderView,
  SwitchAgentDialog,
} from "@/components/playground";

export default function EnterpriseAppPage() {
  const { user, activeWorkspaceId, isLoading } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTabId>("home");

  if (isLoading) {
    return (
      <div className="h-screen w-screen flex items-center justify-center bg-zinc-50 text-xs text-zinc-500">
        Loading workspace...
      </div>
    );
  }

  if (!user) {
    // [Public] Signed-out visitors get the landing page; auth forms open from it or from links
    return <PublicEntry />;
  }

  return (
    <AuthenticatedAppShell
      key={activeWorkspaceId ?? "default"}
      activeTab={activeTab}
      setActiveTab={setActiveTab}
    />
  );
}

function AuthenticatedAppShell({
  activeTab,
  setActiveTab,
}: {
  activeTab: NavTabId;
  setActiveTab: React.Dispatch<React.SetStateAction<NavTabId>>;
}) {
  const { refreshProfile, switchWorkspace } = useAuth();
  const { canBuild, canOpen } = useNavAccess();

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const inviteToken = params.get("invite_token");
    if (!inviteToken) return;

    window.history.replaceState({}, "", window.location.pathname);
    acceptWorkspaceInvitation(inviteToken)
      .then(async (joined) => {
        await refreshProfile();
        await switchWorkspace(joined.id);
        toast.add({
          title: "Workspace rejoint",
          description: `Vous avez rejoint '${joined.name}' (${joined.role}).`,
          variant: "success",
        });
      })
      .catch((err) => {
        toast.add({
          title: "Invitation invalide",
          description: err instanceof Error ? err.message : "Impossible d'accepter l'invitation.",
          variant: "destructive",
        });
      });
  }, [refreshProfile, switchWorkspace]);
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isAgentPickerOpen, setIsAgentPickerOpen] = useState(false);
  const [isContextOpen, setIsContextOpen] = useState(false);
  // [One Agent] Agent picked while a conversation is open, waiting for the user's confirmation
  const [pendingAgentSwitch, setPendingAgentSwitch] = useState<Agent | null>(null);
  const [agentsViewMode, setAgentsViewMode] = useState<"list" | "config">("list");
  const [returnToAgentConfig, setReturnToAgentConfig] = useState(false);

  const [modelConfig, setModelConfig] = useState<ModelConfigState>({
    providerId: PRESET_PROVIDERS[0].id,
    modelName: PRESET_PROVIDERS[0].defaultModel,
    temperature: 0.7,
    reasoningEffort: "medium",
    availableModels: [],
  });

  // [Multi-Agent] Hook managing custom AI agents
  const handleSyncModelConfig = React.useCallback((cfg: Partial<ModelConfigState>) => {
    setModelConfig((prev) => ({
      ...prev,
      ...cfg,
    }));
  }, []);

  const {
    agents,
    activeAgent,
    agentToEdit,
    setAgentToEdit,
    isLoading: isLoadingAgents,
    selectAgent,
    selectAgentById,
    createAgent,
    updateAgent,
    refreshAgent,
    deleteAgent,
  } = useAgents({
    onSyncModelConfig: handleSyncModelConfig,
  });

  /**
   * Navigates from the sidebar. Choosing "Agents" always lands on the catalog, even from
   * the agent editor, since the editor has no other way back except its own button.
   */
  const handleSelectTab = (tab: NavTabId) => {
    if (tab === "agents") setAgentsViewMode("list");
    setActiveTab(tab);
  };

  const handleOpenConfigForNew = () => {
    setAgentToEdit(null);
    setActiveTab("agents");
    setAgentsViewMode("config");
  };

  const handleOpenConfigForEdit = (agent: Agent) => {
    setAgentToEdit(agent);
    setActiveTab("agents");
    setAgentsViewMode("config");
  };

  const handleUpdateModelConfig = (updatedConfig: ModelConfigState) => {
    setModelConfig(updatedConfig);
    if (typeof window !== "undefined") {
      localStorage.setItem("active_provider_id", updatedConfig.providerId);
      localStorage.setItem("active_model_name", updatedConfig.modelName);
      localStorage.setItem("active_temperature", updatedConfig.temperature.toString());
      if (updatedConfig.systemPrompt !== undefined) {
        localStorage.setItem("active_system_prompt", updatedConfig.systemPrompt);
      }
    }
  };

  const {
    sessions,
    currentSessionId,
    messages,
    isLoadingSessions,
    isLoadingMessages,
    isStreaming,
    pendingApproval,
    isResolvingApproval,
    pendingAttachments,
    isUploadingAttachment,
    handleSelectSession,
    handleNewSession,
    handleDeleteSession,
    handleSendMessage,
    handleStopStreaming,
    handleRetryLastMessage,
    handleEditMessage,
    handleApprovalDecision,
    handleAttachFiles,
    handleRemoveAttachment,
  } = useChatSession({
    modelConfig,
    activeAssistantId: activeAgent?.id,
    onSessionSelected: () => {
      setActiveTab("chat");
    },
    onAssistantMatched: (matchedAgentId) => {
      selectAgentById(matchedAgentId);
    },
  });

  const handleChatWithAgent = (agent: Agent) => {
    selectAgent(agent);
    setActiveTab("chat");
    handleNewSession(`Chat with ${agent.name}`, agent.id);
  };

  // Keyboard shortcut listener for Command Palette (⌘K / Ctrl+K)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setIsCommandPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-white text-zinc-900 font-sans">
      {isSidebarOpen && (
        <Sidebar
          activeTab={activeTab}
          onSelectTab={handleSelectTab}
          sessions={sessions}
          currentSessionId={currentSessionId}
          onSelectSession={handleSelectSession}
          onNewSession={() => handleNewSession("New Conversation", activeAgent?.id)}
          onDeleteSession={handleDeleteSession}
          isLoadingSessions={isLoadingSessions}
          onOpenSettings={() => setActiveTab("settings")}
          onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
          onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
        />
      )}

      <main className="flex-1 flex flex-col h-full overflow-hidden bg-white relative">
        <Header
          isSidebarOpen={isSidebarOpen}
          onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
          onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
          onOpenSettings={() => setActiveTab("settings")}
          onOpenAgentBuilder={() => setActiveTab("agents")}
          modelConfig={modelConfig}
        />

        {/* 1. Dashboard View */}
        <div className={activeTab === "home" ? "flex-1 flex flex-col h-full overflow-hidden" : "hidden"}>
          {canBuild ? (
            <DashboardView
              agents={agents}
              onNavigate={(tab) => setActiveTab(tab)}
              onOpenAgentBuilder={() => setActiveTab("agents")}
              onOpenSettings={handleOpenConfigForNew}
              onLaunchAgentChat={() => {
                setActiveTab("chat");
                handleNewSession("New Conversation", activeAgent?.id);
              }}
            />
          ) : (
            <MemberHome agents={agents} isLoading={isLoadingAgents} onChatWithAgent={handleChatWithAgent} />
          )}
        </div>

        {/* 2. Interactive Chat Playground */}
        <div className={activeTab === "chat" ? "flex-1 flex flex-col h-full overflow-hidden bg-white" : "hidden"}>
          <PermissionGuard permission={TAB_PERMISSIONS.chat} feature="Conversations with agents">
            <EngineSubBar
              modelConfig={modelConfig}
              leading={<ContextToggleButton isOpen={isContextOpen} onToggle={() => setIsContextOpen((v) => !v)} />}
              onToggleViewMode={
                canBuild
                  ? () => {
                      if (activeAgent) {
                        handleOpenConfigForEdit(activeAgent);
                      } else {
                        handleOpenConfigForNew();
                      }
                    }
                  : undefined
              }
            />
            <div className="flex flex-1 min-h-0">
              <div className="flex flex-1 min-w-0 flex-col">
                <ChatPlaygroundView
                  messages={messages}
                  isLoadingMessages={isLoadingMessages}
                  isStreaming={isStreaming}
                  pendingApproval={pendingApproval}
                  isResolvingApproval={isResolvingApproval}
                  onApprovalDecision={handleApprovalDecision}
                  pendingAttachments={pendingAttachments}
                  isUploadingAttachment={isUploadingAttachment}
                  onAttachFiles={handleAttachFiles}
                  onRemoveAttachment={handleRemoveAttachment}
                  onSendMessage={handleSendMessage}
                  onStopStreaming={handleStopStreaming}
                  onRetryLastMessage={handleRetryLastMessage}
                  onEditMessage={handleEditMessage}
                  onOpenAssistantPicker={() => setIsAgentPickerOpen(true)}
                  activeAssistantName={activeAgent?.name}
                  activeAssistantDescription={activeAgent?.description}
              isAgentUnpublished={Boolean(activeAgent && !activeAgent.active_version_id)}
                  agentId={activeAgent?.id ?? null}
                  enableReasoning={Boolean(modelConfig.enableReasoning)}
                  reasoningEffort={modelConfig.reasoningEffort ?? "medium"}
                  onReasoningEffortChange={(effort) =>
                    handleUpdateModelConfig({ ...modelConfig, reasoningEffort: effort })
                  }
                />
              </div>
              {isContextOpen && (
                <ConversationContextPanel
                  sessionId={currentSessionId}
                  isStreaming={isStreaming}
                  onClose={() => setIsContextOpen(false)}
                />
              )}
            </div>
          </PermissionGuard>
        </div>

        {/* 3. Agents Catalog & Agent Config View */}
        <div className={activeTab === "agents" ? "flex-1 flex flex-col h-full overflow-hidden" : "hidden"}>
          {agentsViewMode === "config" && canBuild ? (
            <AgentConfigView
              config={modelConfig}
              assistantToEdit={agentToEdit}
              onSaveConfig={handleUpdateModelConfig}
              onNavigateToPlayground={() => setAgentsViewMode("list")}
              onCreateAssistant={createAgent}
              onUpdateAssistant={updateAgent}
              onVersionsChanged={refreshAgent}
              onOpenEvaluations={() => setActiveTab("evaluations")}
              onOpenModelsConfig={
                canOpen("models")
                  ? () => {
                      setReturnToAgentConfig(true);
                      setActiveTab("models");
                    }
                  : undefined
              }
              onOpenSkills={() => setActiveTab("skills")}
              onOpenSubagents={() => setActiveTab("subagents")}
            />
          ) : (
            <AgentsListView
              assistants={agents}
              activeAssistantId={activeAgent?.id}
              onSelectAssistant={selectAgent}
              onCreateAssistant={handleOpenConfigForNew}
              onEditAssistant={handleOpenConfigForEdit}
              onDeleteAssistant={(agent) => deleteAgent(agent.id)}
              onChatWithAssistant={handleChatWithAgent}
              isLoading={isLoadingAgents}
            />
          )}
        </div>

        {/* 3b. Sub-agents: specialists that chat agents delegate tasks to */}
        {activeTab === "subagents" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.subagents} feature="Sub-agents">
              <SubagentsView
                config={modelConfig}
                onOpenModelsConfig={canOpen("models") ? () => setActiveTab("models") : undefined}
                onOpenSkills={() => setActiveTab("skills")}
              />
            </PermissionGuard>
          </div>
        )}

        {/* 3c. Evaluations: golden datasets, runs and regressions per agent */}
        {activeTab === "evaluations" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.evaluations} feature="Evaluations">
              <EvaluationsView agents={agents.map((agent) => ({ id: agent.id, name: agent.name }))} />
            </PermissionGuard>
          </div>
        )}

        {/* 3d. Workflows: agent chains drawn on a canvas, and their runs */}
        {activeTab === "workflows" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.workflows} feature="Workflows">
              <WorkflowsView
                agents={agents.map((agent) => ({
                  id: agent.id,
                  name: agent.name,
                  avatar: agent.avatar,
                  published: Boolean(agent.active_version_id),
                }))}
                onOpenAgents={() => setActiveTab("agents")}
              />
            </PermissionGuard>
          </div>
        )}

        {/* 4. MCP Servers Configuration View */}
        {activeTab === "mcp" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.mcp} feature="MCP servers">
              <McpConfigView activeAgent={activeAgent} />
            </PermissionGuard>
          </div>
        )}

        {/* 5. Native Built-in Tools View */}
        {activeTab === "tools" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.tools} feature="Built-in tools">
              <BuiltinToolsView />
            </PermissionGuard>
          </div>
        )}

        {/* 5b. Models & Providers Configuration View */}
        {activeTab === "models" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.models} feature="Model providers">
              <ModelsConfigView
                onBackToAgentConfig={
                  returnToAgentConfig
                    ? () => {
                        setReturnToAgentConfig(false);
                        setActiveTab("agents");
                        setAgentsViewMode("config");
                      }
                    : undefined
                }
              />
            </PermissionGuard>
          </div>
        )}

        {/* 5c. Skills library: reusable instructions agents load on demand */}
        {activeTab === "skills" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <PermissionGuard permission={TAB_PERMISSIONS.skills} feature="Skills">
              <SkillsView />
            </PermissionGuard>
          </div>
        )}

        {/* 6. Workspace Settings, Members, API Keys & Audit Logs */}
        {activeTab === "settings" && (
          <div className="flex-1 overflow-y-auto h-full">
            <WorkspaceSettingsView />
          </div>
        )}

        {/* 6b. Authenticated User Profile */}
        {activeTab === "profile" && (
          <div className="flex-1 overflow-y-auto h-full">
            <ProfileView onOpenSettings={() => setActiveTab("settings")} />
          </div>
        )}

        {activeTab === "usage" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <ObservabilityAccessGuard>
              <UsageView />
            </ObservabilityAccessGuard>
          </div>
        )}

        {activeTab === "logs" && (
          <div className="flex-1 flex flex-col h-full overflow-hidden">
            <ObservabilityAccessGuard>
              <TracesView />
            </ObservabilityAccessGuard>
          </div>
        )}

        {/* 7. Placeholder Views for Other Modules */}
        {activeTab !== "home" &&
          activeTab !== "usage" &&
          activeTab !== "logs" &&
          activeTab !== "chat" &&
          activeTab !== "agents" &&
          activeTab !== "subagents" &&
          activeTab !== "evaluations" &&
          activeTab !== "workflows" &&
          activeTab !== "mcp" &&
          activeTab !== "tools" &&
          activeTab !== "models" &&
          activeTab !== "settings" &&
          activeTab !== "skills" &&
          activeTab !== "profile" && (
            <PermissionGuard permission={TAB_PERMISSIONS[activeTab]} feature="These pages">
              <ModulePlaceholderView
                activeTab={activeTab}
                onNavigateHome={() => setActiveTab("home")}
                onNavigatePlayground={() => setActiveTab("chat")}
              />
            </PermissionGuard>
          )}
      </main>

      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        onNavigate={(tab) => setActiveTab(tab as NavTabId)}
        onOpenSettings={handleOpenConfigForNew}
        onOpenAgentBuilder={() => setActiveTab("agents")}
      />

      <AgentPickerModal
        isOpen={isAgentPickerOpen}
        onClose={() => setIsAgentPickerOpen(false)}
        assistants={agents}
        activeAssistantId={activeAgent?.id}
        onSelectAssistant={(agent) => {
          setIsAgentPickerOpen(false);
          if (agent.id === activeAgent?.id) return;
          // [One Agent] A started conversation keeps its agent; another one needs a new conversation
          if (currentSessionId && messages.length > 0) {
            setPendingAgentSwitch(agent);
            return;
          }
          selectAgent(agent);
        }}
        onCreateNewAssistant={canBuild ? handleOpenConfigForNew : undefined}
      />

      <SwitchAgentDialog
        nextAgentName={pendingAgentSwitch?.name ?? null}
        currentAgentName={activeAgent?.name}
        onCancel={() => setPendingAgentSwitch(null)}
        onConfirm={() => {
          if (pendingAgentSwitch) {
            selectAgent(pendingAgentSwitch);
            void handleNewSession();
          }
          setPendingAgentSwitch(null);
        }}
      />
    </div>
  );
}
