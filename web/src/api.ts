export interface Citation {
  n: number;
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  section_id: string;
  section_title: string;
  page: number | null;
  version: number;
  effective_date: string;
  text: string;
  highlight: [number, number][];
  superseded_by: string | null;
}

export interface Sentence {
  text: string;
  citations: number[];
  supported: boolean;
  check_note?: string | null;
}

export interface Answer {
  question: string;
  language: "en" | "bn" | "banglish" | "mixed";
  mode: "extractive" | "generated";
  abstained: boolean;
  sentences: Sentence[];
  citations: Citation[];
  notes: string[];
  closest: Citation[];
  corpus_version: string;
  provider: string | null;
  model: string | null;
  fallback_reason: string | null;
  text: string;
}

export type Trace = Record<string, unknown>;

export type AskEvent =
  | { type: "status"; state: "searching" | "writing" | "checking" | "cached" }
  | { type: "retrieved"; language: string; support: number; count: number; rewritten: string }
  | { type: "sentence"; index: number; text: string; citations: number[]; new_citations: Citation[] }
  | { type: "dropped"; text: string; reason: string }
  | { type: "flag"; index: number; supported: boolean }
  | { type: "fallback"; reason: string }
  | { type: "done"; answer: Answer; trace: Trace };

export class HttpError extends Error {
  constructor(
    public status: number,
    message: string,
    public retryAfter?: number,
  ) {
    super(message);
  }
}

async function errorFrom(res: Response): Promise<HttpError> {
  let detail = res.statusText;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
    else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
  } catch {
    /* not JSON */
  }
  const retry = Number(res.headers.get("retry-after") ?? "") || undefined;
  return new HttpError(res.status, detail, retry);
}

export async function getJSON<T>(url: string): Promise<T> {
  const res = await fetch(url, { credentials: "same-origin" });
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()) as T;
}

export async function postJSON<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify(body),
  });
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()) as T;
}

/** POST a question and read the server-sent events as they arrive. */
export async function ask(
  question: string,
  mode: "auto" | "extractive",
  onEvent: (ev: AskEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    credentials: "same-origin",
    body: JSON.stringify({ question, mode }),
    signal,
  });
  if (!res.ok || !res.body) throw await errorFrom(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut = buffer.indexOf("\n\n");
    while (cut >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      for (const line of block.split("\n")) {
        if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as AskEvent);
      }
      cut = buffer.indexOf("\n\n");
    }
  }
}

export interface DocVersion {
  version: number;
  sha256: string;
  ingested_at: string;
  chunks: number;
  title: string;
}

export interface DocSummary {
  id: string;
  title: string;
  kind: "policy" | "notice";
  language: string;
  effective_date: string;
  latest_version: number;
  amends: { doc: string; section: string }[];
  adversarial: string | null;
  updated_at: string;
  versions: DocVersion[];
}

export interface Block {
  index: number;
  section_id: string;
  section_title: string;
  page: number | null;
  text: string;
  kind: string;
}

export interface DocDetail extends DocSummary {
  version: number;
  blocks: Block[];
  chunks: { id: string; section_id: string; block_start: number; block_end: number }[];
}

export interface Info {
  version: string;
  mode: "generated" | "extractive";
  provider: string | null;
  model: string | null;
  embedder: string;
  reranker: string;
  corpus_version: string;
}

export interface Job {
  id: string;
  kind: string;
  status: "queued" | "running" | "done" | "error";
  doc_id: string | null;
  filename: string | null;
  detail: string | null;
  error: string | null;
  progress: number;
  created_at: string;
  finished_at: string | null;
}
