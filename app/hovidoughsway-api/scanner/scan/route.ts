import {NextResponse} from "next/server";
import {forwardBackend} from "../../../lib/backend";

export const runtime = "nodejs";

export async function POST(request: Request) {
  const body = await request.text();
  if (body.length > 20_000) {
    return NextResponse.json({detail: "Scan request is too large."}, {status: 413});
  }
  return forwardBackend("/v1/scanner/scan", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body,
  }, request);
}
