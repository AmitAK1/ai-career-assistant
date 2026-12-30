import { Fragment, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, type ConversationDetails, type Dashboard, type Mood, type Range } from "./api";
import { CostTable, rupees, STEP_NAMES, tokens } from "./CostDetails";
import { MOODS } from "./moods";

const RANGES: [Range, string][] = [["7", "Last 7 days"], ["30", "Last 30 days"], ["all", "All time"]];
const TYPE_NAMES: Record<string, string> = {
  programs: "Programs", fees: "Fees and payment", schedule: "Dates and timings", company: "About Alumnx",
  success_stories: "Success stories", jobs: "Jobs", resume_upload: "Resume upload", career: "Career advice",
  small_talk: "Greetings and small talk", other: "Other", not_labelled: "Not labelled yet",
};

const dateTime = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const shortDay = (day: string) =>
  new Date(`${day}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const plural = (n: number, word: string) => `${n.toLocaleString("en-IN")} ${word}${n === 1 ? "" : "s"}`;

function Card({ title, note, wide, children }: { title: string; note?: string; wide?: boolean; children: ReactNode }) {
  return (
    <section className={`min-w-0 rounded-xl bg-white p-4 shadow-xs sm:p-5 ${wide ? "lg:col-span-2" : ""}`}>
      <h2 className="font-semibold">{title}</h2>
      {note && <p className="mt-0.5 text-sm text-gray-600">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Tile({ name, value, note }: { name: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl bg-white p-4 shadow-xs">
      <dt className="text-sm text-gray-600">{name}</dt>
      <dd className="mt-1 text-2xl font-semibold">{value}</dd>
      {note && <dd className="mt-0.5 text-xs text-gray-600">{note}</dd>}
    </div>
  );
}

const Empty = ({ children }: { children: ReactNode }) => <p className="text-sm text-gray-600">{children}</p>;

type TableProps = { head: string[]; textColumns?: number[]; wideOnly?: number[]; children: ReactNode };
const WIDE = "hidden sm:table-cell"; // left out on phones, so the cost stays visible

/** The first column is text, the others are numbers unless listed in textColumns. */
function Table({ head, textColumns = [], wideOnly = [], children }: TableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm tabular-nums [&_td]:py-2 [&_td:not(:first-child)]:pl-4 [&_th:not(:first-child)]:pl-4">
        <thead className="text-gray-600">
          <tr>
            {head.map((h, i) => (
              <th key={h} className={`whitespace-nowrap pb-1 font-medium ${i === 0 || textColumns.includes(i) ? "text-left" : "text-right"} ${wideOnly.includes(i) ? WIDE : ""}`}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function DayChart({ days, format }: { days: { day: string; value: number }[]; format: (value: number) => string }) {
  const [active, setActive] = useState<number>();
  const top = Math.max(...days.map((d) => d.value));
  const shown = active === undefined ? undefined : days[active];
  return (
    <figure>
      <p className="mb-1 h-5 text-sm" aria-hidden>
        {shown ? <><span className="font-semibold">{format(shown.value)}</span> on {shortDay(shown.day)}</>
          : <span className="text-gray-600">Highest day: {format(top)}</span>}
      </p>
      <div aria-hidden className="flex h-32 border-b border-[#c2c2c2]" onMouseLeave={() => setActive(undefined)}>
        {days.map((d, i) => (
          <div key={d.day} onMouseEnter={() => setActive(i)} onClick={() => setActive(i)}
            className={`flex h-full flex-1 items-end justify-center px-px ${active === i ? "bg-gray-100" : ""}`}>
            {d.value > 0 && (
              <div className="w-full max-w-6 rounded-t bg-chart" style={{ height: `max(2px, ${(d.value / top) * 100}%)` }} />
            )}
          </div>
        ))}
      </div>
      <div aria-hidden className="mt-1 flex justify-between text-xs text-gray-600">
        <span>{shortDay(days[0].day)}</span><span>{shortDay(days[days.length - 1].day)}</span>
      </div>
      <details className="mt-2 text-sm text-gray-600">
        <summary className="cursor-pointer">Show as table</summary>
        <Table head={["Day", "Value"]}>
          {days.filter((d) => d.value > 0).map((d) => (
            <tr key={d.day} className="border-t border-gray-200"><td>{shortDay(d.day)}</td><td className="text-right">{format(d.value)}</td></tr>
          ))}
        </Table>
      </details>
    </figure>
  );
}

function MoodBar({ title, note, counts, empty }: { title: string; note: string; counts: Record<Mood, number>; empty: string }) {
  const total = MOODS.reduce((sum, m) => sum + counts[m.mood], 0);
  return (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="text-sm text-gray-600">{note}</p>
      {total === 0 ? <div className="mt-3"><Empty>{empty}</Empty></div> : (
        <>
          <div aria-hidden className="mt-3 flex h-5 gap-0.5 overflow-hidden rounded">
            {MOODS.filter((m) => counts[m.mood]).map((m) => (
              <div key={m.mood} title={`${m.name}: ${counts[m.mood]}`} style={{ flexGrow: counts[m.mood], background: m.color }} />
            ))}
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            {MOODS.map((m) => (
              <li key={m.mood} className="flex items-center gap-1.5">
                <span aria-hidden className="size-2.5 rounded-sm" style={{ background: m.color }} />
                <span aria-hidden className="text-lg leading-none">{m.emoji}</span> {m.name}
                <span className="font-semibold">{counts[m.mood]}</span>
                <span className="text-gray-600">{Math.round((counts[m.mood] / total) * 100)}%</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

const moodName = (mood: Mood | null) => {
  const found = MOODS.find((m) => m.mood === mood);
  return found ? `${found.emoji} ${found.name}` : "–";
};

function Conversation({ id, onError }: { id: number; onError: (problem: unknown) => void }) {
  const [details, setDetails] = useState<ConversationDetails>();
  useEffect(() => {
    api.conversation(id).then(setDetails, onError);
  }, [id]);
  if (!details) return <Empty>Loading…</Empty>;
  return (
    <div className="grid gap-5 xl:grid-cols-[3fr_2fr]">
      <div className="min-w-0">
        <h3 className="mb-1 text-sm font-semibold">Cost by question</h3>
        <Table head={["Asked", "Type", "User feedback", "AI sentiment", "Tokens", "Cost"]} textColumns={[1, 2, 3]}>
          {details.questions.map((q) => (
            <tr key={q.id} className="border-t border-gray-300">
              <td className="whitespace-nowrap">{dateTime(q.asked_at)}</td>
              <td>{TYPE_NAMES[q.type] ?? q.type}{q.failed && " (failed)"}{q.unanswered && " (no answer in the Knowledge Base)"}</td>
              <td className="whitespace-nowrap">{moodName(q.human_feedback)}</td>
              <td className="whitespace-nowrap">{moodName(q.ai_sentiment)}</td>
              <td className="text-right">{q.usage ? tokens(q.usage.input_tokens + q.usage.output_tokens) : 0}</td>
              <td className="text-right">{rupees(q.usage?.cost_inr ?? 0)}</td>
            </tr>
          ))}
        </Table>
      </div>
      <div className="min-w-0">
        <h3 className="mb-1 text-sm font-semibold">Cost by step</h3>
        {details.usage ? <CostTable usage={details.usage} /> : <Empty>No cost recorded.</Empty>}
      </div>
    </div>
  );
}

export function AdminDashboard({ onBack, onLogout }: { onBack: () => void; onLogout: () => void }) {
  const [range, setRange] = useState<Range>("30");
  const [data, setData] = useState<Dashboard>();
  const [error, setError] = useState("");
  const [open, setOpen] = useState<number>();

  function fail(problem: unknown) {
    if (problem instanceof ApiError && problem.status === 401) onLogout();
    else setError((problem as Error).message);
  }

  useEffect(() => {
    let current = true; // ignore an old answer after the range changed
    setError("");
    api.dashboard(range).then((d) => current && setData(d), (problem) => current && fail(problem));
    return () => { current = false; };
  }, [range]);

  const button = "rounded-lg px-3 py-2 text-sm hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-white";
  return (
    <div className="min-h-full">
      <header className="bg-brand text-white">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-3">
          <h1 className="min-w-0 flex-1 truncate font-semibold">Dashboard</h1>
          <button onClick={onBack} className={button}>Back to chat</button>
          <button onClick={() => api.logout().catch(() => {}).then(onLogout)} className={button}>Log out</button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-4 px-4 py-5">
        <div role="group" aria-label="Time range" className="flex w-fit gap-1 rounded-lg bg-white p-1 shadow-xs">
          {RANGES.map(([value, name]) => (
            <button key={value} aria-pressed={range === value} onClick={() => setRange(value)}
              className={`rounded-md px-3 py-1.5 text-sm ${range === value ? "bg-brand font-medium text-white" : "hover:bg-gray-100"}`}>
              {name}
            </button>
          ))}
        </div>
        {error && <p role="alert" className="rounded-lg bg-red-50 px-4 py-2 text-sm text-red-800">{error}</p>}
        {data && <Numbers data={data} open={open} onOpen={setOpen} onError={fail} />}
      </main>
    </div>
  );
}

type NumbersProps = { data: Dashboard; open?: number; onOpen: (id?: number) => void; onError: (problem: unknown) => void };

function Numbers({ data, open, onOpen, onError }: NumbersProps) {
  const { totals } = data;
  const inr = (usd: number) => rupees(usd * data.inr_per_usd);
  const dayNote = `Last ${data.per_day.length} days, Indian time`;
  const mostAsked = Math.max(1, ...data.question_types.map((t) => t.questions));
  return (
    <>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Tile name="Active users" value={tokens(totals.active_users)} note={`of ${plural(totals.users, "account")}`} />
        <Tile name="Conversations" value={tokens(totals.conversations)} />
        <Tile name="Questions" value={tokens(totals.questions)} note={totals.failed ? `${totals.failed} failed` : undefined} />
        <Tile name="Tokens" value={tokens(totals.input_tokens + totals.output_tokens)}
          note={`${tokens(totals.input_tokens)} in, ${tokens(totals.output_tokens)} out`} />
        <Tile name="AI cost" value={inr(totals.cost_usd)} note={`$${totals.cost_usd.toFixed(4)}`} />
        <Tile name="Cost per question" value={totals.questions ? inr(totals.cost_usd / totals.questions) : "–"} note="all steps included" />
      </dl>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Questions per day" note={dayNote}>
          <DayChart days={data.per_day.map((d) => ({ day: d.day, value: d.questions }))} format={(v) => plural(v, "question")} />
        </Card>
        <Card title="AI cost per day"
          note={`Last 24 hours: ${inr(data.cost_today_usd)} of the ${inr(data.site_limit_usd)} daily limit for all users`}>
          <DayChart days={data.per_day.map((d) => ({ day: d.day, value: d.cost_usd * data.inr_per_usd }))} format={rupees} />
        </Card>

        <Card title="User satisfaction" wide note="What users told us and what the AI thinks are never added together.">
          <div className="grid gap-6 md:grid-cols-2 md:gap-8">
            <MoodBar title="Feedback from users" note="Buttons they pressed under a reply" counts={data.human_feedback}
              empty="No user has rated a reply in this period." />
            <MoodBar title="Sentiment judged by AI" note="Only for questions without user feedback" counts={data.ai_sentiment}
              empty="No questions without feedback in this period." />
          </div>
        </Card>

        <Card title="What people ask about">
          {data.question_types.length === 0 ? <Empty>No questions in this period.</Empty> : (
            <ul className="space-y-2.5">
              {data.question_types.map((t) => (
                <li key={t.type} className="grid grid-cols-[9.5rem_1fr] items-center gap-3 text-sm">
                  <span>{TYPE_NAMES[t.type] ?? t.type}</span>
                  <span className="flex items-center gap-2">
                    <span aria-hidden className="h-3.5 rounded-r bg-chart" style={{ width: `${(t.questions / mostAsked) * 80}%` }} />
                    <span className="tabular-nums">{t.questions}</span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Questions without an answer" note="Not in the Knowledge Base. Add these topics to improve the assistant.">
          {data.unanswered.length === 0 ? <Empty>None in this period.</Empty> : (
            <div className="max-h-80 overflow-y-auto">
              <Table head={["Question", "Times", "Last asked"]}>
                {data.unanswered.map((q) => (
                  <tr key={q.text} className="border-t border-gray-200 align-top">
                    <td className="break-words">{q.text}</td>
                    <td className="text-right">{q.times}</td>
                    <td className="whitespace-nowrap text-right">{dateTime(q.last_asked_at)}</td>
                  </tr>
                ))}
              </Table>
            </div>
          )}
        </Card>

        <Card title="Cost by user">
          <Table head={["User", "Conversations", "Questions", "Tokens", "Cost"]} wideOnly={[1]}>
            {data.users.map((u) => (
              <tr key={u.username} className="border-t border-gray-200">
                <td>{u.username}</td>
                <td className={`text-right ${WIDE}`}>{u.conversations}</td>
                <td className="text-right">{u.questions}</td>
                <td className="text-right">{tokens(u.tokens)}</td>
                <td className="text-right">{inr(u.cost_usd)}</td>
              </tr>
            ))}
            {data.system_cost_usd > 0 && (
              <tr className="border-t border-gray-200 text-gray-600">
                <td colSpan={3}>Preparing the Knowledge Base (no user)</td>
                <td className={WIDE} />
                <td className="text-right">{inr(data.system_cost_usd)}</td>
              </tr>
            )}
          </Table>
        </Card>
        <Card title="Cost by step">
          <Table head={["Step", "Calls", "Input", "Output", "Cost"]}>
            {data.steps.map((s) => (
              <tr key={s.step} className="border-t border-gray-200">
                <td>{STEP_NAMES[s.step] ?? s.step}</td>
                <td className="text-right">{tokens(s.calls)}</td>
                <td className="text-right">{tokens(s.input_tokens)}</td>
                <td className="text-right">{tokens(s.output_tokens)}</td>
                <td className="text-right">{inr(s.cost_usd)}</td>
              </tr>
            ))}
          </Table>
        </Card>

        <Card title="Conversations" wide note="The latest 50. Open one to see its cost by question and step. Messages are not shown, to protect privacy.">
          {data.conversations.length === 0 ? <Empty>No conversations in this period.</Empty> : (
            <Table head={["Started", "User", "Questions", "No answer", "Tokens", "Cost", ""]} textColumns={[1]} wideOnly={[2, 3, 4]}>
              {data.conversations.map((c) => (
                <Fragment key={c.id}>
                  <tr className="border-t border-gray-200">
                    <td className="whitespace-nowrap">{dateTime(c.started_at)}</td>
                    <td>{c.username}</td>
                    <td className={`text-right ${WIDE}`}>{c.questions}</td>
                    <td className={`text-right ${WIDE}`}>{c.unanswered}</td>
                    <td className={`text-right ${WIDE}`}>{tokens(c.tokens)}</td>
                    <td className="text-right">{inr(c.cost_usd)}</td>
                    <td className="text-right">
                      <button aria-expanded={open === c.id} onClick={() => onOpen(open === c.id ? undefined : c.id)}
                        className="font-medium text-brand underline underline-offset-2">
                        {open === c.id ? "Close" : "Details"}
                      </button>
                    </td>
                  </tr>
                  {open === c.id && (
                    <tr><td colSpan={7}><div className="mb-2 rounded-lg bg-gray-50 p-4"><Conversation id={c.id} onError={onError} /></div></td></tr>
                  )}
                </Fragment>
              ))}
            </Table>
          )}
        </Card>
      </div>
    </>
  );
}
