export type DashboardData = {
  mode: "supervised";
  data_source: "supabase";
  system_health: number;
  agents_working: number;
  approvals_needed: number;
  metrics: {
    scanned: number;
    qualified: number;
    clients: number;
    revenue: number;
    mrr: number;
  };
  pipeline: Record<string, number>;
  activity: {time: string; message: string; status: string}[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function isDashboardData(value: unknown): value is DashboardData {
  if (
    !isRecord(value)
    || value.mode !== "supervised"
    || value.data_source !== "supabase"
    || typeof value.system_health !== "number"
    || typeof value.agents_working !== "number"
    || typeof value.approvals_needed !== "number"
    || !isRecord(value.metrics)
    || !isRecord(value.pipeline)
    || !Array.isArray(value.activity)
  ) return false;

  const metrics = value.metrics;
  const pipeline = value.pipeline;
  const metricFields = ["scanned", "qualified", "clients", "revenue", "mrr"];
  const pipelineFields = [
    "scanning", "qualified", "outreach", "engaged", "demo",
    "proposal", "onboarding", "live", "retention",
  ];
  return metricFields.every((field) => typeof metrics[field] === "number")
    && pipelineFields.every((field) => typeof pipeline[field] === "number")
    && value.activity.every((item: unknown) =>
      isRecord(item)
      && typeof item.time === "string"
      && typeof item.message === "string"
      && typeof item.status === "string"
    );
}
