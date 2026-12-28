/** Talks to Unsum's MCP server from the browser, with the same messages an assistant sends. */

export interface Tool {
  name: string;
  title?: string;
  description: string;
  annotations?: { title?: string };
}

export interface Answer {
  text: string;
  ms: number;
}

async function send<T>(method: string, params: Record<string, unknown> = {}): Promise<T> {
  const response = await fetch("/mcp", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  const reply = await response.json();
  if (!response.ok || reply.error) throw new Error(reply.error?.message ?? reply.detail ?? "The server did not answer");
  return reply.result as T;
}

export async function listTools(): Promise<Tool[]> {
  return (await send<{ tools: Tool[] }>("tools/list")).tools;
}

export async function callTool(name: string, args: Record<string, unknown>): Promise<Answer> {
  const began = performance.now();
  const result = await send<{ content: { text: string }[]; isError?: boolean }>("tools/call", { name, arguments: args });
  const text = result.content[0]?.text ?? "";
  if (result.isError) throw new Error(text);
  return { text: JSON.stringify(JSON.parse(text), null, 2), ms: Math.round(performance.now() - began) };
}
