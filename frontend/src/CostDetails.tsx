import type { Usage } from "./api";

export const STEP_NAMES: Record<string, string> = {
  agent_first_step: "Choose what to do",
  agent_next_step: "Read results and answer",
  embed_query: "Search Knowledge Base",
  kb_index: "Prepare Knowledge Base (once)",
  memory: "Update memory",
  resume_profile: "Read resume",
  job_ranking: "Rank jobs",
  label: "Label question and mood",
};

export const rupees = (value: number) => (value > 0 && value < 0.01 ? "under ₹0.01" : `₹${value.toFixed(2)}`);
export const tokens = (value: number) => value.toLocaleString("en-IN");

export function CostTable({ usage }: { usage: Usage }) {
  const rate = usage.cost_usd ? usage.cost_inr / usage.cost_usd : 0;
  return (
    <table className="w-full text-xs tabular-nums">
      <thead className="text-gray-600">
        <tr>
          <th className="py-1 text-left font-medium">Step</th>
          <th className="pl-3 text-right font-medium">Input</th>
          <th className="pl-3 text-right font-medium">Output</th>
          <th className="pl-3 text-right font-medium">Cost</th>
        </tr>
      </thead>
      <tbody>
        {usage.steps.map((s) => (
          <tr key={s.step} className="border-t border-black/10">
            <td className="py-1">{STEP_NAMES[s.step] ?? s.step}{s.calls > 1 && ` ×${s.calls}`}</td>
            <td className="pl-3 text-right">{tokens(s.input_tokens)}</td>
            <td className="pl-3 text-right">{tokens(s.output_tokens)}</td>
            <td className="pl-3 text-right">{rupees(s.cost_usd * rate)}</td>
          </tr>
        ))}
        <tr className="border-t border-black/30 font-semibold">
          <td className="py-1">Total</td>
          <td className="pl-3 text-right">{tokens(usage.input_tokens)}</td>
          <td className="pl-3 text-right">{tokens(usage.output_tokens)}</td>
          <td className="pl-3 text-right">{rupees(usage.cost_inr)}</td>
        </tr>
      </tbody>
    </table>
  );
}

export function MessageCost({ usage }: { usage: Usage }) {
  return (
    <details className="mt-1.5 text-xs text-gray-600">
      <summary className="cursor-pointer py-0.5">
        {tokens(usage.input_tokens + usage.output_tokens)} tokens, {rupees(usage.cost_inr)}
      </summary>
      <div className="mt-1 text-gray-800"><CostTable usage={usage} /></div>
    </details>
  );
}
