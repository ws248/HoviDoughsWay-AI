import {NextResponse} from "next/server";

const backendUrl = (process.env.HOVIDOUGHSWAY_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export async function forwardBackend(
  path: string,
  init?: RequestInit,
  incomingRequest?: Request,
) {
  try {
    const headers = new Headers(init?.headers);
    for (const name of ["authorization", "x-organization-id"]) {
      const value = incomingRequest?.headers.get(name);
      if (value) headers.set(name, value);
    }
    const response = await fetch(`${backendUrl}${path}`, {
      ...init,
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    const body = await response.text();
    return new NextResponse(body, {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return NextResponse.json(
      {detail: "FastAPI backend is unavailable."},
      {status: 503, headers: {"Cache-Control": "no-store"}},
    );
  }
}
