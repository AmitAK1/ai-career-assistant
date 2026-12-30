import { Fragment, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, ApiError, PAGE_SIZE, type Message, type Mood, type Usage, type User } from "./api";
import { Bubble } from "./Bubble";
import { CostTable } from "./CostDetails";
import { ResumeDialog } from "./ResumeDialog";

const SUGGESTIONS = ["What programs do you offer?", "What is the fee of the Accelerator?", "Show me AI Engineer jobs"];

const day = (iso: string) => {
  const date = new Date(iso);
  const daysAgo = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 86_400_000);
  if (daysAgo === 0) return "Today";
  if (daysAgo === 1) return "Yesterday";
  return date.toLocaleDateString([], { day: "numeric", month: "long", year: "numeric" });
};

type Props = { user: User; onDashboard: () => void; onLogout: () => void };

export function Chat({ user, onDashboard, onLogout }: Props) {
  const [messages, setMessages] = useState<Message[]>();
  const [hasOlder, setHasOlder] = useState(false);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [chatCost, setChatCost] = useState<Usage>();
  const [hasResume, setHasResume] = useState(!!user.has_resume);
  const [resumeOpen, setResumeOpen] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const heightBefore = useRef<number>(undefined); // set while older messages load

  function fail(problem: unknown) {
    if (problem instanceof ApiError && problem.status === 401) onLogout();
    else setError((problem as Error).message);
  }

  async function reload() {
    const latest = await api.messages();
    setMessages(latest);
    setHasOlder(latest.length === PAGE_SIZE);
  }

  useEffect(() => {
    reload().catch(fail);
  }, []);

  // Show the latest question and the start of its answer. When older messages
  // load, keep the reading position instead.
  useLayoutEffect(() => {
    const box = list.current;
    if (!box) return;
    if (heightBefore.current !== undefined) {
      box.scrollTop = box.scrollHeight - heightBefore.current;
    } else {
      const questions = box.querySelectorAll<HTMLElement>("[data-role=user]");
      box.scrollTop = (questions[questions.length - 1]?.offsetTop ?? 0) - 12;
    }
    heightBefore.current = undefined;
  }, [messages, sending]);

  useLayoutEffect(() => {
    const box = input.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${Math.min(box.scrollHeight, 140)}px`;
  }, [draft]);

  async function loadOlder() {
    try {
      const older = await api.messages(messages![0].id);
      heightBefore.current = list.current!.scrollHeight;
      setHasOlder(older.length === PAGE_SIZE);
      setMessages([...older, ...messages!]);
    } catch (problem) {
      fail(problem);
    }
  }

  /** Show the user's message at once, run the request, then load the saved result. */
  async function run(text: string, request: () => Promise<unknown>, onError?: () => void) {
    if (sending || !messages) return;
    const before = messages;
    const temporary: Message = {
      id: -1, conversation_id: before.at(-1)?.conversation_id ?? 0, role: "user", text,
      extra: null, usage: null, feedback: null, created_at: new Date().toISOString(),
    };
    setMessages([...before, temporary]);
    setError("");
    setChatCost(undefined);
    setSending(true);
    try {
      await request();
      await reload(); // brings the saved question and answer with their real ids
    } catch (problem) {
      setMessages(before);
      onError?.();
      fail(problem);
    } finally {
      setSending(false);
      input.current?.focus();
    }
  }

  function send(value: string) {
    const text = value.trim();
    if (!text) return;
    setDraft("");
    run(text, () => api.send(text), () => setDraft(text)); // nothing typed is lost
  }

  function uploadResume(file: File) {
    setResumeOpen(false);
    run("Uploaded a resume", async () => {
      await api.uploadResume(file);
      setHasResume((await api.me()).has_resume ?? false);
    });
  }

  async function deleteResume() {
    setResumeOpen(false);
    try {
      await api.deleteResume();
      setHasResume(false);
    } catch (problem) {
      fail(problem);
    }
  }

  async function giveFeedback(id: number, rating: Mood | null) {
    const show = (value: Mood | null) => {
      heightBefore.current = list.current!.scrollHeight - list.current!.scrollTop; // stay where the user is reading
      setMessages((all) => all?.map((m) => (m.id === id ? { ...m, feedback: value } : m)));
    };
    const before = messages!.find((m) => m.id === id)!.feedback;
    show(rating);
    try {
      await api.giveFeedback(id, rating);
    } catch (problem) {
      show(before);
      fail(problem);
    }
  }

  async function toggleCost() {
    const last = messages?.at(-1);
    if (chatCost || !last) return setChatCost(undefined);
    try {
      setChatCost((await api.conversation(last.conversation_id)).usage ?? undefined);
    } catch (problem) {
      fail(problem);
    }
  }

  async function logout() {
    await api.logout().catch(() => {});
    onLogout();
  }

  const headerButton = "rounded-lg px-3 py-2 text-sm hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-white";
  return (
    <div className="mx-auto flex h-dvh max-w-3xl flex-col bg-paper shadow-md">
      <header className="flex items-center gap-3 bg-brand px-4 py-2.5 text-white">
        <div aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-white/20 font-semibold">A</div>
        <div className="min-w-0 flex-1">
          <h1 className="truncate font-semibold">Alumnx Assistant</h1>
          <p className="truncate text-xs text-white/85">{sending ? "typing…" : `Signed in as ${user.username}`}</p>
        </div>
        {user.is_admin && <button onClick={onDashboard} className={headerButton}>Dashboard</button>}
        {user.is_admin && !!messages?.length && (
          <button onClick={toggleCost} aria-expanded={!!chatCost} className={headerButton}>Chat cost</button>
        )}
        <button onClick={logout} className={headerButton}>Log out</button>
      </header>

      {chatCost && (
        <section aria-label="Cost of this conversation" className="border-b border-gray-300 bg-white px-4 py-3">
          <h2 className="mb-1 text-sm font-semibold">Cost of the current conversation</h2>
          <CostTable usage={chatCost} />
        </section>
      )}

      <div ref={list} className="relative flex-1 overflow-y-auto px-3 py-4 sm:px-6">
        {hasOlder && (
          <button onClick={loadOlder} className="mx-auto mb-4 block rounded-full bg-white px-4 py-1.5 text-sm text-brand shadow-xs">
            Load older messages
          </button>
        )}
        {messages?.length === 0 && (
          <div className="mx-auto mt-10 max-w-sm rounded-xl bg-white p-5 shadow-xs">
            <p className="font-medium">Hi {user.username}, what would you like to know?</p>
            <ul className="mt-3 space-y-2">
              {SUGGESTIONS.map((s) => (
                <li key={s}>
                  <button onClick={() => send(s)}
                    className="w-full rounded-lg border border-gray-300 px-3 py-2 text-left text-sm text-brand hover:bg-gray-50">
                    {s}
                  </button>
                </li>
              ))}
              <li>
                <button onClick={() => setResumeOpen(true)}
                  className="w-full rounded-lg bg-brand px-3 py-2 text-left text-sm font-medium text-white hover:bg-[#064c44]">
                  Upload my resume and find matching jobs
                </button>
              </li>
            </ul>
          </div>
        )}
        <ol aria-live="polite" className="space-y-2">
          {messages?.map((message, i) => {
            const previous = messages[i - 1];
            const newDay = !previous || day(previous.created_at) !== day(message.created_at);
            const newChat = previous && previous.conversation_id !== message.conversation_id;
            return (
              <Fragment key={message.id}>
                {(newDay || newChat) && (
                  <li className="py-2 text-center">
                    <span className="rounded-md bg-white/90 px-3 py-1 text-xs text-gray-700 shadow-xs">
                      {newDay ? day(message.created_at) : "New conversation"}
                    </span>
                  </li>
                )}
                <Bubble message={message} onFeedback={(rating) => giveFeedback(message.id, rating)} />
              </Fragment>
            );
          })}
        </ol>
        {sending && (
          <div role="status" className="mt-2 flex w-fit gap-1.5 rounded-xl rounded-tl-none bg-white px-4 py-3.5 shadow-xs">
            <span className="sr-only">The assistant is typing</span>
            {[0, 0.2, 0.4].map((delay) => (
              <span key={delay} className="typing-dot size-2 rounded-full bg-gray-500" style={{ animationDelay: `${delay}s` }} />
            ))}
          </div>
        )}
      </div>

      {error && <p role="alert" className="bg-red-50 px-4 py-2 text-sm text-red-800">{error}</p>}
      <form onSubmit={(e) => { e.preventDefault(); send(draft); }} className="flex items-end gap-2 bg-[#f0f2f1] px-3 py-2.5">
        <button type="button" onClick={() => setResumeOpen(true)} disabled={sending || !messages}
          aria-label="Upload resume" title="Upload resume"
          className="grid size-11 shrink-0 place-items-center rounded-full text-gray-700 hover:bg-black/5 disabled:opacity-50">
          <svg aria-hidden viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth="1.8"
            strokeLinecap="round" strokeLinejoin="round">
            <path d="M20.5 11.5 12 20a5.5 5.5 0 0 1-7.8-7.8l8.9-8.9a3.7 3.7 0 0 1 5.2 5.2l-8.8 8.8a1.8 1.8 0 0 1-2.6-2.6l8-8" />
          </svg>
        </button>
        <textarea ref={input} value={draft} rows={1} maxLength={2000} aria-label="Message" placeholder="Type a message"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send(draft);
            }
          }}
          className="max-h-36 min-h-11 flex-1 resize-none rounded-3xl bg-white px-4 py-2.5 focus:outline-2 focus:outline-brand" />
        <button disabled={!draft.trim() || sending || !messages}
          className="h-11 rounded-full bg-brand px-5 font-medium text-white hover:bg-[#064c44] disabled:bg-gray-400">
          Send
        </button>
      </form>
      {resumeOpen && (
        <ResumeDialog hasResume={hasResume} onFile={uploadResume} onDelete={deleteResume}
          onClose={() => setResumeOpen(false)} />
      )}
    </div>
  );
}
