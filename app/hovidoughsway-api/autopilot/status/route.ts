import {forwardBackend} from "../../../lib/backend";

export const runtime = "nodejs";

export async function GET(request: Request) {
  return forwardBackend("/v1/autopilot/status", undefined, request);
}
