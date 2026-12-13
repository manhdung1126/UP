"""Domain-neutral schedule values and bounded, deterministic conflict grouping."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID


@dataclass(frozen=True)
class ScheduleBlock:
    kind: Literal["event", "workout", "meal"]
    resource_id: UUID
    title: str
    start_at: datetime
    end_at: datetime
    flexibility: Literal["fixed", "requires-confirmation"]
    end_estimated: bool = False

    @property
    def block_id(self):
        return f"{self.kind}:{self.resource_id}"

    @property
    def resource_uri(self):
        collection = {
            "event": "events",
            "workout": "workout-sessions",
            "meal": "planned-meals",
        }[self.kind]
        return f"/api/v1/{collection}/{self.resource_id}"


def conflict_groups(blocks):
    """Connected overlap groups, not a claim that all members overlap each other.

    Half-open intervals allow adjacency. Groups keep the response linear in the
    block count, including when all 500 blocks overlap (no quadratic pair list).
    """
    result, members, start, end = [], [], None, None

    def finish():
        if len(members) > 1:
            result.append(
                {
                    "blockIds": [block.block_id for block in members],
                    "startAt": start,
                    "endAt": end,
                    "certainty": "potential"
                    if any(b.end_estimated for b in members)
                    else "confirmed",
                }
            )

    for block in sorted(blocks, key=lambda b: (b.start_at, b.end_at, b.block_id)):
        if end is None or block.start_at >= end:
            finish()
            members, start, end = [block], block.start_at, block.end_at
        else:
            members.append(block)
            end = max(end, block.end_at)
    finish()
    return result
