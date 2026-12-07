import { Fragment } from "react";
import { splitCitations } from "../lib/text";
import { IdChip } from "./ui";

/** Answer text with `[ep_…]` turned into clickable citation chips. */
export function AnswerText({
  text,
  onCite,
  activeId,
  valid,
}: {
  text: string;
  onCite?: (id: string) => void;
  activeId?: string | null;
  /** ids that resolved in the evidence; others render struck out */
  valid?: Set<string>;
}) {
  return (
    <>
      {splitCitations(text).map((s, i) =>
        s.kind === "text" ? (
          <Fragment key={i}>{s.text}</Fragment>
        ) : (
          <IdChip
            key={i}
            id={s.id}
            onOpen={onCite}
            active={activeId === s.id}
            className={valid && !valid.has(s.id) ? "line-through opacity-60" : "mx-0.5"}
          />
        ),
      )}
    </>
  );
}
