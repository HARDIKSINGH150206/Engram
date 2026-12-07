import { useEffect, useMemo, useState, type ReactNode } from "react";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { BookOpen, ChevronRight, Columns2, Pencil, RotateCcw, Tag } from "lucide-react";
import { cx } from "../../lib/cx";
import { parseNote } from "../../lib/text";
import { prepareMarkdown } from "../../lib/markdown";
import { useApp } from "../store";
import { Badge, EmptyState, IconButton, IdChip } from "../../components/ui";
import { useToast } from "../../components/toast";

type Mode = "preview" | "edit" | "split";

export function NoteView({ path }: { path: string }) {
  const { d, ws, drafts, setDraft, openNote, openId } = useApp();
  const toast = useToast();
  const note = d.notesByPath.get(path);
  const original = ws.notes.find((n) => n.path === path)?.text;
  const isDraft = drafts[path] !== undefined;
  const [mode, setMode] = useState<Mode>(path.startsWith("drafts/") ? "split" : "preview");
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "e") {
        e.preventDefault();
        setMode((m) => (m === "preview" ? "edit" : "preview"));
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  const parsed = useMemo(() => (note ? parseNote(note.text) : null), [note]);
  const title = d.titles.get(path) ?? "";
  // the inline title is rendered above the properties; drop a body H1 that repeats it
  const md = useMemo(() => (parsed ? prepareMarkdown(dropTitleHeading(parsed.body, title)) : ""), [parsed, title]);

  const components = useMemo<Components>(
    () => ({
      a({ href, children }) {
        const h = href ?? "";
        if (h.startsWith("ep:")) return <IdChip id={h.slice(3)} onOpen={openId} />;
        if (h.startsWith("wiki:")) {
          const target = decodeURIComponent(h.slice(5));
          const p = d.titleToPath.get(target.toLowerCase());
          return (
            <button
              onClick={() => (p ? openNote(p) : toast({ title: `“${target}” has no note yet`, body: "Wikilinks resolve by note title." }))}
              className={cx("rounded px-0.5 font-medium underline-offset-4 hover:underline", p ? "text-accent-soft" : "text-faint italic")}
            >
              {children}
            </button>
          );
        }
        const m = /^\/?((?:concepts|topics|sources)\/[^)\s]+\.md|index\.md)$/.exec(h) ?? /^((?:concepts|topics|sources)\/.+\.md)$/.exec(h.replace(/^\.\.?\//, ""));
        if (m) {
          const p = m[1] as string;
          return (
            <button onClick={() => openNote(p)} className="font-medium text-accent-soft underline-offset-4 hover:underline">
              {children}
            </button>
          );
        }
        return (
          <a href={h} target="_blank" rel="noreferrer" className="text-accent-soft underline underline-offset-4">
            {children}
          </a>
        );
      },
      code({ children, className }) {
        const s = String(children);
        if (!className && /^(fa|en|ep|tp)_[0-9a-f]{16}$/.test(s)) return <IdChip id={s} onOpen={openId} />;
        return <code className={cx("rounded bg-raised px-1 py-px font-mono text-[0.85em] text-accent-soft", className)}>{children}</code>;
      },
    }),
    [d, openId, openNote, toast],
  );

  if (!note || !parsed)
    return (
      <EmptyState title="This note doesn't exist" icon={<BookOpen className="size-6" />}>
        <code className="font-mono">{path}</code> is not in the bundle.
      </EmptyState>
    );

  const props = parsed.props;
  const tags = Array.isArray(props.tags) ? props.tags : [];
  const scalar = Object.entries(props).filter(([k, v]) => typeof v === "string" && k !== "title" && k !== "okf_version") as [string, string][];
  const crumbs = path.split("/");

  const editor = (
    <div className="flex h-full min-h-0 flex-col">
      <label htmlFor={`ed-${path}`} className="sr-only">
        Edit {path}
      </label>
      <textarea
        id={`ed-${path}`}
        value={note.text}
        spellCheck={false}
        onChange={(e) => setDraft(path, e.target.value === original ? null : e.target.value)}
        className="h-full min-h-0 w-full flex-1 resize-none bg-transparent p-6 font-mono text-[13px] leading-6 text-fg focus:outline-none"
      />
    </div>
  );

  const preview = (
    <article className="mx-auto w-full max-w-3xl px-6 py-8 sm:px-10">
      <h1 className="text-3xl font-semibold tracking-tight text-fg-strong">{d.titles.get(path)}</h1>
      {/* properties */}
      <div className="mt-5 rounded-card border border-line bg-panel/60 p-3 text-[13px]">
        <p className="mb-2 text-[11px] font-medium tracking-wider text-faint uppercase">Properties</p>
        <dl className="grid grid-cols-[110px_1fr] gap-x-3 gap-y-1.5">
          {scalar.map(([k, v]) => (
            <Prop key={k} k={k}>
              {v}
            </Prop>
          ))}
          {parsed.engramId && (
            <Prop k="id">
              <IdChip id={parsed.engramId} />
            </Prop>
          )}
          {tags.length > 0 && (
            <Prop k="tags">
              <span className="flex flex-wrap gap-1">
                {tags.map((t) => (
                  <Badge key={t} tone="accent">
                    <Tag className="size-2.5" />
                    {t}
                  </Badge>
                ))}
              </span>
            </Prop>
          )}
        </dl>
        {parsed.frontmatter && (
          <button onClick={() => setShowRaw((s) => !s)} aria-expanded={showRaw} className="mt-2 inline-flex items-center gap-1 text-[11px] text-faint hover:text-fg">
            <ChevronRight className={cx("size-3 transition-transform", showRaw && "rotate-90")} /> raw frontmatter
          </button>
        )}
        {showRaw && <pre className="mt-2 max-h-72 overflow-auto rounded-control bg-deep p-3 font-mono text-[11px] leading-5 text-muted">{parsed.frontmatter}</pre>}
      </div>
      <div className="prose-engram mt-6">
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} urlTransform={(u) => (/^(ep|wiki):/.test(u) ? u : defaultUrlTransform(u))}>
          {md}
        </ReactMarkdown>
      </div>
    </article>
  );

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-line px-3 text-[12px] text-muted">
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1 truncate">
          {crumbs.map((c, i) => (
            <span key={i} className="flex items-center gap-1">
              {i > 0 && <span className="text-faint">/</span>}
              <span className={i === crumbs.length - 1 ? "text-fg" : ""}>{c}</span>
            </span>
          ))}
        </nav>
        {isDraft && (
          <Badge tone="warn" className="ml-2">
            local draft
          </Badge>
        )}
        <div className="ml-auto flex items-center gap-0.5">
          {isDraft && original !== undefined && (
            <IconButton
              label="Discard draft"
              className="size-8"
              onClick={() => {
                setDraft(path, null);
                toast({ title: "Draft discarded", body: "Back to the generated OKF note." });
              }}
            >
              <RotateCcw className="size-4" />
            </IconButton>
          )}
          <IconButton label="Preview" active={mode === "preview"} className="size-8" onClick={() => setMode("preview")}>
            <BookOpen className="size-4" />
          </IconButton>
          <IconButton label="Edit (Ctrl+E)" active={mode === "edit"} className="size-8" onClick={() => setMode("edit")}>
            <Pencil className="size-4" />
          </IconButton>
          <IconButton label="Split" active={mode === "split"} className="hidden size-8 md:inline-flex" onClick={() => setMode("split")}>
            <Columns2 className="size-4" />
          </IconButton>
        </div>
      </div>
      {mode !== "preview" && (
        <p className="border-b border-line bg-warn/5 px-4 py-1.5 text-[11px] text-warn/90">
          Edits are saved as a draft in this browser only. OKF notes are generated from the graph, and SQLite stays the source of truth.
        </p>
      )}
      <div className={cx("min-h-0 flex-1", mode === "split" ? "grid md:grid-cols-2" : "")}>
        {mode !== "preview" && <div className={cx("h-full min-h-0", mode === "split" && "border-r border-line")}>{editor}</div>}
        {mode !== "edit" && <div className="h-full overflow-y-auto">{preview}</div>}
      </div>
    </div>
  );
}

function Prop({ k, children }: { k: string; children: ReactNode }) {
  return (
    <>
      <dt className="truncate font-mono text-[12px] text-faint">{k}</dt>
      <dd className="min-w-0 text-fg">{children}</dd>
    </>
  );
}

function dropTitleHeading(body: string, title: string): string {
  const lines = body.replace(/^\s+/, "").split("\n");
  return lines[0]?.trim() === `# ${title}` ? lines.slice(1).join("\n") : body;
}
