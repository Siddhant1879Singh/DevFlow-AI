"use client";

import React from "react";

interface FileMod {
  id: string;
  file_path: string;
  change_type: string;
  unified_diff?: string | null;
  rationale?: string | null;
  lines_added: number;
  lines_removed: number;
  is_test_file: boolean;
}

export function DiffViewer({ modifications }: { modifications: FileMod[] }) {
  if (!modifications.length) {
    return (
      <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-6 text-center text-sm text-slate-400">
        No file modifications recorded yet.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {modifications.map((mod) => (
        <div
          key={mod.id}
          className="rounded-lg border border-slate-800 bg-slate-950 overflow-hidden"
        >
          <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900 px-4 py-2 text-xs">
            <div className="flex items-center gap-2 font-mono text-slate-200">
              <span>{mod.file_path}</span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-300">
                {mod.change_type}
              </span>
              {mod.is_test_file && (
                <span className="rounded bg-indigo-900/70 px-1.5 py-0.5 text-[10px] text-indigo-200">
                  test
                </span>
              )}
            </div>
            <div className="flex items-center gap-3 font-mono">
              <span className="text-emerald-400">+{mod.lines_added}</span>
              <span className="text-rose-400">-{mod.lines_removed}</span>
            </div>
          </div>
          {mod.rationale && (
            <div className="border-b border-slate-800/80 bg-slate-900/40 px-4 py-1.5 text-xs text-slate-400">
              {mod.rationale}
            </div>
          )}
          <pre className="overflow-x-auto p-3 text-xs leading-relaxed font-mono">
            {(mod.unified_diff || "No diff text").split("\n").map((line, i) => {
              let cls = "text-slate-300";
              if (line.startsWith("+") && !line.startsWith("+++"))
                cls = "bg-emerald-950/60 text-emerald-300 block";
              else if (line.startsWith("-") && !line.startsWith("---"))
                cls = "bg-rose-950/60 text-rose-300 block";
              else if (line.startsWith("@@")) cls = "text-sky-400 block";
              return (
                <span key={i} className={cls}>
                  {line}
                  {"\n"}
                </span>
              );
            })}
          </pre>
        </div>
      ))}
    </div>
  );
}
