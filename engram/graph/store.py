"""SQLite store: DDL, migrations, namespace-required CRUD, transactions, NetworkX view.
The only module that opens the database.

Spec (normative): docs/03 §7-§10. Every public method takes ``namespace`` as its first required
positional argument (except the admin helpers at the bottom). SQLite is the only source of truth;
the NetworkX graph returned by :meth:`Store.graph` is a cached, rebuildable view.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import networkx as nx
from filelock import FileLock

from engram.errors import NamespaceError, NotFound
from engram.graph.schema import (
    Edge,
    EdgeType,
    Entity,
    EntityType,
    Episode,
    Fact,
    FactStatus,
    SourceType,
    Topic,
    Trust,
    iso,
    parse_dt,
    utcnow,
    valid_namespace,
)

LOG = logging.getLogger("engram.store")

SCHEMA_VERSION = 1

DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS episodes (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL,
  source_type TEXT NOT NULL, source_id TEXT NOT NULL, turn_index INTEGER,
  speaker TEXT, text_redacted TEXT NOT NULL, text_hash TEXT NOT NULL,
  occurred_at TEXT NOT NULL, ingested_at TEXT NOT NULL,
  trust INTEGER NOT NULL, pii_found TEXT NOT NULL DEFAULT '[]',
  injection_flags TEXT NOT NULL DEFAULT '[]',
  forgotten INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_ep_ns_time ON episodes(namespace, occurred_at);

CREATE TABLE IF NOT EXISTS entities (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL,
  aliases TEXT NOT NULL DEFAULT '[]', description TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, merged_into TEXT
);
CREATE INDEX IF NOT EXISTS ix_en_ns_name ON entities(namespace, name);

CREATE TABLE IF NOT EXISTS facts (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL,
  subject_id TEXT NOT NULL REFERENCES entities(id),
  predicate TEXT NOT NULL, object_id TEXT REFERENCES entities(id), object_literal TEXT,
  qualifier TEXT, text TEXT NOT NULL,
  valid_from TEXT NOT NULL, valid_to TEXT, recorded_at TEXT NOT NULL,
  confidence REAL NOT NULL, trust INTEGER NOT NULL, status TEXT NOT NULL,
  episode_id TEXT NOT NULL REFERENCES episodes(id), extractor TEXT NOT NULL,
  CHECK ((object_id IS NULL) <> (object_literal IS NULL) OR status = 'forgotten')
);
CREATE INDEX IF NOT EXISTS ix_fa_open ON facts(namespace, subject_id, predicate, qualifier, valid_to);
CREATE INDEX IF NOT EXISTS ix_fa_episode ON facts(namespace, episode_id);

CREATE TABLE IF NOT EXISTS edges (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, type TEXT NOT NULL,
  src TEXT NOT NULL, dst TEXT NOT NULL, label TEXT, weight REAL NOT NULL DEFAULT 1.0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ed_src ON edges(namespace, src, type);
CREATE INDEX IF NOT EXISTS ix_ed_dst ON edges(namespace, dst, type);

CREATE TABLE IF NOT EXISTS topics (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, label TEXT NOT NULL,
  member_ids TEXT NOT NULL, computed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conflicts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, namespace TEXT NOT NULL,
  existing_fact_id TEXT NOT NULL, proposed_fact_id TEXT NOT NULL,
  reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL, resolved_at TEXT, resolved_by TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, namespace TEXT NOT NULL,
  actor TEXT NOT NULL, action TEXT NOT NULL,
  target_id TEXT, source_episode_id TEXT, trust INTEGER,
  decision TEXT NOT NULL, details TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_audit_ns ON audit_log(namespace, id);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;

CREATE TABLE IF NOT EXISTS quarantine (
  episode_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,
  raw_output TEXT, error TEXT, created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asks (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, ts TEXT NOT NULL,
  question TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_asks_ns ON asks(namespace, ts);

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# Migration functions keyed by the version they upgrade *to* (docs/03 §10). No ORM.
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {}

EDGE_WEIGHTS: dict[str, float] = {
    EdgeType.ABOUT: 1.0,
    EdgeType.RELATES_TO: 1.0,
    EdgeType.DERIVED_FROM: 0.5,
    EdgeType.MENTIONS: 0.3,
    EdgeType.SUPERSEDES: 0.2,
    EdgeType.IN_TOPIC: 0.2,
}


def _ns(namespace: str) -> str:
    if not isinstance(namespace, str) or not valid_namespace(namespace):
        raise NamespaceError(f"invalid namespace: {namespace!r}")
    return namespace


def _j(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


def _dt(v: str | None) -> datetime | None:
    return parse_dt(v) if v else None


class Store:
    """Thread-safe SQLite store (WAL). One connection per instance, serialized by an RLock;
    concurrent *processes* serialize writers through a lock file next to the database."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        in_memory = str(path) == ":memory:"
        if not in_memory:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            str(path), check_same_thread=False, isolation_level=None, timeout=30
        )
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._file_lock = (
            None if in_memory else FileLock(str(self.path.parent / ".write.lock"), timeout=60)
        )
        self._depth = 0
        self._touched: set[str] = set()
        self._graph_cache: dict[str, tuple[int, nx.MultiDiGraph]] = {}
        self._init_schema()

    # ------------------------------------------------------------------ plumbing
    def _init_schema(self) -> None:
        with self._lock:
            if str(self.path) != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.executescript(DDL)
            row = self._conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            current = int(row["value"]) if row else 0
            if current == 0:
                self._conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )
            for target in sorted(v for v in MIGRATIONS if v > current):
                MIGRATIONS[target](self._conn)
                self._conn.execute(
                    "UPDATE meta SET value=? WHERE key='schema_version'", (str(target),)
                )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[Store]:
        """``BEGIN IMMEDIATE`` … ``COMMIT`` (re-entrant). Bumps the write counter of every
        namespace touched so cached graph views are invalidated (docs/03 §8)."""
        with self._lock:
            outer = self._depth == 0
            if outer:
                if self._file_lock is not None:
                    self._file_lock.acquire()
                self._conn.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield self
                if outer:
                    for ns in self._touched:
                        self._conn.execute(
                            "INSERT INTO meta(key, value) VALUES (?, '1') ON CONFLICT(key) "
                            "DO UPDATE SET value = CAST(value AS INTEGER) + 1",
                            (f"wc:{ns}",),
                        )
                    self._conn.execute("COMMIT")
            except BaseException:
                if outer:
                    self._conn.execute("ROLLBACK")
                raise
            finally:
                self._depth -= 1
                if outer:
                    self._touched.clear()
                    if self._file_lock is not None:
                        self._file_lock.release()

    @contextmanager
    def _write(self, namespace: str) -> Iterator[sqlite3.Connection]:
        with self.transaction():
            self._touched.add(namespace)
            yield self._conn

    def _q(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def write_counter(self, namespace: str) -> int:
        ns = _ns(namespace)
        rows = self._q("SELECT value FROM meta WHERE key=?", (f"wc:{ns}",))
        return int(rows[0]["value"]) if rows else 0

    # ------------------------------------------------------------------ meta (per namespace)
    def get_meta(self, namespace: str, key: str) -> str | None:
        ns = _ns(namespace)
        rows = self._q("SELECT value FROM meta WHERE key=?", (f"{key}:{ns}",))
        return rows[0]["value"] if rows else None

    def set_meta(self, namespace: str, key: str, value: str) -> None:
        ns = _ns(namespace)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (f"{key}:{ns}", value)
            )

    # ------------------------------------------------------------------ episodes
    @staticmethod
    def _episode(r: sqlite3.Row) -> Episode:
        return Episode(
            id=r["id"],
            namespace=r["namespace"],
            source_type=SourceType(r["source_type"]),
            source_id=r["source_id"],
            turn_index=r["turn_index"],
            speaker=r["speaker"],
            text_redacted=r["text_redacted"],
            text_hash=r["text_hash"],
            occurred_at=parse_dt(r["occurred_at"]),  # type: ignore[arg-type]
            ingested_at=parse_dt(r["ingested_at"]),  # type: ignore[arg-type]
            trust=Trust(r["trust"]),
            pii_found=json.loads(r["pii_found"]),
            injection_flags=json.loads(r["injection_flags"]),
            forgotten=bool(r["forgotten"]),
        )

    def has_episode(self, namespace: str, episode_id: str) -> bool:
        ns = _ns(namespace)
        return bool(self._q("SELECT 1 FROM episodes WHERE namespace=? AND id=?", (ns, episode_id)))

    def insert_episode(self, namespace: str, ep: Episode) -> bool:
        """Idempotent: returns False if the id already exists (duplicate ingest is a no-op)."""
        ns = _ns(namespace)
        if ep.namespace != ns:
            raise NamespaceError("episode namespace mismatch")
        with self._write(ns) as c:
            cur = c.execute(
                "INSERT INTO episodes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (
                    ep.id,
                    ns,
                    ep.source_type.value,
                    ep.source_id,
                    ep.turn_index,
                    ep.speaker,
                    ep.text_redacted,
                    ep.text_hash,
                    iso(ep.occurred_at),
                    iso(ep.ingested_at),
                    int(ep.trust),
                    _j(ep.pii_found),
                    _j(ep.injection_flags),
                    int(ep.forgotten),
                ),
            )
            return cur.rowcount == 1

    def get_episode(self, namespace: str, episode_id: str) -> Episode:
        ns = _ns(namespace)
        rows = self._q("SELECT * FROM episodes WHERE namespace=? AND id=?", (ns, episode_id))
        if not rows:
            raise NotFound(episode_id)
        return self._episode(rows[0])

    def find_episode(self, namespace: str, episode_id: str) -> Episode | None:
        try:
            return self.get_episode(namespace, episode_id)
        except NotFound:
            return None

    def list_episodes(
        self,
        namespace: str,
        *,
        source_id: str | None = None,
        include_forgotten: bool = False,
        ids: Iterable[str] | None = None,
    ) -> list[Episode]:
        ns = _ns(namespace)
        sql = "SELECT * FROM episodes WHERE namespace=?"
        params: list[Any] = [ns]
        if source_id is not None:
            sql += " AND source_id=?"
            params.append(source_id)
        if not include_forgotten:
            sql += " AND forgotten=0"
        if ids is not None:
            id_list = list(ids)
            if not id_list:
                return []
            sql += f" AND id IN ({','.join('?' * len(id_list))})"
            params.extend(id_list)
        sql += " ORDER BY occurred_at, source_id, turn_index"
        return [self._episode(r) for r in self._q(sql, params)]

    def previous_turns(
        self, namespace: str, source_id: str, turn_index: int, n: int
    ) -> list[Episode]:
        ns = _ns(namespace)
        rows = self._q(
            "SELECT * FROM episodes WHERE namespace=? AND source_id=? AND turn_index<? "
            "AND forgotten=0 ORDER BY turn_index DESC LIMIT ?",
            (ns, source_id, turn_index, n),
        )
        return [self._episode(r) for r in reversed(rows)]

    def wipe_episode(self, namespace: str, episode_id: str) -> None:
        ns = _ns(namespace)
        with self._write(ns) as c:
            c.execute(
                "UPDATE episodes SET text_redacted='', forgotten=1, pii_found='[]', "
                "injection_flags='[]' WHERE namespace=? AND id=?",
                (ns, episode_id),
            )

    # ------------------------------------------------------------------ entities
    @staticmethod
    def _entity(r: sqlite3.Row) -> Entity:
        return Entity(
            id=r["id"],
            namespace=r["namespace"],
            name=r["name"],
            type=EntityType(r["type"]),
            aliases=json.loads(r["aliases"]),
            description=r["description"],
            created_at=parse_dt(r["created_at"]),  # type: ignore[arg-type]
            updated_at=parse_dt(r["updated_at"]),  # type: ignore[arg-type]
            merged_into=r["merged_into"],
        )

    def upsert_entity(self, namespace: str, e: Entity) -> None:
        ns = _ns(namespace)
        if e.namespace != ns:
            raise NamespaceError("entity namespace mismatch")
        with self._write(ns) as c:
            c.execute(
                "INSERT INTO entities VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "name=excluded.name, type=excluded.type, aliases=excluded.aliases, "
                "description=excluded.description, updated_at=excluded.updated_at, "
                "merged_into=excluded.merged_into",
                (
                    e.id,
                    ns,
                    e.name,
                    e.type.value,
                    _j(e.aliases),
                    e.description,
                    iso(e.created_at),
                    iso(e.updated_at),
                    e.merged_into,
                ),
            )

    def get_entity(self, namespace: str, entity_id: str) -> Entity:
        ns = _ns(namespace)
        rows = self._q("SELECT * FROM entities WHERE namespace=? AND id=?", (ns, entity_id))
        if not rows:
            raise NotFound(entity_id)
        return self._entity(rows[0])

    def find_entity(self, namespace: str, entity_id: str) -> Entity | None:
        try:
            return self.get_entity(namespace, entity_id)
        except NotFound:
            return None

    def list_entities(
        self, namespace: str, *, type_: EntityType | None = None, include_merged: bool = False
    ) -> list[Entity]:
        ns = _ns(namespace)
        sql = "SELECT * FROM entities WHERE namespace=?"
        params: list[Any] = [ns]
        if type_ is not None:
            sql += " AND type=?"
            params.append(type_.value)
        if not include_merged:
            sql += " AND merged_into IS NULL"
        sql += " ORDER BY id"
        return [self._entity(r) for r in self._q(sql, params)]

    # ------------------------------------------------------------------ facts
    @staticmethod
    def _fact(r: sqlite3.Row) -> Fact:
        return Fact(
            id=r["id"],
            namespace=r["namespace"],
            subject_id=r["subject_id"],
            predicate=r["predicate"],
            object_id=r["object_id"],
            object_literal=r["object_literal"],
            qualifier=r["qualifier"],
            text=r["text"],
            valid_from=parse_dt(r["valid_from"]),  # type: ignore[arg-type]
            valid_to=_dt(r["valid_to"]),
            recorded_at=parse_dt(r["recorded_at"]),  # type: ignore[arg-type]
            confidence=r["confidence"],
            trust=Trust(r["trust"]),
            status=FactStatus(r["status"]),
            episode_id=r["episode_id"],
            extractor=r["extractor"],
        )

    def insert_fact(self, namespace: str, f: Fact) -> bool:
        ns = _ns(namespace)
        if f.namespace != ns:
            raise NamespaceError("fact namespace mismatch")
        with self._write(ns) as c:
            cur = c.execute(
                "INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (
                    f.id,
                    ns,
                    f.subject_id,
                    f.predicate,
                    f.object_id,
                    f.object_literal,
                    f.qualifier,
                    f.text,
                    iso(f.valid_from),
                    iso(f.valid_to),
                    iso(f.recorded_at),
                    f.confidence,
                    int(f.trust),
                    f.status.value,
                    f.episode_id,
                    f.extractor,
                ),
            )
            return cur.rowcount == 1

    _FACT_COLS = frozenset(
        {
            "valid_to",
            "status",
            "confidence",
            "trust",
            "text",
            "object_literal",
            "valid_from",
            "episode_id",
        }
    )

    def update_fact(self, namespace: str, fact_id: str, **fields: Any) -> None:
        ns = _ns(namespace)
        bad = set(fields) - self._FACT_COLS
        if bad:
            raise ValueError(f"cannot update fact columns {bad}")
        sets, params = [], []
        for k, v in fields.items():
            sets.append(f"{k}=?")
            if isinstance(v, datetime):
                v = iso(v)
            elif isinstance(v, FactStatus):
                v = v.value
            elif isinstance(v, Trust):
                v = int(v)
            params.append(v)
        with self._write(ns) as c:
            c.execute(
                f"UPDATE facts SET {', '.join(sets)} WHERE namespace=? AND id=?",
                (*params, ns, fact_id),
            )

    def get_fact(self, namespace: str, fact_id: str) -> Fact:
        ns = _ns(namespace)
        rows = self._q("SELECT * FROM facts WHERE namespace=? AND id=?", (ns, fact_id))
        if not rows:
            raise NotFound(fact_id)
        return self._fact(rows[0])

    def find_fact(self, namespace: str, fact_id: str) -> Fact | None:
        try:
            return self.get_fact(namespace, fact_id)
        except NotFound:
            return None

    def facts_for_key(
        self,
        namespace: str,
        subject_id: str,
        predicate: str,
        qualifier: str | None,
        statuses: Iterable[FactStatus] | None = None,
    ) -> list[Fact]:
        ns = _ns(namespace)
        sql = (
            "SELECT * FROM facts WHERE namespace=? AND subject_id=? AND predicate=? "
            "AND qualifier IS ?"
        )
        params: list[Any] = [ns, subject_id, predicate, qualifier]
        if statuses is not None:
            st = [s.value for s in statuses]
            sql += f" AND status IN ({','.join('?' * len(st))})"
            params.extend(st)
        sql += " ORDER BY valid_from, id"
        return [self._fact(r) for r in self._q(sql, params)]

    def list_facts(
        self,
        namespace: str,
        *,
        subject_id: str | None = None,
        entity_id: str | None = None,
        predicate: str | None = None,
        statuses: Iterable[FactStatus] | None = None,
        episode_id: str | None = None,
        ids: Iterable[str] | None = None,
        limit: int | None = None,
    ) -> list[Fact]:
        ns = _ns(namespace)
        sql = "SELECT * FROM facts WHERE namespace=?"
        params: list[Any] = [ns]
        if subject_id is not None:
            sql += " AND subject_id=?"
            params.append(subject_id)
        if entity_id is not None:
            sql += " AND (subject_id=? OR object_id=?)"
            params.extend([entity_id, entity_id])
        if predicate is not None:
            sql += " AND predicate=?"
            params.append(predicate)
        if statuses is not None:
            st = [s.value for s in statuses]
            sql += f" AND status IN ({','.join('?' * len(st))})"
            params.extend(st)
        if episode_id is not None:
            sql += " AND episode_id=?"
            params.append(episode_id)
        if ids is not None:
            id_list = list(ids)
            if not id_list:
                return []
            sql += f" AND id IN ({','.join('?' * len(id_list))})"
            params.extend(id_list)
        sql += " ORDER BY valid_from, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [self._fact(r) for r in self._q(sql, params)]

    # ------------------------------------------------------------------ edges
    @staticmethod
    def _edge(r: sqlite3.Row) -> Edge:
        return Edge(
            id=r["id"],
            namespace=r["namespace"],
            type=EdgeType(r["type"]),
            src=r["src"],
            dst=r["dst"],
            label=r["label"],
            weight=r["weight"],
            created_at=parse_dt(r["created_at"]),  # type: ignore[arg-type]
        )

    def add_edge(self, namespace: str, e: Edge) -> bool:
        ns = _ns(namespace)
        if e.namespace != ns:
            raise NamespaceError("edge namespace mismatch")
        with self._write(ns) as c:
            cur = c.execute(
                "INSERT INTO edges VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (e.id, ns, e.type.value, e.src, e.dst, e.label, e.weight, iso(e.created_at)),
            )
            return cur.rowcount == 1

    def delete_edges(
        self,
        namespace: str,
        *,
        type_: EdgeType,
        src: str | None = None,
        dst: str | None = None,
        ids: Iterable[str] | None = None,
    ) -> int:
        ns = _ns(namespace)
        sql = "DELETE FROM edges WHERE namespace=? AND type=?"
        params: list[Any] = [ns, type_.value]
        if src is not None:
            sql += " AND src=?"
            params.append(src)
        if dst is not None:
            sql += " AND dst=?"
            params.append(dst)
        if ids is not None:
            id_list = list(ids)
            if not id_list:
                return 0
            sql += f" AND id IN ({','.join('?' * len(id_list))})"
            params.extend(id_list)
        with self._write(ns) as c:
            return c.execute(sql, params).rowcount

    def list_edges(
        self,
        namespace: str,
        *,
        type_: EdgeType | None = None,
        src: str | None = None,
        dst: str | None = None,
    ) -> list[Edge]:
        ns = _ns(namespace)
        sql = "SELECT * FROM edges WHERE namespace=?"
        params: list[Any] = [ns]
        if type_ is not None:
            sql += " AND type=?"
            params.append(type_.value)
        if src is not None:
            sql += " AND src=?"
            params.append(src)
        if dst is not None:
            sql += " AND dst=?"
            params.append(dst)
        sql += " ORDER BY id"
        return [self._edge(r) for r in self._q(sql, params)]

    def sources_of(self, namespace: str, fact_id: str) -> list[str]:
        """Episode ids a fact is DERIVED_FROM (primary episode first)."""
        f = self.get_fact(namespace, fact_id)
        extra = [
            e.dst
            for e in self.list_edges(namespace, type_=EdgeType.DERIVED_FROM, src=fact_id)
            if e.dst != f.episode_id
        ]
        return [f.episode_id, *sorted(set(extra))]

    # ------------------------------------------------------------------ conflicts
    def open_conflict(
        self, namespace: str, existing_fact_id: str, proposed_fact_id: str, reason: str
    ) -> int:
        ns = _ns(namespace)
        with self._write(ns) as c:
            cur = c.execute(
                "INSERT INTO conflicts(namespace, existing_fact_id, proposed_fact_id, reason, "
                "status, created_at) VALUES (?,?,?,?, 'open', ?)",
                (ns, existing_fact_id, proposed_fact_id, reason, iso(utcnow())),
            )
            return int(cur.lastrowid or 0)

    def get_conflict(self, namespace: str, conflict_id: int) -> dict[str, Any]:
        ns = _ns(namespace)
        rows = self._q("SELECT * FROM conflicts WHERE namespace=? AND id=?", (ns, conflict_id))
        if not rows:
            raise NotFound(f"conflict {conflict_id}")
        return dict(rows[0])

    def list_conflicts(
        self, namespace: str, *, status: str | None = "open"
    ) -> list[dict[str, Any]]:
        ns = _ns(namespace)
        if status is None:
            rows = self._q("SELECT * FROM conflicts WHERE namespace=? ORDER BY id", (ns,))
        else:
            rows = self._q(
                "SELECT * FROM conflicts WHERE namespace=? AND status=? ORDER BY id", (ns, status)
            )
        return [dict(r) for r in rows]

    def resolve_conflict(
        self, namespace: str, conflict_id: int, status: str, resolved_by: str
    ) -> None:
        ns = _ns(namespace)
        with self._write(ns) as c:
            c.execute(
                "UPDATE conflicts SET status=?, resolved_at=?, resolved_by=? "
                "WHERE namespace=? AND id=?",
                (status, iso(utcnow()), resolved_by, ns, conflict_id),
            )

    # ------------------------------------------------------------------ audit (append-only)
    def append_audit(
        self,
        namespace: str,
        *,
        actor: str,
        action: str,
        decision: str,
        target_id: str | None = None,
        source_episode_id: str | None = None,
        trust: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> int:
        ns = _ns(namespace)
        with self._write(ns) as c:
            cur = c.execute(
                "INSERT INTO audit_log(ts, namespace, actor, action, target_id, "
                "source_episode_id, trust, decision, details) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    iso(utcnow()),
                    ns,
                    actor,
                    action,
                    target_id,
                    source_episode_id,
                    trust,
                    decision,
                    _j(details or {}),
                ),
            )
            return int(cur.lastrowid or 0)

    def audit_rows(
        self,
        namespace: str,
        *,
        limit: int = 200,
        action: str | None = None,
        target_ids: Iterable[str] | None = None,
        newest_first: bool = True,
    ) -> list[dict[str, Any]]:
        ns = _ns(namespace)
        sql = "SELECT * FROM audit_log WHERE namespace=?"
        params: list[Any] = [ns]
        if action is not None:
            sql += " AND action=?"
            params.append(action)
        if target_ids is not None:
            id_list = list(target_ids)
            if not id_list:
                return []
            marks = ",".join("?" * len(id_list))
            sql += f" AND (target_id IN ({marks}) OR source_episode_id IN ({marks}))"
            params.extend(id_list + id_list)
        sql += " ORDER BY id " + ("DESC" if newest_first else "ASC") + " LIMIT ?"
        params.append(limit)
        out = []
        for r in self._q(sql, params):
            d = dict(r)
            d["details"] = json.loads(d["details"])
            out.append(d)
        return out

    # ------------------------------------------------------------------ quarantine
    def quarantine(self, namespace: str, episode_id: str, raw_output: str, error: str) -> None:
        ns = _ns(namespace)
        with self._write(ns) as c:
            c.execute(
                "INSERT OR REPLACE INTO quarantine VALUES (?,?,?,?,?)",
                (episode_id, ns, raw_output[:20000], error[:2000], iso(utcnow())),
            )

    def quarantined(self, namespace: str) -> list[dict[str, Any]]:
        ns = _ns(namespace)
        return [dict(r) for r in self._q("SELECT * FROM quarantine WHERE namespace=?", (ns,))]

    # ------------------------------------------------------------------ topics
    def replace_topics(self, namespace: str, topics: Sequence[Topic]) -> None:
        ns = _ns(namespace)
        with self._write(ns) as c:
            c.execute("DELETE FROM topics WHERE namespace=?", (ns,))
            c.execute("DELETE FROM edges WHERE namespace=? AND type=?", (ns, EdgeType.IN_TOPIC))
            for t in topics:
                c.execute(
                    "INSERT INTO topics VALUES (?,?,?,?,?)",
                    (t.id, ns, t.label, _j(t.member_ids), iso(t.computed_at)),
                )

    def list_topics(self, namespace: str) -> list[Topic]:
        ns = _ns(namespace)
        return [
            Topic(
                id=r["id"],
                namespace=r["namespace"],
                label=r["label"],
                member_ids=json.loads(r["member_ids"]),
                computed_at=parse_dt(r["computed_at"]),  # type: ignore[arg-type]
            )
            for r in self._q("SELECT * FROM topics WHERE namespace=? ORDER BY id", (ns,))
        ]

    # ------------------------------------------------------------------ asks (for why())
    def save_ask(self, namespace: str, ask_id: str, question: str, payload: dict[str, Any]) -> None:
        ns = _ns(namespace)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO asks VALUES (?,?,?,?,?)",
                (ask_id, ns, iso(utcnow()), question, json.dumps(payload, default=str)),
            )

    def get_ask(self, namespace: str, ask_id: str) -> dict[str, Any]:
        ns = _ns(namespace)
        rows = self._q("SELECT * FROM asks WHERE namespace=? AND id=?", (ns, ask_id))
        if not rows:
            raise NotFound(ask_id)
        d = dict(rows[0])
        d["payload"] = json.loads(d["payload"])
        return d

    def purge_asks_referencing(self, namespace: str, node_ids: Iterable[str]) -> int:
        """Forget cascade: drop stored read traces that mention forgotten ids (their evidence
        text would otherwise keep the content)."""
        ns = _ns(namespace)
        n = 0
        with self._write(ns) as c:
            for nid in set(node_ids):
                n += c.execute(
                    "DELETE FROM asks WHERE namespace=? AND payload LIKE ?", (ns, f"%{nid}%")
                ).rowcount
        return n

    def drop_quarantine(self, namespace: str, episode_id: str) -> None:
        ns = _ns(namespace)
        with self._write(ns) as c:
            c.execute("DELETE FROM quarantine WHERE namespace=? AND episode_id=?", (ns, episode_id))

    def wipe_entity(self, namespace: str, entity_id: str) -> None:
        ns = _ns(namespace)
        with self._write(ns) as c:
            c.execute(
                "UPDATE entities SET name='', aliases='[]', description=NULL, updated_at=? "
                "WHERE namespace=? AND id=?",
                (iso(utcnow()), ns, entity_id),
            )

    def list_asks(self, namespace: str, limit: int = 50) -> list[dict[str, Any]]:
        ns = _ns(namespace)
        rows = self._q(
            "SELECT id, ts, question FROM asks WHERE namespace=? ORDER BY ts DESC LIMIT ?",
            (ns, limit),
        )
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ stats
    def counts(self, namespace: str) -> dict[str, Any]:
        ns = _ns(namespace)

        def one(sql: str, *p: Any) -> Any:
            return self._q(sql, (ns, *p))[0][0]

        return {
            "episodes": one("SELECT COUNT(*) FROM episodes WHERE namespace=? AND forgotten=0"),
            "entities": one(
                "SELECT COUNT(*) FROM entities WHERE namespace=? AND merged_into IS NULL "
                "AND name != ''"
            ),
            "facts_active": one(
                "SELECT COUNT(*) FROM facts WHERE namespace=? AND status=?", "active"
            ),
            "facts_historical": one(
                "SELECT COUNT(*) FROM facts WHERE namespace=? AND status=?", "superseded"
            ),
            "facts_conflicted": one(
                "SELECT COUNT(*) FROM facts WHERE namespace=? AND status=?", "conflicted"
            ),
            "facts_forgotten": one(
                "SELECT COUNT(*) FROM facts WHERE namespace=? AND status=?", "forgotten"
            ),
            "conflicts_open": one(
                "SELECT COUNT(*) FROM conflicts WHERE namespace=? AND status='open'"
            ),
            "audit_rows": one("SELECT COUNT(*) FROM audit_log WHERE namespace=?"),
            "first_occurred_at": _dt(
                one("SELECT MIN(occurred_at) FROM episodes WHERE namespace=? AND forgotten=0")
            ),
            "last_occurred_at": _dt(
                one("SELECT MAX(occurred_at) FROM episodes WHERE namespace=? AND forgotten=0")
            ),
        }

    # ------------------------------------------------------------------ NetworkX view
    def graph(self, namespace: str) -> nx.MultiDiGraph:
        """Cached ``MultiDiGraph`` for one namespace, rebuilt when its write counter changes."""
        ns = _ns(namespace)
        wc = self.write_counter(ns)
        cached = self._graph_cache.get(ns)
        if cached and cached[0] == wc:
            return cached[1]
        g = nx.MultiDiGraph(namespace=ns)
        for e in self.list_entities(ns, include_merged=False):
            g.add_node(e.id, kind="entity", name=e.name, type=e.type.value, aliases=e.aliases)
        for f in self.list_facts(ns):
            g.add_node(
                f.id,
                kind="fact",
                predicate=f.predicate,
                text=f.text,
                subject_id=f.subject_id,
                object_id=f.object_id,
                object_literal=f.object_literal,
                valid_from=f.valid_from,
                valid_to=f.valid_to,
                recorded_at=f.recorded_at,
                trust=int(f.trust),
                status=f.status.value,
                episode_id=f.episode_id,
                confidence=f.confidence,
            )
        for ep in self.list_episodes(ns, include_forgotten=False):
            g.add_node(
                ep.id,
                kind="episode",
                speaker=ep.speaker,
                occurred_at=ep.occurred_at,
                source_id=ep.source_id,
                trust=int(ep.trust),
            )
        for t in self.list_topics(ns):
            g.add_node(t.id, kind="topic", name=t.label)
        for ed in self.list_edges(ns):
            if ed.src in g and ed.dst in g:
                g.add_edge(
                    ed.src, ed.dst, key=ed.id, type=ed.type.value, label=ed.label, weight=ed.weight
                )
        self._graph_cache[ns] = (wc, g)
        return g

    # ------------------------------------------------------------------ admin only
    def admin_namespaces(self) -> list[str]:
        """Admin tooling only (docs/03 §9): every namespace with at least one episode."""
        return [r[0] for r in self._q("SELECT DISTINCT namespace FROM episodes ORDER BY 1")]

    def admin_raw_sql(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """Admin/test helper for read-only inspection (e.g. the PII no-trace test)."""
        if not sql.lstrip().upper().startswith("SELECT"):
            raise ValueError("admin_raw_sql is read-only")
        return self._q(sql, params)
