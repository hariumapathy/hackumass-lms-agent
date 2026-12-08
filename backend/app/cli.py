"""Command-line entry point: `uv run app <command>`.

Commands are added by their specs: `openapi` (S02), `seed` (S03), `evals` (S26), `worker` (S10).
"""

import argparse
import asyncio
import json
import os
import sys
import time


def _openapi() -> int:
    from app.main import create_app

    print(json.dumps(create_app().openapi(), indent=2))
    return 0


def _seed(argv: list[str]) -> int:
    """S03: load the demo semester for one student account."""
    parser = argparse.ArgumentParser(prog="app seed", description="Load the S03 seed semester.")
    parser.add_argument("--user-email", default=None, help="account to seed (default demo)")
    parser.add_argument("--password", default=os.environ.get("SEED_PASSWORD"))
    parser.add_argument("--reset", action="store_true", help="replace this account's data")
    parser.add_argument("--embeddings", choices=["fake", "gemini"], default=None)
    args = parser.parse_args(argv)
    return _run_async(_seed_async(args))


async def _seed_async(args: argparse.Namespace) -> int:
    import psycopg
    from psycopg.rows import dict_row

    from app.core.embeddings import EmbeddingsConfigError, get_embeddings
    from app.core.settings import get_settings
    from app.db import seed

    settings = get_settings()
    if args.embeddings:
        settings = settings.model_copy(update={"embeddings_provider": args.embeddings})
    email = args.user_email or seed.DEMO_EMAIL
    try:
        embedder = get_embeddings(settings)  # fail before touching the database
        seed.load_fixtures()
    except (EmbeddingsConfigError, seed.SeedError) as exc:
        print(f"seed: {exc}", file=sys.stderr)
        return 1
    started = time.monotonic()
    key = settings.supabase_service_role_key
    try:
        async with await psycopg.AsyncConnection.connect(
            settings.database_url,
            autocommit=True,
            row_factory=dict_row,  # type: ignore[arg-type]
        ) as conn:
            user_id = await seed.ensure_auth_user(
                conn,
                email,
                args.password,
                supabase_url=settings.supabase_url,
                service_key=key.get_secret_value() if key else None,
            )
            result = await seed.seed_user(conn, user_id, embedder, reset=args.reset)
    except seed.SeedError as exc:
        print(f"seed: {exc}", file=sys.stderr)
        return 1
    counts = ", ".join(f"{k} {v}" for k, v in sorted(result.counts.items()))
    print(
        f"Seeded {email} ({user_id}) with {embedder.name} embeddings in "
        f"{time.monotonic() - started:.1f}s: {counts}"
    )
    if seed.is_local(settings.supabase_url) and args.password is None:
        print(f"Local sign-in: {email} / {seed.LOCAL_DEFAULT_PASSWORD}")
    return 0


def _serve(argv: list[str]) -> int:
    """Run the API without auto-reload on the right event loop (selector on Windows, for psycopg).
    `make demo-api` uses this: on Windows `uvicorn --reload` can hang or leave a stale server."""
    import uvicorn

    parser = argparse.ArgumentParser(prog="app serve")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    opts = parser.parse_args(argv)
    server = uvicorn.Server(uvicorn.Config("app.main:app", host=opts.host, port=opts.port))
    return _run_async(server.serve()) or 0


def _worker(argv: list[str]) -> int:
    """S10: run the Procrastinate worker (queues `sync` + `process`) with the periodic schedule."""
    from app.core.crypto import CryptoError
    from app.sync.jobs import app as queue_app
    from app.sync.jobs import check_worker_config

    try:
        check_worker_config()  # refuses to start without ENCRYPTION_KEY
    except CryptoError as exc:
        print(f"worker: {exc}", file=sys.stderr)
        return 1
    import app.connectors.registry  # noqa: F401  (registers available connectors)

    async def run() -> None:
        async with queue_app.open_async():
            await queue_app.run_worker_async(queues=["sync", "process"], concurrency=4)

    return _run_async(run())


def _evals(argv: list[str]) -> int:
    """S26: golden questions against the real agent (mock semester until the S03 seed)."""
    parser = argparse.ArgumentParser(prog="app evals")
    parser.add_argument("--only", help="comma-separated golden ids, e.g. G01,G05")
    parser.add_argument("--model", help="Gemini model id (overrides GEMINI_MODEL)")
    parser.add_argument("--delay", type=float, default=4.0, help="seconds between questions")
    parser.add_argument("--db", action="store_true", help="run on DATABASE_URL (the seed)")
    parser.add_argument("--user-email", default="demo@example.com", help="seeded account")
    opts = parser.parse_args(argv)
    if opts.model:
        os.environ["GEMINI_MODEL"] = opts.model
    os.environ["CHAT_MODE"] = "agent"
    if opts.db:
        os.environ["DATA_SOURCE"] = "db"

    from app.core.settings import get_settings
    from app.evals import EVALS_DIR, format_table, load_cases, run_all, summarize, write_report
    from app.main import create_app

    get_settings.cache_clear()
    settings = get_settings()
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY is not set in .env", file=sys.stderr)
        return 2
    runtime = create_app().state.chat_runtime
    cases = load_cases()
    if opts.only:
        wanted = set(opts.only.split(","))
        cases = [c for c in cases if c.id in wanted]
    results: list = []

    async def go() -> None:
        from app.core.auth import UserCtx
        from app.evals import EVAL_USER

        user = EVAL_USER
        if opts.db:
            import psycopg

            async with await psycopg.AsyncConnection.connect(settings.database_url) as conn:
                cur = await conn.execute(
                    "select id from auth.users where email = %s", (opts.user_email,)
                )
                row = await cur.fetchone()
            if row is None:
                raise SystemExit(f"no account {opts.user_email}: run `uv run app seed` first")
            user = UserCtx(user_id=row[0], email=opts.user_email)
        results.extend(await run_all(runtime, cases, delay_s=opts.delay, user=user))

    _run_async(go())
    source = "seed DB" if opts.db else "mock semester"
    summary = summarize(results, f"gemini/{settings.gemini_model} on {source}")
    print(format_table(results, summary))
    print(f"report: {write_report(results, summary, EVALS_DIR / 'reports')}.json/.md")
    return 0


def _run_async(coro) -> int:  # noqa: ANN001
    if sys.platform == "win32":  # psycopg async needs a selector loop on Windows
        return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(coro)


def _retry_processing(argv: list[str]) -> int:
    from uuid import UUID

    parser = argparse.ArgumentParser(prog="app retry-processing")
    parser.add_argument("--user-id", required=True, type=UUID)
    opts = parser.parse_args(argv)

    async def run() -> int:
        from app.sync.intents import resume
        from app.sync.jobs import _connect

        async with await _connect() as conn:
            count = await resume(conn, opts.user_id)
        print(f"Resumed {count} processing intents after operator repair.")
        return 0

    return _run_async(run())


def _embedding_preview(argv: list[str]) -> int:
    from uuid import UUID

    parser = argparse.ArgumentParser(prog="app embedding-backfill-preview")
    parser.add_argument("--user-id", required=True, type=UUID)
    parser.add_argument("--course-id", type=UUID)
    parser.add_argument("--target-provider", required=True, choices=["fake", "gemini"])

    def bounded(maximum: int):
        def parse(value: str) -> int:
            try:
                result = int(value)
            except ValueError:
                raise argparse.ArgumentTypeError("Expected a positive integer.") from None
            if not 1 <= result <= maximum:
                raise argparse.ArgumentTypeError(f"Expected a value between 1 and {maximum}.")
            return result

        return parse

    parser.add_argument("--max-chunks", type=bounded(500), default=100)
    parser.add_argument("--max-bytes", type=bounded(10485760), default=1048576)
    opts = parser.parse_args(argv)

    async def run() -> int:
        import psycopg
        from psycopg.rows import dict_row

        from app.core.embeddings import describe_embeddings
        from app.core.settings import get_settings
        from app.db.embedding_preview import PreviewLimits, build_preview

        try:
            target = describe_embeddings(opts.target_provider)
            async with await psycopg.AsyncConnection.connect(
                get_settings().database_url,
                autocommit=True,
                row_factory=dict_row,  # type: ignore[arg-type]
                connect_timeout=5,
                options="-c statement_timeout=5000",
            ) as conn:
                result = await build_preview(
                    conn,
                    opts.user_id,
                    target,
                    course_id=opts.course_id,
                    limits=PreviewLimits(opts.max_chunks, opts.max_bytes),
                )
        except Exception:
            # Never expose DSNs, SQL/parameters, private metadata or exception response text.
            print(
                "Preview unavailable. Check account, course, limits and database access.",
                file=sys.stderr,
            )
            return 1
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0

    return _run_async(run())


def _embedding_stage(argv: list[str]) -> int:
    from uuid import UUID

    from app.db.embedding_staging import DIGEST

    parser = argparse.ArgumentParser(prog="app embedding-backfill-stage")
    parser.add_argument("--user-id", required=True, type=UUID)
    parser.add_argument("--course-id", type=UUID)
    parser.add_argument("--target-provider", required=True, choices=["fake", "gemini"])
    parser.add_argument("--approve-embedding-spend", action="store_true", required=True)

    def digest(value: str) -> str:
        if not DIGEST.fullmatch(value):
            raise argparse.ArgumentTypeError("Expected a complete preview digest.")
        return value

    def bounded(maximum: int):
        def parse(value: str) -> int:
            try:
                result = int(value)
            except ValueError:
                raise argparse.ArgumentTypeError("Expected a positive integer.") from None
            if not 1 <= result <= maximum:
                raise argparse.ArgumentTypeError(f"Expected a value between 1 and {maximum}.")
            return result

        return parse

    parser.add_argument("--expected-preview-digest", required=True, type=digest)
    parser.add_argument("--max-chunks", type=bounded(500), default=100)
    parser.add_argument("--max-bytes", type=bounded(10485760), default=1048576)
    opts = parser.parse_args(argv)

    async def run() -> int:
        import psycopg
        from psycopg.rows import dict_row

        from app.core.crypto import get_fernet
        from app.core.embeddings import describe_embeddings, get_embeddings
        from app.core.settings import get_settings
        from app.db.embedding_preview import PreviewLimits
        from app.db.embedding_staging import get_staging_storage, stage_embeddings

        try:
            if get_settings().app_env == "production" and opts.target_provider == "fake":
                raise ValueError("Synthetic staging is unavailable in production.")
            settings = get_settings().model_copy(
                update={"embeddings_provider": opts.target_provider}
            )
            target = describe_embeddings(opts.target_provider)
            fernet, storage = get_fernet(), get_staging_storage()
            async with await psycopg.AsyncConnection.connect(
                settings.database_url,
                autocommit=True,
                row_factory=dict_row,  # type: ignore[arg-type]
                connect_timeout=5,
                options="-c statement_timeout=5000",
            ) as conn:
                result = await stage_embeddings(
                    conn,
                    opts.user_id,
                    target,
                    expected_digest=opts.expected_preview_digest,
                    approved=opts.approve_embedding_spend,
                    course_id=opts.course_id,
                    limits=PreviewLimits(opts.max_chunks, opts.max_bytes),
                    provider_factory=lambda: get_embeddings(settings, max_retries=0),
                    storage=storage,
                    fernet=fernet,
                )
        except Exception:
            print(
                "Staging unavailable. Check the approved preview and configuration.",
                file=sys.stderr,
            )
            return 1
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0

    return _run_async(run())


def _workspace_access(argv: list[str]) -> int:
    from uuid import UUID

    parser = argparse.ArgumentParser(prog="app workspace-access")
    parser.add_argument("--user-id", required=True, type=UUID)
    parser.add_argument("--action", required=True, choices=["grant", "revoke"])
    opts = parser.parse_args(argv)

    async def run() -> int:
        import psycopg
        from psycopg.rows import dict_row

        from app.core.settings import get_settings
        from app.db.workspace_access import set_access

        try:
            async with await psycopg.AsyncConnection.connect(
                get_settings().database_url,
                autocommit=True,
                row_factory=dict_row,  # type: ignore[arg-type]
                connect_timeout=5,
                options="-c statement_timeout=5000",
            ) as conn:
                mode = await set_access(conn, opts.user_id, opts.action)
        except Exception:
            print(
                "Workspace access unavailable. Check the account and configuration, "
                "or retry after active work finishes.",
                file=sys.stderr,
            )
            return 1
        print(
            "Workspace access updated."
            if mode == "enforced"
            else "Workspace grant stored; not enforced in this environment."
        )
        return 0

    return _run_async(run())


COMMANDS = {
    "workspace-access": _workspace_access,
    "openapi": lambda _argv: _openapi(),
    "embedding-backfill-preview": _embedding_preview,
    "embedding-backfill-stage": _embedding_stage,
    "seed": _seed,
    "worker": _worker,
    "retry-processing": _retry_processing,
    "serve": _serve,
    "evals": _evals,
}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in {"-h", "--help"}:
        print("usage: app <command>\n\ncommands: " + ", ".join(COMMANDS))
        return 0
    command = COMMANDS.get(args[0])
    if command is None:
        print(f"unknown command: {args[0]}", file=sys.stderr)
        return 2
    return command(args[1:])


if __name__ == "__main__":
    raise SystemExit(main())
