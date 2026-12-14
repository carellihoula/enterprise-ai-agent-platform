'use client';

/**
 * CommandPalette component implementing quick navigation and action dispatching (⌘K / Ctrl+K)
 * using cmdk and shadcn/ui dialog primitives.
 */

import React, { useEffect, useState } from 'react';
import { Command } from 'cmdk';
import { Dialog, DialogContent } from '@/components/ui/dialog';
import type { NavTabId } from '@/components/sidebar/types';
import { useNavAccess } from '@/hooks/useNavAccess';
import {
  Bot,
  Brain,
  Cpu,
  FileCode,
  FolderGit2,
  Home,
  Network,
  Plus,
  Search,
  Settings,
  Sparkles,
  Workflow,
  Wrench,
} from 'lucide-react';

/** Pages the palette can open; each is shown only to roles allowed to open it. */
const NAV_COMMANDS: { tab: NavTabId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { tab: "home", label: "Dashboard (Home)", icon: Home },
  { tab: "agents", label: "AI Agents", icon: Bot },
  { tab: "workflows", label: "Workflows & Multi-Agent", icon: Workflow },
  { tab: "tools", label: "Tools & APIs", icon: Wrench },
  { tab: "mcp", label: "MCP Servers", icon: Network },
  { tab: "models", label: "Models & Providers", icon: Cpu },
];

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onNavigate: (section: string) => void;
  onOpenSettings: () => void;
  onOpenAgentBuilder: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  onNavigate,
  onOpenSettings,
  onOpenAgentBuilder,
}) => {
  const { canOpen, canBuild } = useNavAccess();
  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-xl p-0 overflow-hidden bg-white border border-zinc-200 shadow-xl rounded-xl">
        <Command className="flex flex-col w-full text-zinc-900">
          <div className="flex items-center px-4 border-b border-zinc-200 gap-2.5">
            <Search className="w-4 h-4 text-zinc-400 shrink-0" />
            <Command.Input
              placeholder="Search agents, workflows, knowledge, models, or actions... (⌘K)"
              className="w-full py-3 text-xs bg-transparent focus:outline-none placeholder:text-zinc-400 font-sans"
            />
          </div>

          <Command.List className="max-h-80 overflow-y-auto p-2 space-y-1 text-xs">
            <Command.Empty className="p-4 text-center text-xs text-zinc-400">
              No matching results found.
            </Command.Empty>

            {/* Quick Actions Group: building actions only */}
            {canBuild && (
            <Command.Group heading="Quick Actions" className="px-2 py-1 text-[12px] font-semibold text-zinc-400 uppercase tracking-wider">
              <Command.Item
                onSelect={() => {
                  onClose();
                  onOpenAgentBuilder();
                }}
                className="flex items-center gap-2.5 px-3 py-2 rounded-md cursor-pointer hover:bg-zinc-100 aria-selected:bg-zinc-100 aria-selected:text-zinc-900 transition-colors"
              >
                <div className="p-1 bg-zinc-900 rounded-md text-white">
                  <Plus className="w-3.5 h-3.5" />
                </div>
                <span className="font-medium text-zinc-800">Create new AI Agent</span>
              </Command.Item>

              <Command.Item
                onSelect={() => {
                  onClose();
                  onOpenSettings();
                }}
                className="flex items-center gap-2.5 px-3 py-2 rounded-md cursor-pointer hover:bg-zinc-100 aria-selected:bg-zinc-100 aria-selected:text-zinc-900 transition-colors"
              >
                <div className="p-1 bg-zinc-100 border border-zinc-200 rounded-md text-zinc-700">
                  <Settings className="w-3.5 h-3.5" />
                </div>
                <span className="font-medium text-zinc-800">Configure Model Providers & Credentials</span>
              </Command.Item>
            </Command.Group>
            )}

            {/* Workspace Navigation Group */}
            <Command.Group heading="Workspace Navigation" className="px-2 py-1 text-[12px] font-semibold text-zinc-400 uppercase tracking-wider">
              {NAV_COMMANDS.filter((command) => canOpen(command.tab)).map(({ tab, label, icon: Icon }) => (
                <Command.Item
                  key={tab}
                  onSelect={() => {
                    onClose();
                    onNavigate(tab);
                  }}
                  className="flex items-center gap-2.5 px-3 py-2 rounded-md cursor-pointer hover:bg-zinc-100 aria-selected:bg-zinc-100 aria-selected:text-zinc-900 transition-colors"
                >
                  <Icon className="w-3.5 h-3.5 text-zinc-700" />
                  <span>{label}</span>
                </Command.Item>
              ))}
            </Command.Group>
          </Command.List>

          <div className="px-4 py-2 border-t border-zinc-100 bg-zinc-50 flex items-center justify-between text-[12px] text-zinc-400">
            <span>Navigation: <kbd className="font-mono bg-white border border-zinc-200 px-1 py-0.5 rounded">↑</kbd> <kbd className="font-mono bg-white border border-zinc-200 px-1 py-0.5 rounded">↓</kbd></span>
            <span>Select: <kbd className="font-mono bg-white border border-zinc-200 px-1.5 py-0.5 rounded">↵ Enter</kbd></span>
          </div>
        </Command>
      </DialogContent>
    </Dialog>
  );
};
