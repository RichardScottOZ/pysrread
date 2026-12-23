"""Lightweight tracker for unexpected / unseen structural features encountered in Surpac files."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class UnseenTracker:
    events: list[str] = field(default_factory=list)
    _seen: set[str] = field(default_factory=set, repr=False)

    def note(self, kind: str, detail: str) -> None:
        key = f"{kind}:{detail}"
        if key not in self._seen:
            self._seen.add(key)
            self.events.append(f"{kind}: {detail}")

    def report(self) -> str:
        return "\n".join(self.events)
