"""Start the local API with an event loop compatible with async Postgres."""

import asyncio
import os

import uvicorn


def main():
    server = uvicorn.Server(
        uvicorn.Config("backend.main:app", host="127.0.0.1", port=8001)
    )
    # Psycopg requires SelectorEventLoop on Windows. Runner also works on
    # Python 3.11+, without changing the event loop used by other applications.
    loop_factory = asyncio.SelectorEventLoop if os.name == "nt" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        runner.run(server.serve())


if __name__ == "__main__":
    main()
