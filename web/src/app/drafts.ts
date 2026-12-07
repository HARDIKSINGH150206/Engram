/** Local drafts: notes edited or created in the browser (OKF files are derived, never written back). */
export function newDraftPath(existing: Set<string>): string {
  for (let i = 1; ; i++) {
    const p = `drafts/Untitled${i === 1 ? "" : ` ${i}`}.md`;
    if (!existing.has(p)) return p;
  }
}

export function draftTemplate(title: string): string {
  return `---\ntitle: ${title}\ntags:\n- draft\n---\n\n# ${title}\n\nLink to [[Caller]] or [[Cyber Cell]] with wikilinks.\n`;
}
