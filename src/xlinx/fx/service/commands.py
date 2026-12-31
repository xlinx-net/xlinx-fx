from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Command[TPayload](BaseModel):
    """Generic command payload.

    TPayload can be any Pydantic model or plain mapping that describes
    the parameters for this command.
    """

    kind: str = Field(
        ..., description="Logical command kind, e.g. 'read', 'write', 'dump'"
    )
    params: TPayload


class CommandRequest[TPayload](BaseModel):
    """Request to execute a command on a specific device."""

    correlation_id: str
    device_id: str
    command: Command[TPayload]
    source: str = Field(
        default="workflow",
        description="Origin of the request (e.g. workflow, api, cli)",
    )


class CommandResult(BaseModel):
    """Result of a command execution."""

    correlation_id: str
    device_id: str
    success: bool
    payload: dict[str, Any] | None = None
    error: str | None = None
