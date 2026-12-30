import type { ReactNode } from "react";

/** Bold parts of one line. React escapes the text, so no HTML can get in. */
function bold(line: string): ReactNode[] {
  return line.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));
}

/** The small part of Markdown the assistant uses: bold text and bullet lists. */
export function FormattedText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let bullets: ReactNode[] = [];
  const closeList = () => {
    if (bullets.length) blocks.push(<ul key={blocks.length} className="my-1 list-disc space-y-1 pl-5">{bullets}</ul>);
    bullets = [];
  };
  for (const line of text.split("\n")) {
    const bullet = line.match(/^(\s*)[*•-]\s+(.*)$/);
    if (bullet) {
      bullets.push(<li key={bullets.length} className={bullet[1].length > 1 ? "ml-5" : ""}>{bold(bullet[2])}</li>);
    } else if (line.trim()) {
      closeList();
      blocks.push(<p key={blocks.length} className="my-1">{bold(line)}</p>);
    }
  }
  closeList();
  return <>{blocks}</>;
}
