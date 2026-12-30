import type { Job, Message, Mood } from "./api";
import { MessageCost } from "./CostDetails";
import { FormattedText } from "./FormattedText";
import { MOODS } from "./moods";

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

/** "3. Programs > 3.1 Accelerator > Week 1" is shown as "3.1 Accelerator > Week 1". */
const shortSource = (source: string) => source.split(" > ").slice(-2).join(" > ");

function Sources({ sources }: { sources: string[] }) {
  const names = sources.map(shortSource);
  if (names.length === 1) return <p className="mt-2 text-xs text-gray-600">Source: {names[0]}</p>;
  return (
    <details className="mt-2 text-xs text-gray-600">
      <summary className="cursor-pointer py-0.5">{names.length} sources</summary>
      <ul className="mt-1 list-disc space-y-0.5 pl-5">{names.map((n) => <li key={n}>{n}</li>)}</ul>
    </details>
  );
}

function JobCard({ job }: { job: Job }) {
  const facts = [job.mode, job.experience].filter(Boolean).join(", ");
  const matched = job.shared_skills !== undefined;
  return (
    <li className="rounded-lg border border-gray-200 bg-gray-50 p-3">
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium">{job.title}</p>
        {job.fit && (
          <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
            job.fit === "strong" ? "bg-green-100 text-green-900" : "bg-amber-100 text-amber-900"}`}>
            {job.fit === "strong" ? "Strong match" : "Partial match"}
          </span>
        )}
      </div>
      {job.company && <p className="text-sm text-gray-700">{job.company}</p>}
      {job.location && <p className="text-sm text-gray-600">{job.location}</p>}
      {facts && <p className="text-sm text-gray-600 first-letter:uppercase">{facts}</p>}
      {job.reason && <p className="mt-1.5 text-sm">{job.reason}</p>}
      {!!job.shared_skills?.length && (
        <p className="mt-1.5 text-sm"><span className="font-medium">You have:</span> {job.shared_skills.join(", ")}</p>
      )}
      {!!job.missing_skills?.length && (
        <p className="mt-0.5 text-sm"><span className="font-medium">Skills to add:</span> {job.missing_skills.join(", ")}</p>
      )}
      {matched && !job.portal_match && (
        <p className="mt-1.5 text-xs text-gray-600">Found by job title. Check the eligibility on the portal.</p>
      )}
      <a href={job.link} target="_blank" rel="noopener noreferrer"
        className="mt-1.5 inline-block text-sm font-medium text-brand underline underline-offset-2">
        View job<span className="sr-only">: {job.title}</span>
      </a>
    </li>
  );
}

function FeedbackButtons({ value, onChange }: { value: Mood | null; onChange: (rating: Mood | null) => void }) {
  return (
    <div role="group" aria-label="Rate this reply" className="-ml-1.5 mt-1.5 flex flex-wrap gap-1">
      {MOODS.map(({ mood, name, emoji }) => (
        <button key={mood} aria-pressed={value === mood} onClick={() => onChange(value === mood ? null : mood)}
          className={`rounded-full border px-2.5 py-1 text-xs ${value === mood
            ? "border-brand bg-brand/10 font-medium text-brand" : "border-transparent text-gray-600 hover:bg-gray-100"}`}>
          <span aria-hidden className="mr-0.5 align-middle text-lg leading-none">{emoji}</span> {name}
        </button>
      ))}
    </div>
  );
}

type Props = { message: Message; onFeedback: (rating: Mood | null) => void };

export function Bubble({ message, onFeedback }: Props) {
  const mine = message.role === "user";
  const { sources = [], jobs = [] } = message.extra ?? {};
  return (
    <li data-role={message.role} className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-[88%] rounded-xl px-3 py-2 shadow-xs sm:max-w-[75%] ${
        mine ? "rounded-tr-none bg-mine" : "rounded-tl-none bg-white"}`}>
        <span className="sr-only">{mine ? "You" : "Assistant"}:</span>
        <div className="break-words">
          {mine ? <p className="whitespace-pre-wrap">{message.text}</p> : <FormattedText text={message.text} />}
        </div>
        {jobs.length > 0 && <ul className="mt-2 space-y-2">{jobs.map((j) => <JobCard key={j.link} job={j} />)}</ul>}
        {sources.length > 0 && <Sources sources={sources} />}
        {message.usage && <MessageCost usage={message.usage} />}
        {!mine && <FeedbackButtons value={message.feedback} onChange={onFeedback} />}
        <p className="mt-0.5 text-right text-[11px] text-gray-600">{time(message.created_at)}</p>
      </div>
    </li>
  );
}
