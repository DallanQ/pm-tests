"""Documents, versions and proposals.

One set of functions serves both the website (REST) and the chat apps (MCP
tools), so the two can never disagree about what a save or an accept means.
State is kept in memory and written to one JSON file after each change.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from typing import Any

from .merge import merge_text
from .patches import PatchError, ResolvedEdit, apply_edits, resolve_edits
from .samples import seed_documents

MAX_HISTORY = 50
KEEP_TEXT = 20  # versions whose text is kept, so edits made against them can be combined


class StoreError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"error": self.code, "message": self.message, **self.details}


def _now() -> float:
    return round(time.time(), 3)


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


class Store:
    def __init__(self, data_dir: str, match_mode: str = "tolerant"):
        self._lock = threading.RLock()
        self._path = os.path.join(data_dir, "state.json")
        self._documents: dict[str, dict[str, Any]] = {}
        self._proposals: dict[str, dict[str, Any]] = {}
        self._match_mode = match_mode
        if not self._load():
            self.reset()

    # ---- persistence -------------------------------------------------

    def _load(self) -> bool:
        try:
            with open(self._path, encoding="utf-8") as fh:
                saved = json.load(fh)
        except (OSError, ValueError):
            return False
        self._documents = saved.get("documents", {})
        self._proposals = saved.get("proposals", {})
        # State saved before versions kept their text: the newest version's text is the document's.
        for doc in self._documents.values():
            newest = doc["history"][-1] if doc.get("history") else None
            if newest and newest["revision"] == doc["revision"]:
                newest.setdefault("content", doc["content"])
        if saved.get("match_mode") in {"tolerant", "strict"}:
            self._match_mode = saved["match_mode"]
        return bool(self._documents)

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._path) or ".", exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(
                    {"documents": self._documents, "proposals": self._proposals, "match_mode": self._match_mode}, fh
                )
            os.replace(tmp, self._path)
        except OSError:
            pass

    @property
    def match_mode(self) -> str:
        return self._match_mode

    def set_match_mode(self, mode: str) -> None:
        if mode not in {"tolerant", "strict"}:
            raise StoreError("bad_match_mode", "match_mode must be 'tolerant' or 'strict'.")
        with self._lock:
            self._match_mode = mode
            self._save()

    def reset(self) -> None:
        """Put the sample documents back and clear every proposal."""
        with self._lock:
            self._documents = {}
            self._proposals = {}
            for doc in seed_documents():
                self._documents[doc["id"]] = {
                    "id": doc["id"],
                    "name": doc["name"],
                    "content": doc["content"],
                    "revision": 1,
                    "updated_at": _now(),
                    "updated_by": "seed",
                    "history": [
                        {
                            "revision": 1,
                            "at": _now(),
                            "by": "seed",
                            "hash": _hash(doc["content"]),
                            "note": "sample text",
                            "content": doc["content"],
                        }
                    ],
                }
            self._save()

    # ---- documents ---------------------------------------------------

    def _doc(self, document_id: str) -> dict[str, Any]:
        doc = self._documents.get(document_id)
        if doc is None:
            raise StoreError(
                "document_not_found",
                f"No document has the id {document_id!r}.",
                {"available": sorted(self._documents)},
            )
        return doc

    def _pending_for(self, document_id: str) -> list[dict[str, Any]]:
        rows = [
            p for p in self._proposals.values() if p["document_id"] == document_id and p["status"] == "pending"
        ]
        return sorted(rows, key=lambda p: p["created_at"])

    def list_documents(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": d["id"],
                    "name": d["name"],
                    "revision": d["revision"],
                    "characters": len(d["content"]),
                    "updated_at": d["updated_at"],
                    "updated_by": d["updated_by"],
                    "pending_proposals": len(self._pending_for(d["id"])),
                }
                for d in self._documents.values()
            ]

    def get_document(self, document_id: str) -> dict[str, Any]:
        with self._lock:
            d = self._doc(document_id)
            return {
                "id": d["id"],
                "name": d["name"],
                "revision": d["revision"],
                "content": d["content"],
                "updated_at": d["updated_at"],
                "updated_by": d["updated_by"],
                "pending_proposals": [self._public_proposal(p) for p in self._pending_for(document_id)],
            }

    def history(self, document_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [{k: v for k, v in entry.items() if k != "content"} for entry in self._doc(document_id)["history"]]

    def _write(self, doc: dict[str, Any], content: str, actor: str, note: str) -> None:
        doc["content"] = content
        doc["revision"] += 1
        doc["updated_at"] = _now()
        doc["updated_by"] = actor
        doc["history"].append(
            {
                "revision": doc["revision"],
                "at": doc["updated_at"],
                "by": actor,
                "hash": _hash(content),
                "note": note,
                "content": content,
            }
        )
        del doc["history"][:-MAX_HISTORY]
        for entry in doc["history"][:-KEEP_TEXT]:
            entry.pop("content", None)

    @staticmethod
    def _content_at(doc: dict[str, Any], revision: int) -> str | None:
        """The text of an earlier version, while it is still kept."""
        for entry in doc["history"]:
            if entry["revision"] == revision:
                return entry.get("content")
        return None

    def save_document(self, document_id: str, base_revision: int, content: str, actor: str) -> dict[str, Any]:
        """Save typed text.

        If the document was changed since `base_revision`, the two sets of changes are combined when
        no paragraph was changed by both (see merge.py). Otherwise nothing is saved and the caller is
        given the current text, so the editor can show both versions.
        """
        with self._lock:
            doc = self._doc(document_id)
            if content == doc["content"]:
                return {"revision": doc["revision"], "saved": False, "unchanged": True}
            if base_revision != doc["revision"]:
                base = self._content_at(doc, base_revision)
                merged = merge_text(base, content, doc["content"]) if base is not None else None
                if merged is not None:
                    other = {"other_content": doc["content"], "other_by": doc["updated_by"]}
                    if merged != doc["content"]:
                        self._write(doc, merged, actor, "typed, combined with a change made elsewhere")
                        self._save()
                    return {
                        "revision": doc["revision"],
                        "saved": True,
                        "unchanged": False,
                        "merged": True,
                        "content": merged,
                        **other,
                    }
                raise StoreError(
                    "revision_conflict",
                    "The document changed since this copy was loaded. Nothing was saved.",
                    {
                        "current_revision": doc["revision"],
                        "current_content": doc["content"],
                        "updated_by": doc["updated_by"],
                    },
                )
            self._write(doc, content, actor, "typed")
            self._save()
            return {"revision": doc["revision"], "saved": True, "unchanged": False}

    def poll(self, document_id: str, known_revision: int) -> dict[str, Any]:
        """A light check for changes. Sends the text only when it has changed."""
        with self._lock:
            doc = self._doc(document_id)
            result: dict[str, Any] = {
                "revision": doc["revision"],
                "changed": doc["revision"] != known_revision,
                "updated_by": doc["updated_by"],
                "pending_proposals": [self._public_proposal(p) for p in self._pending_for(document_id)],
            }
            if result["changed"]:
                result["content"] = doc["content"]
            return result

    # ---- proposals ---------------------------------------------------

    @staticmethod
    def _public_proposal(p: dict[str, Any]) -> dict[str, Any]:
        return {k: p[k] for k in (
            "id", "document_id", "document_name", "base_revision", "rationale", "edits",
            "status", "created_at", "decided_at", "applied_revision", "origin", "note",
        )} | {"match_mode": p.get("match_mode", "strict")}

    def create_proposal(
        self,
        document_id: str,
        base_revision: int,
        edits: list[dict[str, Any]],
        rationale: str,
        origin: str,
    ) -> dict[str, Any]:
        """Record a proposed change. The document's text is not touched."""
        with self._lock:
            doc = self._doc(document_id)
            if base_revision != doc["revision"]:
                raise StoreError(
                    "stale_revision",
                    "The document has changed since the revision you read. Read it again, then propose.",
                    {"your_revision": base_revision, "current_revision": doc["revision"]},
                )
            resolved = resolve_edits(doc["content"], edits, mode=self._match_mode)  # raises PatchError
            proposal = {
                "id": "prop_" + secrets.token_hex(5),
                "document_id": document_id,
                "document_name": doc["name"],
                "base_revision": base_revision,
                "rationale": rationale.strip(),
                "edits": [e.to_dict() for e in resolved],
                "status": "pending",
                "created_at": _now(),
                "decided_at": None,
                "applied_revision": None,
                "origin": origin,
                "note": "",
                "match_mode": self._match_mode,
            }
            self._proposals[proposal["id"]] = proposal
            self._save()
            return self._public_proposal(proposal)

    def get_proposal(self, proposal_id: str) -> dict[str, Any]:
        with self._lock:
            p = self._proposals.get(proposal_id)
            if p is None:
                raise StoreError("proposal_not_found", f"No proposal has the id {proposal_id!r}.")
            return self._public_proposal(p)

    def decide(self, proposal_id: str, decision: str, actor: str) -> dict[str, Any]:
        """Accept or reject a proposal. Only an author's action reaches this."""
        if decision not in {"accept", "reject"}:
            raise StoreError("bad_decision", "decision must be 'accept' or 'reject'.")
        with self._lock:
            p = self._proposals.get(proposal_id)
            if p is None:
                raise StoreError("proposal_not_found", f"No proposal has the id {proposal_id!r}.")
            if p["status"] != "pending":
                return {"proposal": self._public_proposal(p), "already_decided": True}
            doc = self._doc(p["document_id"])
            p["decided_at"] = _now()
            if decision == "reject":
                p["status"] = "rejected"
                self._save()
                return {"proposal": self._public_proposal(p), "revision": doc["revision"]}

            content = doc["content"]
            try:
                if doc["revision"] == p["base_revision"]:
                    resolved = [ResolvedEdit(**e) for e in p["edits"]]
                else:
                    # The document moved on. Apply only if every quoted text is still
                    # present exactly once; otherwise the proposal is stale.
                    resolved = resolve_edits(content, p["edits"])
                    p["note"] = f"applied to revision {doc['revision']}, newer than the one proposed against"
                new_content = apply_edits(content, resolved)
            except PatchError as err:
                p["status"] = "stale"
                p["note"] = f"{err.code}: the text this proposal quotes has changed"
                self._save()
                raise StoreError(
                    "proposal_stale",
                    "The text this proposal quotes has changed, so it was not applied. Ask for a fresh proposal.",
                    {"proposal": self._public_proposal(p), "revision": doc["revision"]},
                ) from err
            self._write(doc, new_content, actor, f"accepted {p['id']}")
            p["status"] = "accepted"
            p["applied_revision"] = doc["revision"]
            self._save()
            return {"proposal": self._public_proposal(p), "revision": doc["revision"], "content": doc["content"]}

    def recent_proposals(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            rows = sorted(self._proposals.values(), key=lambda p: p["created_at"], reverse=True)
            return [self._public_proposal(p) for p in rows[:limit]]
