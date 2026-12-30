export type User = { id: number; username: string; is_admin: boolean };
export type Job = { title: string; link: string; mode?: string; location?: string; experience?: string };
export type Step = { step: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number };
export type Usage = {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  cost_inr: number;
  steps: Step[];
};
export type Message = {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  text: string;
  extra: { sources: string[]; jobs: Job[] } | null;
  usage: Usage | null;
  created_at: string;
};

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "No connection. Check your internet and try again.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message = typeof data?.detail === "string" ? data.detail : "Something went wrong. Please try again.";
    throw new ApiError(response.status, message);
  }
  return data as T;
}

export const PAGE_SIZE = 50;

export const api = {
  me: () => call<User>("/me"),
  enter: (mode: "login" | "register", username: string, password: string) =>
    call<User>(`/${mode}`, { username, password }),
  logout: () => call<void>("/logout", {}),
  messages: (beforeId?: number) => call<Message[]>(`/messages${beforeId ? `?before_id=${beforeId}` : ""}`),
  send: (text: string) => call<Message>("/messages", { text }),
  conversationUsage: (id: number) => call<Usage>(`/conversations/${id}/usage`),
};
