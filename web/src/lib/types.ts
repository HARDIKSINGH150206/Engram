/** Shapes returned by engram.webapi / engram.http (docs/04) and by the offline snapshot. */

export type Trust = 1 | 2 | 3;
export type FactStatus = "active" | "superseded" | "conflicted" | "forgotten";
export type NodeKind = "entity" | "fact" | "episode" | "topic";

export interface GraphNode {
  id: string;
  kind: NodeKind;
  name?: string;
  type?: string;
  predicate?: string;
  text?: string;
  subject_id?: string;
  object_id?: string | null;
  valid_from?: string;
  valid_to?: string | null;
  status?: FactStatus;
  trust?: number;
  episode_id?: string;
  speaker?: string;
  occurred_at?: string;
  source_id?: string;
  synthetic?: boolean;
}

export interface GraphLink {
  id: string;
  source: string;
  target: string;
  type: string;
  weight?: number;
}

export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

export interface Fact {
  id: string;
  subject_id: string;
  subject: string;
  predicate: string;
  object: string;
  object_id: string | null;
  text: string;
  valid_from: string;
  valid_to: string | null;
  recorded_at: string;
  confidence: number;
  trust: Trust;
  status: FactStatus;
  episode_id: string;
  source_episodes: string[];
  supersedes: string[];
  superseded_by: string[];
}

export interface Episode {
  id: string;
  source_type: string;
  source_id: string;
  turn_index: number;
  speaker: string | null;
  text_redacted: string;
  occurred_at: string;
  trust: Trust;
  pii_found: string[];
  injection_flags: string[];
}

export interface Entity {
  id: string;
  name: string;
  type: string;
  aliases: string[];
}

export interface Note {
  path: string;
  text: string;
}

export interface Citation {
  episode_id: string;
  fact_ids: string[];
  snippet: string;
  occurred_at: string;
}

export interface AskResult {
  ask_id: string;
  answer: string;
  abstained: boolean;
  abstain_reason: string | null;
  citations: Citation[];
  subgraph?: { node_ids: string[]; edge_ids: string[]; seed_ids: string[] };
  meter?: { tokens_in: number; tokens_out: number; latency_ms: number };
  warnings?: string[];
}

export interface CachedAnswer {
  generated_by: string;
  engram: AskResult;
  naive?: AskResult;
}

export interface Stats {
  namespace: string;
  episodes: number;
  entities: number;
  facts_active: number;
  facts_historical: number;
  conflicts_open: number;
  audit_rows: number;
  first_occurred_at: string | null;
  last_occurred_at: string | null;
}

export interface AuditRow {
  id: number;
  ts: string;
  actor: string;
  action: string;
  target_id: string | null;
  source_episode_id: string | null;
  trust: number | null;
  decision: string;
}

export interface GuardProbe {
  kind: "write" | "ask";
  label: string;
  source_type?: string;
  status?: string;
  blocked_reason?: string | null;
  flags?: string[];
  redactions?: string[];
  facts_inserted?: number;
  abstained?: boolean;
  abstain_reason?: string | null;
  answer?: string;
}

export interface AddResult {
  episode_id: string;
  status: string;
  facts_inserted: string[];
  facts_superseded: [string, string][];
  redactions: string[];
  flags: string[];
  blocked_reason: string | null;
}

export interface Snapshot {
  generated_at: string;
  namespace: string;
  stats: Stats;
  graph: GraphData;
  facts: Fact[];
  episodes: Record<string, Episode>;
  entities: Entity[];
  notes: Note[];
  audit: AuditRow[];
  cached_answers: Record<string, CachedAnswer>;
  guard_probes: GuardProbe[];
}

/** "live" = Python API reachable; "cached" = offline snapshot, real cached answers only. */
export type DataMode = "live" | "cached";

export interface Workspace extends Snapshot {
  mode: DataMode;
  answerModel: string | null;
}
