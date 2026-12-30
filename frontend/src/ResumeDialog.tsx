import { useEffect, useRef } from "react";

type Props = { hasResume: boolean; onFile: (file: File) => void; onDelete: () => void; onClose: () => void };

export function ResumeDialog({ hasResume, onFile, onDelete, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="resume-title"
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl p-6 shadow-lg backdrop:bg-black/40">
      <h2 id="resume-title" className="text-lg font-semibold">Upload your resume</h2>
      <p className="mt-1 text-sm text-gray-700">PDF or Word (.docx), up to 5 MB and 10 pages.</p>
      <h3 className="mt-4 text-sm font-semibold">What happens to your data</h3>
      <ul className="mt-1 list-disc space-y-1.5 pl-5 text-sm text-gray-700">
        <li>Your file is read once and not saved.</li>
        <li>Before anything is sent, we remove your email, phone number and links. We also remove your name if we
          can find it.</li>
        <li>The remaining text goes to Google Gemini through the hackathon organisers' server. They can see it
          in their logs, and we cannot delete it there.</li>
        <li>Alumnx Jobs gets only your skills, experience and education, to search for jobs.</li>
        <li>We save this skills profile and the job results in your chat. You can delete the profile here at any time.</li>
      </ul>
      <input ref={picker} type="file" hidden
        accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        onChange={(e) => { const file = e.target.files?.[0]; if (file) onFile(file); }} />
      <div className="mt-6 flex flex-wrap justify-end gap-2">
        {hasResume && (
          <button onClick={onDelete} className="mr-auto rounded-lg px-3 py-2 text-sm text-red-800 hover:bg-red-50">
            Delete saved profile
          </button>
        )}
        <button onClick={() => dialog.current?.close()} className="rounded-lg px-4 py-2 text-sm hover:bg-gray-100">
          Cancel
        </button>
        <button onClick={() => picker.current?.click()} autoFocus
          className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-[#064c44]">
          Agree and choose file
        </button>
      </div>
    </dialog>
  );
}
