import React from "react";
import { Label } from "@/components/ui/label";
import { AvatarPicker } from "@/components/agent-avatar";

interface AssistantIdentityEditorProps {
  name: string;
  setName: (name: string) => void;
  description: string;
  setDescription: (desc: string) => void;
  avatar: string;
  setAvatar: (avatar: string) => void;
  isDefault: boolean;
  setIsDefault: (val: boolean) => void;
  /** Sub-agents need a description (it decides delegation) and have no default flag. */
  isSubagent?: boolean;
}

/**
 * Section for configuring assistant identity (Name, Description, Avatar icon, Default flag).
 */
export const AssistantIdentityEditor: React.FC<AssistantIdentityEditorProps> = ({
  name,
  setName,
  description,
  setDescription,
  avatar,
  setAvatar,
  isDefault,
  setIsDefault,
  isSubagent = false,
}) => {
  return (
    <div className="space-y-4 pb-6 border-b border-zinc-200">
      <div>
        <h2 className="text-sm font-semibold text-zinc-900 tracking-tight">
          {isSubagent ? "Sub-agent Identity" : "Agent Identity"}
        </h2>
        <p className="text-xs text-zinc-500 mt-0.5">
          {isSubagent
            ? "Agents read the name and description to decide when to delegate a task to it."
            : "Give your agent a clear name, role description, and visual icon."}
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <Label className="text-xs font-medium text-zinc-700">
            {isSubagent ? "Sub-agent Name" : "Agent Name"} <span className="text-zinc-900">*</span>
          </Label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g., Code Reviewer, Jira Triage Agent"
            className="w-full mt-1 px-3 py-1.5 text-xs bg-white border border-zinc-300 rounded-md focus:outline-none focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900 transition-colors"
          />
        </div>

        <div>
          <Label className="text-xs font-medium text-zinc-700">
            {isSubagent ? (
              <>
                When to use it <span className="text-zinc-900">*</span>
              </>
            ) : (
              "Short Description"
            )}
          </Label>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={
              isSubagent
                ? "e.g., Searches the web and returns a sourced summary"
                : "e.g., Specializes in Python backend architectures and unit testing"
            }
            className="w-full mt-1 px-3 py-1.5 text-xs bg-white border border-zinc-300 rounded-md focus:outline-none focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900 transition-colors"
          />
        </div>
      </div>

      <div>
        <Label className="text-xs font-medium text-zinc-700 mb-2 block">
          Avatar Icon
        </Label>
        <AvatarPicker value={avatar} onChange={setAvatar} />
      </div>

      {!isSubagent && (
      <div className="pt-2 flex items-center gap-2">
        <input
          type="checkbox"
          id="isDefaultAssistant"
          checked={isDefault}
          onChange={(e) => setIsDefault(e.target.checked)}
          className="rounded border-zinc-300 text-zinc-900 focus:ring-zinc-900 h-4 w-4 accent-zinc-900"
        />
        <label htmlFor="isDefaultAssistant" className="text-xs text-zinc-700 cursor-pointer select-none">
          Set as default agent for new conversations
        </label>
      </div>
      )}
    </div>
  );
};
