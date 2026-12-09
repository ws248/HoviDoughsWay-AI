export function appBasePath() {
  if (typeof window === "undefined") return "";
  const path = window.location.pathname.replace(/\/+$/, "");
  const approvalSuffix = "/approvals";
  return path.endsWith(approvalSuffix)
    ? path.slice(0, -approvalSuffix.length)
    : path;
}

export function appApiPath(route: string) {
  return `${appBasePath()}/hovidoughsway-api/${route.replace(/^\/+/, "")}`;
}
