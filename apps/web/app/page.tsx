"use client";

import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Code2,
  FolderGit2,
  GitBranch,
  GitPullRequest,
  LayoutDashboard,
  LogOut,
  Play,
  Plus,
  RefreshCw,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, getToken, setToken, API_BASE } from "@/lib/api";
import { WorkflowGraph } from "@/components/WorkflowGraph";
import { DiffViewer } from "@/components/DiffViewer";
import { RepoBrowser } from "@/components/RepoBrowser";

type View =
  | "dashboard"
  | "repositories"
  | "new-task"
  | "task-detail"
  | "analytics"
  | "settings";

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    completed: "bg-emerald-950 text-emerald-300 border-emerald-700/60",
    running: "bg-blue-950 text-blue-300 border-blue-700/60",
    queued: "bg-slate-800 text-slate-300 border-slate-600",
    awaiting_plan_approval: "bg-amber-950 text-amber-300 border-amber-700/60",
    awaiting_final_approval: "bg-amber-950 text-amber-300 border-amber-700/60",
    failed: "bg-rose-950 text-rose-300 border-rose-700/60",
    rejected: "bg-rose-950 text-rose-300 border-rose-700/60",
    cancelled: "bg-slate-800 text-slate-400 border-slate-600",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${
        styles[status] || "bg-slate-800 text-slate-300 border-slate-700"
      }`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

function AuthScreen({ onAuthed }: { onAuthed: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const path = mode === "login" ? "/auth/login" : "/auth/register";
      const body =
        mode === "login"
          ? { email, password }
          : { email, password, full_name: fullName };
      const data = await apiFetch<{ access_token: string }>(path, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setToken(data.access_token);
      onAuthed();
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#090d16] p-6">
      <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900/90 p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-600/20 border border-blue-500/40 text-blue-400">
            <Code2 className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white">DevFlow AI</h1>
            <p className="text-xs text-slate-400">Autonomous Software Engineering Platform</p>
          </div>
        </div>

        <div className="mb-6 flex rounded-lg bg-slate-950 p-1 border border-slate-800">
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`flex-1 rounded-md py-1.5 text-xs font-medium transition ${
              mode === "register" ? "bg-blue-600 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Create Account
          </button>
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`flex-1 rounded-md py-1.5 text-xs font-medium transition ${
              mode === "login" ? "bg-blue-600 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Sign In
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-rose-800/80 bg-rose-950/50 px-3 py-2 text-xs text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={submit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="mb-1 block text-xs text-slate-300">Full Name</label>
              <input
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jane Engineer"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-blue-500"
              />
            </div>
          )}
          <div>
            <label className="mb-1 block text-xs text-slate-300">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="jane@company.com"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-blue-500"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-600 py-2.5 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50"
          >
            {loading ? "Authenticating..." : mode === "login" ? "Sign In" : "Create Workspace"}
          </button>
        </form>
        <p className="mt-4 text-center text-[11px] text-slate-500">
          API Keys are Fernet-encrypted at rest and never exposed in responses.
        </p>
      </div>
    </div>
  );
}

export default function HomePage() {
  const qc = useQueryClient();
  const [authed, setAuthed] = useState(false);
  const [ready, setReady] = useState(false);
  const [view, setView] = useState<View>("dashboard");
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Forms
  const [repoForm, setRepoForm] = useState({
    name: "",
    source_type: "local",
    local_path: "",
    github_full_name: "",
    default_branch: "main",
    test_command: "pytest -q",
  });
  const [taskForm, setTaskForm] = useState({
    repository_id: "",
    title: "",
    description: "",
    task_type: "bug_fix",
    priority: "medium",
    acceptance_criteria: "",
    constraints: "",
    execution_mode: "supervised",
  });
  const [settingsForm, setSettingsForm] = useState<any>({});
  const [githubPromptOpen, setGithubPromptOpen] = useState(false);
  const [inlineGithubToken, setInlineGithubToken] = useState("");
  const [dismissedGithubPrompt, setDismissedGithubPrompt] = useState<Record<string, boolean>>({});
  const [githubBusy, setGithubBusy] = useState(false);
  const [browsingRepoId, setBrowsingRepoId] = useState<string | null>(null);
  const [scanningRepoId, setScanningRepoId] = useState<string | null>(null);
  const [scanResult, setScanResult] = useState<any | null>(null);

  useEffect(() => {
    setAuthed(Boolean(getToken()));
    setReady(true);
  }, []);

  function notify(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  }

  const overviewQuery = useQuery({
    queryKey: ["overview"],
    queryFn: () => apiFetch("/analytics/overview"),
    enabled: authed,
    refetchInterval: 5000,
  });

  const reposQuery = useQuery({
    queryKey: ["repositories"],
    queryFn: () => apiFetch<any[]>("/repositories"),
    enabled: authed,
  });

  const tasksQuery = useQuery({
    queryKey: ["tasks"],
    queryFn: () => apiFetch<any[]>("/tasks"),
    enabled: authed,
    refetchInterval: 4000,
  });

  const workspaceQuery = useQuery({
    queryKey: ["workspace"],
    queryFn: () => apiFetch("/workspaces/current"),
    enabled: authed,
  });

  const githubStatusQuery = useQuery({
    queryKey: ["github-status"],
    queryFn: () => apiFetch<{ linked: boolean; username: string | null; error: string | null }>("/github/status"),
    enabled: authed,
  });

  const taskDetailQuery = useQuery({
    queryKey: ["task", selectedTaskId],
    queryFn: () => apiFetch(`/tasks/${selectedTaskId}`),
    enabled: authed && Boolean(selectedTaskId),
    refetchInterval: 2500,
  });

  useEffect(() => {
    if (workspaceQuery.data && !Object.keys(settingsForm).length) {
      setSettingsForm({
        name: workspaceQuery.data.name,
        planning_model: workspaceQuery.data.planning_model,
        coding_model: workspaceQuery.data.coding_model,
        testing_model: workspaceQuery.data.testing_model,
        repair_model: workspaceQuery.data.repair_model,
        review_model: workspaceQuery.data.review_model,
        max_repair_attempts: workspaceQuery.data.max_repair_attempts,
        require_plan_approval: workspaceQuery.data.require_plan_approval,
        require_final_approval: workspaceQuery.data.require_final_approval,
        openai_api_key: "",
        anthropic_api_key: "",
        github_token: "",
      });
    }
  }, [workspaceQuery.data, settingsForm]);

  if (!ready) return null;
  if (!authed) {
    return (
      <AuthScreen
        onAuthed={() => {
          setAuthed(true);
          qc.invalidateQueries();
        }}
      />
    );
  }

  const overview = overviewQuery.data;
  const repos = reposQuery.data || [];
  const tasks = tasksQuery.data || [];
  const detail = taskDetailQuery.data;

  async function handleConnectRepo(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/repositories", {
        method: "POST",
        body: JSON.stringify(repoForm),
      });
      notify("Repository connected and indexed.");
      setRepoForm({
        name: "",
        source_type: "local",
        local_path: "",
        github_full_name: "",
        default_branch: "main",
        test_command: "pytest -q",
      });
      qc.invalidateQueries({ queryKey: ["repositories"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    } catch (err: any) {
      notify(`Error: ${err.message}`);
    }
  }

  async function handleCreateTask(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await apiFetch<any>("/tasks", {
        method: "POST",
        body: JSON.stringify({
          ...taskForm,
          acceptance_criteria: taskForm.acceptance_criteria
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean),
          constraints: taskForm.constraints
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean),
          auto_start: true,
        }),
      });
      setSelectedTaskId(created.id);
      setView("task-detail");
      notify("Task submitted and queued for execution.");
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    } catch (err: any) {
      notify(`Error: ${err.message}`);
    }
  }

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    try {
      const payload: Record<string, any> = {
        name: settingsForm.name,
        planning_model: settingsForm.planning_model,
        coding_model: settingsForm.coding_model,
        testing_model: settingsForm.testing_model,
        repair_model: settingsForm.repair_model,
        review_model: settingsForm.review_model,
        max_repair_attempts: Number(settingsForm.max_repair_attempts),
        require_plan_approval: Boolean(settingsForm.require_plan_approval),
        require_final_approval: Boolean(settingsForm.require_final_approval),
      };
      if (settingsForm.openai_api_key) payload.openai_api_key = settingsForm.openai_api_key;
      if (settingsForm.anthropic_api_key) payload.anthropic_api_key = settingsForm.anthropic_api_key;
      if (settingsForm.github_token) payload.github_token = settingsForm.github_token;

      await apiFetch("/workspaces/current", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setSettingsForm({
        ...settingsForm,
        openai_api_key: "",
        anthropic_api_key: "",
        github_token: "",
      });
      qc.invalidateQueries({ queryKey: ["workspace"] });
      qc.invalidateQueries({ queryKey: ["github-status"] });
      notify("Workspace settings saved securely.");
    } catch (err: any) {
      notify(`Error: ${err.message}`);
    }
  }

  async function handleScanRepo(repoId: string) {
    setScanningRepoId(repoId);
    setScanResult(null);
    try {
      const res = await apiFetch<any>(`/repositories/${repoId}/scan`, { method: "POST" });
      setScanResult(res);
      qc.invalidateQueries({ queryKey: ["repositories"] });
      notify(res.passed ? "Scan complete — no errors found!" : "Scan complete — errors detected.");
    } catch (err: any) {
      notify(`Scan error: ${err.message}`);
    } finally {
      setScanningRepoId(null);
    }
  }

  function handleFixFromScan(result: any) {
    const combinedOutput = `${result.stdout || ""}\n${result.stderr || ""}`.trim().slice(0, 6000);
    setTaskForm({
      ...taskForm,
      repository_id: result.repository_id,
      title: `Fix failing checks in ${result.repository_name}`,
      description: `Automated scan detected failures when running \`${result.command}\` (exit ${result.exit_code}, category: ${result.failure_category || "error"}).\n\nFix the root cause with minimal changes so the test suite passes.\n\nScan output:\n\`\`\`\n${combinedOutput}\n\`\`\``,
      task_type: "bug_fix",
      priority: "high",
    });
    setView("new-task");
  }

  async function handlePushToGitHub(taskId: string, tokenToSave?: string) {
    setGithubBusy(true);
    try {
      if (tokenToSave && tokenToSave.trim()) {
        await apiFetch("/workspaces/current", {
          method: "PUT",
          body: JSON.stringify({ github_token: tokenToSave.trim() }),
        });
        setInlineGithubToken("");
        qc.invalidateQueries({ queryKey: ["workspace"] });
        qc.invalidateQueries({ queryKey: ["github-status"] });
      }
      const res = await apiFetch<any>(`/tasks/${taskId}/pull-request`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setGithubPromptOpen(false);
      qc.invalidateQueries({ queryKey: ["task", selectedTaskId] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      if (res.status === "open") {
        notify(`Pull Request #${res.pr_number} opened on GitHub!`);
      } else if (res.status === "branch_pushed") {
        notify(`Branch ${res.branch_name} pushed to your GitHub repo!`);
      } else if (res.error_message) {
        notify(`GitHub error: ${res.error_message}`);
      } else {
        notify("Branch created locally.");
      }
    } catch (err: any) {
      notify(`Error: ${err.message}`);
    } finally {
      setGithubBusy(false);
    }
  }

  async function taskAction(path: string, body?: any, successMsg = "Updated.") {
    try {
      await apiFetch(path, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      });
      notify(successMsg);
      qc.invalidateQueries({ queryKey: ["task", selectedTaskId] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    } catch (err: any) {
      notify(`Error: ${err.message}`);
    }
  }

  async function downloadPatch(taskId: string) {
    try {
      const token = getToken();
      const res = await fetch(`${API_BASE}/tasks/${taskId}/patch`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        const text = await res.text().catch(() => "");
        throw new Error(text || `Download failed (${res.status})`);
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `devflow-${taskId.slice(0, 8)}.patch`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      notify(`Error: ${err.message}`);
    }
  }

  const navItems: { id: View; label: string; icon: any }[] = [
    { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
    { id: "repositories", label: "Repositories", icon: FolderGit2 },
    { id: "new-task", label: "New Task", icon: Plus },
    { id: "analytics", label: "Analytics", icon: BarChart3 },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="flex min-h-screen bg-[#090d16] text-slate-100">
      {/* Sidebar */}
      <aside className="flex w-60 flex-col border-r border-slate-800 bg-slate-950/90 p-4">
        <div className="mb-8 flex items-center gap-2.5 px-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600/20 border border-blue-500/40 text-blue-400">
            <Code2 className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-white">DevFlow AI</div>
            <div className="text-[10px] text-slate-400">Autonomous SWE</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = view === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setView(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-blue-600/15 text-blue-300 border border-blue-500/30"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-200 border border-transparent"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="mt-6 border-t border-slate-800 pt-4">
          <div className="mb-2 px-2 text-[11px] text-slate-500 truncate">
            {workspaceQuery.data?.name || "Workspace"}
          </div>
          <button
            onClick={() => {
              setToken(null);
              setAuthed(false);
            }}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs text-slate-400 hover:bg-slate-900 hover:text-rose-300"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto p-6 lg:p-8">
        {toast && (
          <div className="fixed bottom-5 right-5 z-50 rounded-lg border border-blue-500/40 bg-slate-900 px-4 py-2.5 text-xs text-slate-100 shadow-xl">
            {toast}
          </div>
        )}

        {/* DASHBOARD */}
        {view === "dashboard" && (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-semibold tracking-tight">Engineering Dashboard</h2>
                <p className="text-sm text-slate-400">
                  Live metrics from persisted task executions, sandbox runs, and review gates.
                </p>
              </div>
              <button
                onClick={() => setView("new-task")}
                className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
              >
                <Plus className="h-4 w-4" /> New Task
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {[
                { label: "Repositories", value: overview?.repositories_connected ?? 0, icon: FolderGit2 },
                { label: "Active Tasks", value: overview?.active_tasks ?? 0, icon: Activity },
                { label: "Completed", value: overview?.completed_tasks ?? 0, icon: CheckCircle2 },
                { label: "Success Rate", value: `${overview?.success_rate ?? 0}%`, icon: ShieldCheck },
              ].map((kpi) => {
                const Icon = kpi.icon;
                return (
                  <div key={kpi.label} className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>{kpi.label}</span>
                      <Icon className="h-4 w-4 text-blue-400" />
                    </div>
                    <div className="mt-2 text-2xl font-bold text-white">{kpi.value}</div>
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-4 text-sm font-semibold text-slate-200">Recent Tasks</h3>
                {tasks.length === 0 ? (
                  <div className="py-10 text-center text-sm text-slate-400">
                    No tasks yet. Connect a repository and submit your first engineering task.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {tasks.slice(0, 10).map((t) => (
                      <button
                        key={t.id}
                        onClick={() => {
                          setSelectedTaskId(t.id);
                          setView("task-detail");
                        }}
                        className="flex w-full items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-4 py-3 text-left hover:border-blue-500/40"
                      >
                        <div>
                          <div className="text-sm font-medium text-slate-100">{t.title}</div>
                          <div className="mt-0.5 text-xs text-slate-500">
                            {t.task_type} · stage: {t.current_stage} · ${Number(t.total_cost_usd || 0).toFixed(4)}
                          </div>
                        </div>
                        <StatusBadge status={t.status} />
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-4 text-sm font-semibold text-slate-200">Recent Activity</h3>
                <div className="space-y-2.5 text-xs">
                  {(overview?.recent_activity || []).length === 0 ? (
                    <div className="text-slate-500">No audit events recorded yet.</div>
                  ) : (
                    overview.recent_activity.map((ev: any) => (
                      <div key={ev.id} className="rounded border border-slate-800/80 bg-slate-950/60 px-3 py-2">
                        <div className="font-mono text-slate-300">{ev.action}</div>
                        <div className="text-[10px] text-slate-500">
                          {new Date(ev.created_at).toLocaleString()}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* REPOSITORIES */}
        {view === "repositories" && (
          <div className="space-y-6">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight">Connected Repositories</h2>
              <p className="text-sm text-slate-400">
                Connect a GitHub repository or a local Git path for autonomous analysis and editing.
              </p>
            </div>

            <form
              onSubmit={handleConnectRepo}
              className="grid grid-cols-1 gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 md:grid-cols-3"
            >
              <input
                required
                placeholder="Repository Name"
                value={repoForm.name}
                onChange={(e) => setRepoForm({ ...repoForm, name: e.target.value })}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
              <select
                value={repoForm.source_type}
                onChange={(e) => setRepoForm({ ...repoForm, source_type: e.target.value })}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-blue-500"
              >
                <option value="local">Local Git Repository</option>
                <option value="github">GitHub Repository</option>
              </select>
              {repoForm.source_type === "local" ? (
                <input
                  required
                  placeholder="Absolute local path"
                  value={repoForm.local_path}
                  onChange={(e) => setRepoForm({ ...repoForm, local_path: e.target.value })}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-blue-500"
                />
              ) : (
                <input
                  required
                  placeholder="owner/repo"
                  value={repoForm.github_full_name}
                  onChange={(e) => setRepoForm({ ...repoForm, github_full_name: e.target.value })}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-blue-500"
                />
              )}
              <input
                placeholder="Default branch (main)"
                value={repoForm.default_branch}
                onChange={(e) => setRepoForm({ ...repoForm, default_branch: e.target.value })}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
              <input
                placeholder="Test command (pytest -q)"
                value={repoForm.test_command}
                onChange={(e) => setRepoForm({ ...repoForm, test_command: e.target.value })}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
              <button
                type="submit"
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
              >
                Connect & Index
              </button>
            </form>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {repos.map((r) => (
                <div key={r.id} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="text-base font-semibold text-white">{r.name}</div>
                      <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
                        <GitBranch className="h-3.5 w-3.5" /> {r.default_branch}
                        <span>·</span>
                        <span>{r.source_type}</span>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        disabled={scanningRepoId === r.id}
                        onClick={() => handleScanRepo(r.id)}
                        className="rounded border border-amber-700/70 bg-amber-950/60 px-2.5 py-1 text-[11px] font-medium text-amber-300 hover:bg-amber-900/60 disabled:opacity-50"
                      >
                        {scanningRepoId === r.id ? "Scanning..." : "Scan for Errors"}
                      </button>
                      <button
                        onClick={() => setBrowsingRepoId(browsingRepoId === r.id ? null : r.id)}
                        className="rounded border border-blue-700/70 bg-blue-950/60 px-2.5 py-1 text-[11px] font-medium text-blue-300 hover:bg-blue-900/60"
                      >
                        {browsingRepoId === r.id ? "Hide Files" : "Browse Files"}
                      </button>
                      <button
                        onClick={() => taskAction(`/repositories/${r.id}/index`, undefined, "Repository re-indexed.")}
                        className="rounded border border-slate-700 p-1.5 text-slate-400 hover:text-white"
                        title="Re-index"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2 text-[11px]">
                    {r.primary_language && (
                      <span className="rounded bg-blue-950 px-2 py-0.5 text-blue-300 border border-blue-800">
                        {r.primary_language}
                      </span>
                    )}
                    {r.framework && (
                      <span className="rounded bg-indigo-950 px-2 py-0.5 text-indigo-300 border border-indigo-800">
                        {r.framework}
                      </span>
                    )}
                    {r.test_framework && (
                      <span className="rounded bg-emerald-950 px-2 py-0.5 text-emerald-300 border border-emerald-800">
                        tests: {r.test_framework}
                      </span>
                    )}
                    {r.index_summary?.total_files != null && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                        {r.index_summary.total_files} files
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {scanResult && (
              <div
                className={`rounded-xl border p-5 text-xs ${
                  scanResult.passed
                    ? "border-emerald-800/80 bg-emerald-950/30"
                    : "border-rose-800/80 bg-rose-950/30"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-sm font-semibold text-white">
                      {scanResult.passed ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                      ) : (
                        <XCircle className="h-4 w-4 text-rose-400" />
                      )}
                      <span>Error Scan: {scanResult.repository_name}</span>
                    </div>
                    <div className="mt-1 text-slate-300">{scanResult.summary}</div>
                    <div className="mt-1 font-mono text-[11px] text-slate-400">
                      {scanResult.command} · {scanResult.sandbox_mode} · {scanResult.duration_ms}ms · {scanResult.tests_passed} passed, {scanResult.tests_failed} failed
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {!scanResult.passed && (
                      <button
                        onClick={() => handleFixFromScan(scanResult)}
                        className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-500"
                      >
                        Fix with DevFlow AI
                      </button>
                    )}
                    <button
                      onClick={() => setScanResult(null)}
                      className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-slate-300 hover:bg-slate-800"
                    >
                      Close
                    </button>
                  </div>
                </div>
                {(scanResult.stdout || scanResult.stderr) && (
                  <pre className="mt-3 max-h-60 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-slate-200">
                    {scanResult.stdout}
                    {scanResult.stderr}
                  </pre>
                )}
              </div>
            )}

            {browsingRepoId && repos.find((r) => r.id === browsingRepoId) && (
              <RepoBrowser
                repo={repos.find((r) => r.id === browsingRepoId)}
                onClose={() => setBrowsingRepoId(null)}
              />
            )}
          </div>
        )}

        {/* NEW TASK */}
        {view === "new-task" && (
          <div className="max-w-3xl space-y-6">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight">Create Engineering Task</h2>
              <p className="text-sm text-slate-400">
                Submit a bug report, feature request, or refactor. DevFlow inspects the repo, plans, implements, tests in a sandbox, repairs, and requests review.
              </p>
            </div>
            <form onSubmit={handleCreateTask} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs text-slate-300">Repository</label>
                  <select
                    required
                    value={taskForm.repository_id}
                    onChange={(e) => setTaskForm({ ...taskForm, repository_id: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  >
                    <option value="">Select repository...</option>
                    {repos.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} ({r.source_type})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-300">Task Type</label>
                  <select
                    value={taskForm.task_type}
                    onChange={(e) => setTaskForm({ ...taskForm, task_type: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  >
                    <option value="bug_fix">Bug Fix</option>
                    <option value="feature">Feature Request</option>
                    <option value="refactor">Refactor</option>
                    <option value="performance">Performance</option>
                    <option value="test_coverage">Test Coverage</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Title</label>
                <input
                  required
                  value={taskForm.title}
                  onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })}
                  placeholder="Fix off-by-one error in pagination slice"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Description</label>
                <textarea
                  required
                  rows={4}
                  value={taskForm.description}
                  onChange={(e) => setTaskForm({ ...taskForm, description: e.target.value })}
                  placeholder="Describe the bug, expected behavior, and reproduction steps..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Acceptance Criteria (one per line)</label>
                <textarea
                  rows={3}
                  value={taskForm.acceptance_criteria}
                  onChange={(e) => setTaskForm({ ...taskForm, acceptance_criteria: e.target.value })}
                  placeholder="Page 1 returns the first N items without skipping index 0."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex items-center gap-4">
                <select
                  value={taskForm.execution_mode}
                  onChange={(e) => setTaskForm({ ...taskForm, execution_mode: e.target.value })}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                >
                  <option value="supervised">Supervised (Pause for plan & final approval)</option>
                  <option value="autonomous">Autonomous (Pause only at final review)</option>
                </select>
                <button
                  type="submit"
                  className="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-500"
                >
                  <Play className="h-4 w-4" /> Submit & Run
                </button>
              </div>
            </form>
          </div>
        )}

        {/* TASK DETAIL & REVIEW */}
        {view === "task-detail" && detail && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <h2 className="text-2xl font-semibold tracking-tight">{detail.task.title}</h2>
                  <StatusBadge status={detail.task.status} />
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  Stage: <span className="font-mono text-slate-200">{detail.task.current_stage}</span> ·
                  Tokens: {detail.task.total_tokens} · Cost: ${Number(detail.task.total_cost_usd || 0).toFixed(4)}
                  {detail.run?.sandbox_mode && ` · Sandbox: ${detail.run.sandbox_mode}`}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {detail.task.status === "awaiting_plan_approval" && (
                  <>
                    <button
                      onClick={() =>
                        taskAction(`/tasks/${detail.task.id}/approve-plan`, { decision: "approved" }, "Plan approved — resuming workflow.")
                      }
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                    >
                      Approve Plan
                    </button>
                    <button
                      onClick={() =>
                        taskAction(`/tasks/${detail.task.id}/approve-plan`, { decision: "rejected" }, "Plan rejected.")
                      }
                      className="rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-600"
                    >
                      Reject Plan
                    </button>
                  </>
                )}
                {detail.task.status === "awaiting_final_approval" && (
                  <>
                    <button
                      onClick={() =>
                        taskAction(`/tasks/${detail.task.id}/approve-final`, { decision: "approved" }, "Patch approved!")
                      }
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                    >
                      Approve Final Patch
                    </button>
                    <button
                      onClick={() =>
                        taskAction(`/tasks/${detail.task.id}/approve-final`, { decision: "rejected" }, "Patch rejected.")
                      }
                      className="rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-600"
                    >
                      Reject Patch
                    </button>
                  </>
                )}
                {detail.task.status === "completed" && (
                  <button
                    onClick={() => setGithubPromptOpen(true)}
                    className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
                  >
                    <GitPullRequest className="h-3.5 w-3.5" /> Update GitHub / PR
                  </button>
                )}
                {detail.final_patch && (
                  <button
                    type="button"
                    onClick={() => downloadPatch(detail.task.id)}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    Download Patch
                  </button>
                )}
                {detail.task.status === "failed" && (
                  <button
                    onClick={() =>
                      taskAction(
                        `/tasks/${detail.task.id}/resume`,
                        undefined,
                        `Resuming task from '${detail.task.current_stage}'...`
                      )
                    }
                    className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Resume from {detail.task.current_stage}
                  </button>
                )}
                {["running", "queued", "awaiting_plan_approval"].includes(detail.task.status) && (
                  <button
                    onClick={() => taskAction(`/tasks/${detail.task.id}/cancel`, undefined, "Cancellation requested.")}
                    className="rounded-lg border border-rose-800 px-3 py-1.5 text-xs text-rose-300 hover:bg-rose-950"
                  >
                    Cancel
                  </button>
                )}
              </div>
            </div>

            {detail.task.error_message && (
              <div className="rounded-lg border border-rose-800 bg-rose-950/60 p-3 text-xs text-rose-200">
                <span className="font-semibold">Error:</span> {detail.task.error_message}
              </div>
            )}

            {/* GitHub update prompt after task completion */}
            {detail.task.status === "completed" &&
              (detail.pull_requests || []).some((p: any) => p.pr_url) && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-800 bg-emerald-950/40 p-3 text-xs text-emerald-200">
                  <span>
                    GitHub updated on branch{" "}
                    <span className="font-mono font-semibold">
                      {(detail.pull_requests || []).find((p: any) => p.pr_url)?.branch_name}
                    </span>
                  </span>
                  <a
                    href={(detail.pull_requests || []).find((p: any) => p.pr_url)?.pr_url}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded bg-emerald-700 px-2.5 py-1 font-medium text-white hover:bg-emerald-600"
                  >
                    View on GitHub →
                  </a>
                </div>
              )}

            {detail.task.status === "completed" &&
              (githubPromptOpen ||
                (!dismissedGithubPrompt[detail.task.id] &&
                  !(detail.pull_requests || []).some((p: any) => p.pr_url))) && (
                <div className="rounded-xl border border-indigo-700/70 bg-indigo-950/40 p-4 text-xs">
                  {githubStatusQuery.data?.linked || workspaceQuery.data?.has_github_token ? (
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-semibold text-white">
                          Update your GitHub with these changes?
                        </div>
                        <div className="mt-0.5 text-slate-300">
                          {githubStatusQuery.data?.username
                            ? `Linked as @${githubStatusQuery.data.username}. `
                            : "GitHub is linked. "}
                          Pushes to your repo (auto-forks if you don&apos;t own it, or creates a new private repo for local repos).
                        </div>
                      </div>
                      <div className="flex gap-2">
                        <button
                          disabled={githubBusy}
                          onClick={() => handlePushToGitHub(detail.task.id)}
                          className="rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                        >
                          {githubBusy ? "Updating GitHub..." : "Yes, Update GitHub"}
                        </button>
                        <button
                          onClick={() => {
                            setGithubPromptOpen(false);
                            setDismissedGithubPrompt({ ...dismissedGithubPrompt, [detail.task.id]: true });
                          }}
                          className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-300 hover:bg-slate-800"
                        >
                          Not Now
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <div>
                        <div className="text-sm font-semibold text-white">
                          Link GitHub to push these changes
                        </div>
                        <div className="mt-0.5 text-slate-300">
                          You haven&apos;t linked your GitHub account yet. Paste your Personal Access Token (PAT) below — it will be encrypted and saved to Workspace Settings.
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="password"
                          value={inlineGithubToken}
                          onChange={(e) => setInlineGithubToken(e.target.value)}
                          placeholder="ghp_... or github_pat_..."
                          className="min-w-[260px] flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                        />
                        <button
                          disabled={githubBusy || !inlineGithubToken.trim()}
                          onClick={() => handlePushToGitHub(detail.task.id, inlineGithubToken)}
                          className="rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                        >
                          {githubBusy ? "Linking & Pushing..." : "Save Token & Update GitHub"}
                        </button>
                        <button
                          onClick={() => setView("settings")}
                          className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-300 hover:bg-slate-800"
                        >
                          Open Settings
                        </button>
                        <button
                          onClick={() => {
                            setGithubPromptOpen(false);
                            setDismissedGithubPrompt({ ...dismissedGithubPrompt, [detail.task.id]: true });
                          }}
                          className="rounded-lg px-2 py-1.5 text-slate-400 hover:text-white"
                        >
                          Dismiss
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

            {/* React Flow graph */}
            <WorkflowGraph checkpoints={detail.checkpoints || []} currentStage={detail.task.current_stage} />

            {/* Plan & Timeline */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-3 text-sm font-semibold">Implementation Plan</h3>
                {detail.plan ? (
                  <div className="space-y-3 text-xs text-slate-300">
                    <div>
                      <span className="text-slate-500">Goal:</span> {detail.plan.goal}
                    </div>
                    <div>
                      <div className="mb-1 text-slate-500">Steps:</div>
                      <ol className="list-decimal space-y-1 pl-4">
                        {(detail.plan.implementation_steps || []).map((s: string, i: number) => (
                          <li key={i}>{s}</li>
                        ))}
                      </ol>
                    </div>
                    <div>
                      <span className="text-slate-500">Test Strategy:</span> {detail.plan.test_strategy}
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-500">Plan not generated yet.</div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                  <Terminal className="h-4 w-4 text-blue-400" /> Agent Activity Timeline
                </h3>
                <div className="max-h-60 space-y-2 overflow-y-auto text-xs">
                  {(detail.messages || []).map((m: any) => (
                    <div key={m.id} className="rounded border border-slate-800 bg-slate-950/70 px-3 py-2">
                      <div className="flex items-center justify-between text-[10px] text-slate-400">
                        <span className="font-semibold text-blue-300">{m.agent_name}</span>
                        <span>{m.stage}</span>
                      </div>
                      <div className="mt-1 text-slate-200">{m.content}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Quality Gates & Review Findings */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-3 text-sm font-semibold">Deterministic Quality Gates</h3>
                {detail.run?.quality_gates ? (
                  <div className="space-y-2 text-xs">
                    {detail.run.quality_gates.gates.map((g: any) => (
                      <div
                        key={g.name}
                        className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-3 py-2"
                      >
                        <div>
                          <div className="font-mono text-slate-200">{g.name}</div>
                          <div className="text-[11px] text-slate-400">{g.detail}</div>
                        </div>
                        {g.passed ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                        ) : (
                          <XCircle className="h-4 w-4 text-rose-400" />
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-slate-500">Quality gates run after code review.</div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                  <ShieldAlert className="h-4 w-4 text-amber-400" /> Independent Review Findings
                </h3>
                {(detail.findings || []).length === 0 ? (
                  <div className="text-xs text-slate-500">No review findings recorded.</div>
                ) : (
                  <div className="space-y-2 text-xs">
                    {detail.findings.map((f: any) => (
                      <div key={f.id} className="rounded border border-slate-800 bg-slate-950/70 p-3">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold uppercase text-amber-300">
                            {f.severity} · {f.category}
                          </span>
                          {f.waived ? (
                            <span className="text-[10px] text-slate-400">Waived</span>
                          ) : (
                            f.severity === "critical" && (
                              <button
                                onClick={() =>
                                  taskAction(
                                    `/findings/${f.id}/waive`,
                                    { reason: "Manually reviewed and accepted by developer." },
                                    "Critical finding waived and gates re-evaluated."
                                  )
                                }
                                className="rounded bg-amber-900/70 px-2 py-0.5 text-[10px] text-amber-200 hover:bg-amber-800"
                              >
                                Waive
                              </button>
                            )
                          )}
                        </div>
                        <div className="mt-1 text-slate-200">{f.description}</div>
                        {f.file_path && (
                          <div className="mt-1 font-mono text-[10px] text-slate-500">
                            {f.file_path}
                            {f.line_number ? `:${f.line_number}` : ""}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Sandbox Tests */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <h3 className="mb-3 text-sm font-semibold">Sandbox Test Executions</h3>
              {(detail.tests || []).length === 0 ? (
                <div className="text-xs text-slate-500">No sandbox executions yet.</div>
              ) : (
                <div className="space-y-3">
                  {detail.tests.map((t: any) => (
                    <div key={t.id} className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-slate-200">
                          Attempt #{t.attempt_number}: {t.command}
                        </span>
                        <span className={t.passed ? "text-emerald-400 font-semibold" : "text-rose-400 font-semibold"}>
                          {t.passed ? "PASSED" : `FAILED (exit ${t.exit_code})`} · {t.duration_ms}ms · {t.sandbox_mode}
                        </span>
                      </div>
                      {(t.stdout || t.stderr) && (
                        <pre className="mt-2 max-h-40 overflow-auto rounded bg-slate-900 p-2 font-mono text-[11px] text-slate-300">
                          {t.stdout}
                          {t.stderr}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Code Diffs */}
            <div>
              <h3 className="mb-3 text-sm font-semibold">Generated Code Changes</h3>
              <DiffViewer modifications={detail.modifications || []} />
            </div>
          </div>
        )}

        {/* ANALYTICS */}
        {view === "analytics" && (
          <div className="space-y-6">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight">Execution Analytics</h2>
              <p className="text-sm text-slate-400">
                Real metrics computed from persisted task runs, test executions, and repair attempts.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-xs text-slate-400">Test Pass Rate</div>
                <div className="mt-2 text-2xl font-bold">{overview?.test_pass_rate ?? 0}%</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-xs text-slate-400">Repair Success Rate</div>
                <div className="mt-2 text-2xl font-bold">{overview?.repair_success_rate ?? 0}%</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-xs text-slate-400">Avg Repair Attempts</div>
                <div className="mt-2 text-2xl font-bold">{overview?.avg_repair_attempts ?? 0}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-xs text-slate-400">Avg Cost / Task</div>
                <div className="mt-2 text-2xl font-bold">${overview?.avg_cost_per_task_usd ?? 0}</div>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-4 text-sm font-semibold">Tasks by Type</h3>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={overview?.by_task_type || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="task_type" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                      <Bar dataKey="completed" fill="#10b981" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="failed" fill="#ef4444" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h3 className="mb-4 text-sm font-semibold">Failure Categories</h3>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={overview?.failure_categories || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="category" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                      <Bar dataKey="count" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* SETTINGS */}
        {view === "settings" && (
          <div className="max-w-3xl space-y-6">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight">Workspace Settings</h2>
              <p className="text-sm text-slate-400">
                Configure per-role LLM models, encrypted provider API keys, and human approval policies.
              </p>
            </div>
            <form onSubmit={handleSaveSettings} className="space-y-5 rounded-xl border border-slate-800 bg-slate-900/70 p-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {["planning_model", "coding_model", "testing_model", "repair_model", "review_model"].map((field) => (
                  <div key={field}>
                    <label className="mb-1 block text-xs capitalize text-slate-300">
                      {field.replace("_", " ")}
                    </label>
                    <input
                      value={settingsForm[field] || ""}
                      onChange={(e) => setSettingsForm({ ...settingsForm, [field]: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-mono"
                    />
                  </div>
                ))}
                <div>
                  <label className="mb-1 block text-xs text-slate-300">Max Repair Attempts</label>
                  <input
                    type="number"
                    min={0}
                    max={10}
                    value={settingsForm.max_repair_attempts ?? 3}
                    onChange={(e) => setSettingsForm({ ...settingsForm, max_repair_attempts: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="border-t border-slate-800 pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs">
                  <div className="flex items-center gap-2">
                    <GitPullRequest className="h-4 w-4 text-indigo-400" />
                    <span className="font-medium text-slate-200">GitHub Link:</span>
                    {githubStatusQuery.data?.linked ? (
                      <span className="rounded-full border border-emerald-700 bg-emerald-950 px-2 py-0.5 text-emerald-300">
                        Linked as @{githubStatusQuery.data.username}
                      </span>
                    ) : workspaceQuery.data?.has_github_token ? (
                      <span className="rounded-full border border-amber-700 bg-amber-950 px-2 py-0.5 text-amber-300">
                        Token saved ({githubStatusQuery.data?.error ? "invalid/expired" : "checking..."})
                      </span>
                    ) : (
                      <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-400">
                        Not linked
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-slate-400">
                    When linked, DevFlow asks to update your GitHub after every approved task.
                  </span>
                </div>
                <div className="flex items-center gap-2 text-xs text-amber-300">
                  <AlertTriangle className="h-3.5 w-3.5" /> Leave blank to keep existing encrypted key.
                </div>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-300">
                      OpenAI Key {workspaceQuery.data?.openai_key_masked ? `(${workspaceQuery.data.openai_key_masked})` : ""}
                    </label>
                    <input
                      type="password"
                      value={settingsForm.openai_api_key || ""}
                      onChange={(e) => setSettingsForm({ ...settingsForm, openai_api_key: e.target.value })}
                      placeholder="sk-..."
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-300">
                      Anthropic Key {workspaceQuery.data?.anthropic_key_masked ? `(${workspaceQuery.data.anthropic_key_masked})` : ""}
                    </label>
                    <input
                      type="password"
                      value={settingsForm.anthropic_api_key || ""}
                      onChange={(e) => setSettingsForm({ ...settingsForm, anthropic_api_key: e.target.value })}
                      placeholder="sk-ant-..."
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-300">
                      GitHub Token {workspaceQuery.data?.github_token_masked ? `(${workspaceQuery.data.github_token_masked})` : ""}
                    </label>
                    <input
                      type="password"
                      value={settingsForm.github_token || ""}
                      onChange={(e) => setSettingsForm({ ...settingsForm, github_token: e.target.value })}
                      placeholder="ghp_..."
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-6 border-t border-slate-800 pt-4 text-xs text-slate-300">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={Boolean(settingsForm.require_plan_approval)}
                    onChange={(e) => setSettingsForm({ ...settingsForm, require_plan_approval: e.target.checked })}
                  />
                  Require Plan Approval
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={Boolean(settingsForm.require_final_approval)}
                    onChange={(e) => setSettingsForm({ ...settingsForm, require_final_approval: e.target.checked })}
                  />
                  Require Final Patch Approval
                </label>
              </div>

              <button
                type="submit"
                className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-500"
              >
                Save Workspace Settings
              </button>
            </form>
          </div>
        )}
      </main>
    </div>
  );
}
