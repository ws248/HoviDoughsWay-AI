import {NextResponse} from "next/server";
import {forwardBackend} from "../../../lib/backend";
export const runtime = "nodejs";
type Context = {params: Promise<{segments?: string[]}>};
async function proxy(request: Request, context: Context) {
  const {segments = []} = await context.params;
  const suffix = segments.join("/");
  const valid = segments.length === 0 || (segments.length === 1 &&
    (suffix === "knowledge" || /^[0-9a-f-]{36}$/i.test(suffix)));
  if (!valid) return NextResponse.json({detail: "Not found."}, {status: 404});
  const body = request.method === "GET" ? undefined : await request.text();
  if (body && body.length > 60_000) return NextResponse.json({detail: "Request too large."}, {status: 413});
  return forwardBackend(`/v1/inquiries${suffix ? `/${suffix}` : ""}`, {
    method: request.method, body, headers: {"Content-Type": "application/json"},
  }, request);
}
export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
