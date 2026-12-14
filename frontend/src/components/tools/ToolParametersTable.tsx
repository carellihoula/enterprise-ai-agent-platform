import React from "react";

interface ParameterSchema {
  type?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
}

interface ToolParametersTableProps {
  /** JSON Schema of the tool's arguments. */
  schema: Record<string, unknown>;
}

/**
 * The arguments a tool accepts, read from its JSON Schema: name, type, whether it is required.
 */
export const ToolParametersTable: React.FC<ToolParametersTableProps> = ({ schema }) => {
  const properties = (schema.properties ?? {}) as Record<string, ParameterSchema>;
  const required = new Set((schema.required ?? []) as string[]);
  const names = Object.keys(properties);
  if (names.length === 0) return <p className="text-xs text-zinc-500">This tool takes no argument.</p>;

  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white">
      <table className="w-full text-xs">
        <thead className="border-b border-zinc-100 text-left text-zinc-500">
          <tr>
            <th className="px-3 py-2 font-medium">Argument</th>
            <th className="px-3 py-2 font-medium">Type</th>
            <th className="px-3 py-2 font-medium">Description</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {names.map((name) => {
            const param = properties[name];
            return (
              <tr key={name} className="align-top">
                <td className="whitespace-nowrap px-3 py-2">
                  <span className="font-mono font-medium text-zinc-900">{name}</span>
                  <div className={required.has(name) ? "text-rose-600" : "text-zinc-400"}>
                    {required.has(name) ? "required" : "optional"}
                  </div>
                </td>
                <td className="whitespace-nowrap px-3 py-2 font-mono text-zinc-600">
                  {param.enum ? param.enum.map(String).join(" | ") : (param.type ?? "any")}
                </td>
                <td className="px-3 py-2 text-zinc-600">
                  {param.description ?? "–"}
                  {param.default !== undefined && (
                    <span className="ml-1 text-zinc-400">Default: <code className="font-mono">{JSON.stringify(param.default)}</code>.</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
