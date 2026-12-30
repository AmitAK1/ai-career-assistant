export type User = { id: number; username: string; is_admin: boolean; has_resume?: boolean };
export type Job = {
  title: string;
  link: string;
  company?: string;
  mode?: string;
  location?: string;
  experience?: string;
  // Only for jobs matched to a resume:
  fit?: "strong" | "partial";
  reason?: string;
  shared_skills?: string[];
  missing_skills?: string[];
  portal_match?: boolean;
};
export type Step = { step: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number };
export type Usage = {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  cost_inr: number;
  steps: Step[];
};
export type Mood = "happy" | "neutral" | "not_happy";
export type Dashboard = {
  inr_per_usd: number;
  cost_today_usd: number;
  site_limit_usd: number;
  totals: {
    users: number; active_users: number; conversations: number; questions: number; failed: number;
    input_tokens: number; output_tokens: number; cost_usd: number;
  };
  steps: Step[];
  users: {
    username: string; conversations: number; questions: number; tokens: number; cost_usd: number;
    last_question_at: string | null;
  }[];
  system_cost_usd: number;
  conversations: {
    id: number; username: string; started_at: string; questions: number; unanswered: number; tokens: number;
    cost_usd: number;
  }[];
  question_types: { type: string; questions: number }[];
  human_feedback: Record<Mood, number>;
  ai_sentiment: Record<Mood, number>;
  unanswered: { text: string; times: number; last_asked_at: string }[];
  per_day: { day: string; questions: number; cost_usd: number }[];
};
export type ConversationDetails = {
  usage: Usage | null;
  questions: {
    id: number; asked_at: string; type: string; failed: boolean; unanswered: boolean;
    human_feedback: Mood | null; ai_sentiment: Mood | null; usage: Usage | null;
  }[];
};
export type Range = "7" | "30" | "all";
export type Message = {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  text: string;
  extra: { sources: string[]; jobs: Job[] } | null;
  usage: Usage | null; // only for admins
  feedback: Mood | null;
  created_at: string;
};

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

function post(body: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

async function call<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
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
    call<User>(`/${mode}`, post({ username, password })),
  logout: () => call<void>("/logout", post({})),
  messages: (beforeId?: number) => call<Message[]>(`/messages${beforeId ? `?before_id=${beforeId}` : ""}`),
  send: (text: string) => call<Message>("/messages", post({ text })),
  uploadResume: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return call<Message>("/resume", { method: "POST", body });
  },
  deleteResume: () => call<void>("/resume", { method: "DELETE" }),
  giveFeedback: (id: number, rating: Mood | null) =>
    call<void>(`/messages/${id}/feedback`, { ...post({ rating }), method: "PUT" }),
  dashboard: (days: Range) => call<Dashboard>(`/admin/dashboard?days=${days}`),
  conversation: (id: number) => call<ConversationDetails>(`/admin/conversations/${id}`),
};
