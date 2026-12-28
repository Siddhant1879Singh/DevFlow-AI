"use client";

import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronRight,
  Copy,
  Check,
  FileCode2,
  Folder,
  GitBranch,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

type TreeEntry = {
  path: string;
  type: "file" | "dir";
  size?: number | null;
};

type RepoSummary = {
  id: string;
  name: string;
  default_branch: string;
  source_type: string;
  github_full_name?: string | null;
};

function formatBytes(bytes?: number | null) {
  if (bytes == null) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function RepoBrowser({
  repo,
  onClose,
}: {
  repo: RepoSummary;
  onClose: () => void;
}) {
  const [currentDir, setCurrentDir] = useState("");
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const treeQuery = useQuery({
    queryKey: ["repo-tree", repo.id],
    queryFn: () =>
      apiFetch<{ branch: string; entries: TreeEntry[] }>(
        `/repositories/${repo.id}/tree`
      ),
  });

  const fileQuery = useQuery({
    queryKey: ["repo-file", repo.id, selectedFile],
    queryFn: () =>
      apiFetch<{ path: string; content: string; size: number }>(
        `/repositories/${repo.id}/file?path=${encodeURIComponent(selectedFile!)}`
      ),
    enabled: Boolean(selectedFile),
  });

  const children = useMemo(() => {
    const entries = treeQuery.data?.entries || [];
    const prefix = currentDir ? `${currentDir}/` : "";
    const map = new Map<string, TreeEntry>();

    for (const e of entries) {
      if (prefix && !e.path.startsWith(prefix)) continue;
      const rest = prefix ? e.path.slice(prefix.length) : e.path;
      if (!rest) continue;
      const slash = rest.indexOf("/");
      if (slash === -1) {
        map.set(e.path, e);
      } else {
        const dirName = rest.slice(0, slash);
        const dirPath = prefix + dirName;
        if (!map.has(dirPath)) {
          map.set(dirPath, { path: dirPath, type: "dir" });
        }
      }
    }

    return Array.from(map.values()).sort((a, b) => {
      if (a.type !== b.type) return a.type === "dir" ? -1 : 1;
      return a.path.localeCompare(b.path);
    });
  }, [treeQuery.data?.entries, currentDir]);

  const crumbs = useMemo(() => {
    const activePath = selectedFile || currentDir;
    if (!activePath) return [];
    const parts = activePath.split("/");
    return parts.map((name, idx) => ({
      name,
      path: parts.slice(0, idx + 1).join("/"),
      isFile: Boolean(selectedFile && idx === parts.length - 1),
    }));
  }, [currentDir, selectedFile]);

  function copyContent() {
    if (!fileQuery.data?.content) return;
    navigator.clipboard.writeText(fileQuery.data.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-[#0d1117] overflow-hidden shadow-xl">
      {/* Header bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-[#161b22] px-4 py-3">
        <div className="flex flex-wrap items-center gap-1.5 text-sm">
          <button
            onClick={() => {
              setSelectedFile(null);
              setCurrentDir("");
            }}
            className="font-semibold text-blue-400 hover:underline"
          >
            {repo.github_full_name || repo.name}
          </button>
          <span className="ml-2 inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-300">
            <GitBranch className="h-3 w-3" />
            {treeQuery.data?.branch || repo.default_branch}
          </span>
          {crumbs.length > 0 && (
            <div className="ml-2 flex flex-wrap items-center gap-1 text-xs">
              <span className="text-slate-600">/</span>
              {crumbs.map((c, i) => (
                <React.Fragment key={c.path}>
                  {i > 0 && <ChevronRight className="h-3 w-3 text-slate-600" />}
                  {c.isFile ? (
                    <span className="font-mono text-slate-200">{c.name}</span>
                  ) : (
                    <button
                      onClick={() => {
                        setSelectedFile(null);
                        setCurrentDir(c.path);
                      }}
                      className="font-mono text-blue-400 hover:underline"
                    >
                      {c.name}
                    </button>
                  )}
                </React.Fragment>
              ))}
            </div>
          )}
        </div>
        <button
          onClick={onClose}
          className="rounded border border-slate-700 p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          title="Close browser"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Body */}
      {treeQuery.isLoading ? (
        <div className="p-6 text-xs text-slate-400">Loading repository structure...</div>
      ) : treeQuery.isError ? (
        <div className="p-6 text-xs text-rose-300">
          {(treeQuery.error as Error).message || "Failed to load repository structure."}
        </div>
      ) : selectedFile ? (
        <div>
          <div className="flex items-center justify-between border-b border-slate-800 bg-[#161b22]/70 px-4 py-2 text-xs text-slate-400">
            <span className="font-mono text-slate-200">
              {selectedFile}{" "}
              {fileQuery.data?.size != null && (
                <span className="ml-2 text-slate-500">({formatBytes(fileQuery.data.size)})</span>
              )}
            </span>
            <div className="flex items-center gap-2">
              <button
                onClick={copyContent}
                className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
              >
                {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                {copied ? "Copied" : "Copy"}
              </button>
              <button
                onClick={() => setSelectedFile(null)}
                className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
              >
                Back to files
              </button>
            </div>
          </div>
          {fileQuery.isLoading ? (
            <div className="p-6 text-xs text-slate-400">Loading file content...</div>
          ) : fileQuery.isError ? (
            <div className="p-6 text-xs text-rose-300">
              {(fileQuery.error as Error).message || "Failed to load file."}
            </div>
          ) : (
            <div className="max-h-[520px] overflow-auto font-mono text-xs leading-5">
              <table className="w-full border-collapse">
                <tbody>
                  {(fileQuery.data?.content || "").split("\n").map((line, i) => (
                    <tr key={i} className="hover:bg-slate-800/40">
                      <td className="w-12 select-none border-r border-slate-800/80 px-3 text-right align-top text-slate-600">
                        {i + 1}
                      </td>
                      <td className="whitespace-pre px-4 text-slate-200">{line || " "}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="divide-y divide-slate-800/80 text-xs">
          {currentDir && (
            <button
              onClick={() => {
                const idx = currentDir.lastIndexOf("/");
                setCurrentDir(idx === -1 ? "" : currentDir.slice(0, idx));
              }}
              className="flex w-full items-center gap-2 px-4 py-2.5 text-left font-mono text-blue-400 hover:bg-slate-800/50"
            >
              <Folder className="h-4 w-4 text-slate-400" /> ..
            </button>
          )}
          {children.length === 0 ? (
            <div className="p-6 text-slate-500">No files found in this directory.</div>
          ) : (
            children.map((entry) => {
              const name = entry.path.split("/").pop() || entry.path;
              return (
                <button
                  key={entry.path}
                  onClick={() => {
                    if (entry.type === "dir") setCurrentDir(entry.path);
                    else setSelectedFile(entry.path);
                  }}
                  className="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-slate-800/50"
                >
                  <span className="flex items-center gap-2.5 font-mono text-slate-200">
                    {entry.type === "dir" ? (
                      <Folder className="h-4 w-4 text-blue-400" />
                    ) : (
                      <FileCode2 className="h-4 w-4 text-slate-400" />
                    )}
                    {name}
                  </span>
                  <span className="text-[11px] text-slate-500">
                    {entry.type === "dir" ? "" : formatBytes(entry.size)}
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
