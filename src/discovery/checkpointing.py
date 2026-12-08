"""LangGraph checkpoint construction and DB-authoritative stale recovery."""

import logging
import os
from contextlib import contextmanager

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .control import SessionControlEvent
from .domain import (
    AddItem,
    AppliedOperation,
    NewItemFields,
    RejectedOperation,
    RejectItem,
    RequirementItem,
    RequirementPatch,
    ReviseItem,
)
from .public_lookup import PublicSource
from .state import (
    Action,
    DiscoveryFinding,
    Message,
    ModelAttempt,
    Preview,
    Proposal,
    QuestionEvent,
    Recommendation,
    Review,
    Session,
    Snapshot,
    TargetRef,
    TurnOutcome,
)

CHECKPOINT_ALLOWLIST = (
    Action,
    AddItem,
    AppliedOperation,
    DiscoveryFinding,
    Message,
    ModelAttempt,
    NewItemFields,
    Preview,
    Proposal,
    PublicSource,
    QuestionEvent,
    Recommendation,
    RejectItem,
    RejectedOperation,
    RequirementItem,
    RequirementPatch,
    ReviseItem,
    Review,
    Session,
    SessionControlEvent,
    Snapshot,
    TargetRef,
    TurnOutcome,
)


def checkpoint_serde():
    return JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_ALLOWLIST)


def default_checkpointer():
    return InMemorySaver(serde=checkpoint_serde())


def postgres_dsn(environ=None):
    environ = os.environ if environ is None else environ
    names = {
        "PGHOST": "host",
        "PGPORT": "port",
        "PGUSER": "user",
        "PGPASSWORD": "password",
        "PGDATABASE": "dbname",
    }
    values = {target: environ[source] for source, target in names.items() if environ.get(source)}
    return make_conninfo(**values) if values else None


def make_postgres_saver(dsn):
    pool = ConnectionPool(
        conninfo=dsn,
        min_size=0,
        max_size=16,
        timeout=5.0,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "connect_timeout": 5,
        },
        open=True,
    )
    saver = PostgresSaver(pool, serde=checkpoint_serde())
    saver._discovery_pool = pool
    return saver


def close_postgres_saver(saver):
    pool = getattr(saver, "_discovery_pool", None)
    if pool is not None:
        pool.close()


@contextmanager
def platform_checkpoint_saver():
    dsn = postgres_dsn()
    if dsn is None:
        yield None
        return
    saver = make_postgres_saver(dsn)
    try:
        yield saver
    finally:
        close_postgres_saver(saver)


def pending_interrupts(graph, thread_id: str):
    state = graph.get_state({"configurable": {"thread_id": str(thread_id)}})
    values = []
    for task in state.tasks or ():
        values.extend(task.interrupts or ())
    return tuple(values)


def abandon_pending_thread(checkpointer, thread_id: str) -> None:
    if checkpointer is None:
        return
    delete = getattr(checkpointer, "delete_thread", None)
    if delete is not None:
        delete(str(thread_id))


def discard_stale_thread(saver, thread_id, db_revision):
    config = {"configurable": {"thread_id": str(thread_id)}}
    try:
        saved = saver.get_tuple(config)
    except Exception:
        logging.warning("Checkpoint read failed; rebuilding from authoritative database state")
        saver.delete_thread(str(thread_id))
        return True
    if saved is None:
        return False
    values = saved.checkpoint.get("channel_values") or {}
    revision = values.get("committed_revision")
    if revision is None:
        outcome = values.get("committed_outcome")
        revision = getattr(getattr(outcome, "snapshot", None), "revision", None)
    if isinstance(revision, int) and revision < db_revision:
        saver.delete_thread(str(thread_id))
        return True
    return False
