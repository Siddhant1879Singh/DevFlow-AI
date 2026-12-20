"use client";

import React, { useMemo } from "react";
import ReactFlow, {
  Background,
  Controls,
  Edge,
  Node,
  MarkerType,
} from "reactflow";
import "reactflow/dist/style.css";

interface Checkpoint {
  stage: string;
  status: string;
  duration_ms?: number | null;
}

const ORDERED_NODES: { id: string; label: string; x: number; y: number }[] = [
  { id: "task_intake", label: "Task Intake", x: 0, y: 80 },
  { id: "issue_analysis", label: "Issue Analysis", x: 150, y: 80 },
  { id: "repo_inspection", label: "Repo Inspection", x: 300, y: 80 },
  { id: "planning", label: "Planning", x: 450, y: 80 },
  { id: "plan_approval", label: "Plan Approval", x: 600, y: 80 },
  { id: "code_implementation", label: "Coding Agent", x: 750, y: 80 },
  { id: "test_generation", label: "Test Agent", x: 750, y: 190 },
  { id: "sandbox_execution", label: "Sandbox Exec", x: 600, y: 190 },
  { id: "repair", label: "Self-Repair", x: 450, y: 290 },
  { id: "code_review", label: "Code Review", x: 450, y: 190 },
  { id: "quality_gates", label: "Quality Gates", x: 300, y: 190 },
  { id: "final_approval", label: "Human Approval", x: 150, y: 190 },
  { id: "final_report", label: "Final Report", x: 0, y: 190 },
];

const EDGE_DEFS: [string, string, string?][] = [
  ["task_intake", "issue_analysis"],
  ["issue_analysis", "repo_inspection"],
  ["repo_inspection", "planning"],
  ["planning", "plan_approval"],
  ["plan_approval", "code_implementation"],
  ["code_implementation", "test_generation"],
  ["test_generation", "sandbox_execution"],
  ["sandbox_execution", "code_review", "pass"],
  ["sandbox_execution", "repair", "fail"],
  ["repair", "sandbox_execution", "retry"],
  ["code_review", "quality_gates"],
  ["quality_gates", "final_approval"],
  ["final_approval", "final_report"],
];

export function WorkflowGraph({
  checkpoints,
  currentStage,
}: {
  checkpoints: Checkpoint[];
  currentStage: string;
}) {
  const stageStatus = useMemo(() => {
    const map: Record<string, string> = {};
    for (const cp of checkpoints) {
      map[cp.stage] = cp.status;
    }
    return map;
  }, [checkpoints]);

  const nodes: Node[] = useMemo(
    () =>
      ORDERED_NODES.map((n) => {
        const st = stageStatus[n.id];
        const isCurrent = currentStage === n.id;
        let bg = "#0f172a";
        let border = "#334155";
        let color = "#94a3b8";

        if (st === "completed") {
          bg = "#064e3b";
          border = "#10b981";
          color = "#ecfdf5";
        } else if (st === "paused") {
          bg = "#78350f";
          border = "#f59e0b";
          color = "#fffbeb";
        } else if (st === "failed") {
          bg = "#7f1d1d";
          border = "#ef4444";
          color = "#fef2f2";
        } else if (st === "entered" || isCurrent) {
          bg = "#1e3a8a";
          border = "#3b82f6";
          color = "#eff6ff";
        }

        return {
          id: n.id,
          position: { x: n.x, y: n.y },
          data: {
            label: (
              <div className="text-center font-medium leading-tight">
                <div>{n.label}</div>
                {st && (
                  <div className="text-[9px] uppercase opacity-75 mt-0.5">
                    {st}
                  </div>
                )}
              </div>
            ),
          },
          style: {
            background: bg,
            border: `1.5px solid ${border}`,
            color,
            borderRadius: 8,
            width: 122,
            padding: "8px 6px",
          },
        };
      }),
    [stageStatus, currentStage]
  );

  const edges: Edge[] = useMemo(
    () =>
      EDGE_DEFS.map(([source, target, label], idx) => ({
        id: `e-${idx}-${source}-${target}`,
        source,
        target,
        label,
        animated: currentStage === source,
        style: { stroke: label === "fail" ? "#ef4444" : label === "retry" ? "#f59e0b" : "#475569" },
        labelStyle: { fill: "#cbd5e1", fontSize: 10 },
        markerEnd: { type: MarkerType.ArrowClosed, color: "#64748b" },
      })),
    [currentStage]
  );

  return (
    <div className="h-[360px] w-full rounded-lg border border-slate-800 bg-slate-950/60 overflow-hidden">
      <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
        <Background color="#1e293b" gap={18} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
