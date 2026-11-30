"""Own the lifecycle of an optional local llama.cpp model process."""
import asyncio
from contextlib import asynccontextmanager, closing
import os
import secrets
import signal
import socket

from .worker import MODEL


class ModelUnavailable(RuntimeError):
    pass


def available_port():
    with closing(socket.socket()) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


async def endpoint_ok(port, token, endpoint):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        request = (
            f"GET {endpoint} HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            f"Authorization: Bearer {token}\r\nConnection: close\r\n\r\n"
        )
        writer.write(request.encode("ascii"))
        await writer.drain()
        status = await reader.readline()
        return status.startswith(b"HTTP/1.") and status.split()[1:2] == [b"200"]
    finally:
        writer.close()


async def ready(process, port, token, timeout):
    try:
        async with asyncio.timeout(timeout):
            while process.returncode is None:
                try:
                    health = await asyncio.wait_for(endpoint_ok(port, token, "/health"), 1)
                    if health and await asyncio.wait_for(endpoint_ok(port, token, "/v1/models"), 1):
                        return
                except (OSError, TimeoutError, ValueError):
                    pass
                await asyncio.sleep(0.25)
    except TimeoutError as error:
        raise ModelUnavailable("local inference did not become ready") from error
    raise ModelUnavailable(f"local inference exited with status {process.returncode}")


async def stop(process):
    if process.returncode is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    await process.wait()


@asynccontextmanager
async def managed_model(options):
    options.port = options.port or available_port()
    options.model_token = secrets.token_urlsafe(32)
    if not options.model.is_file():
        raise ModelUnavailable("model file does not exist")
    command = (
        options.llama_server, "-m", str(options.model.resolve()),
        "--host", "127.0.0.1", "--port", str(options.port), "--alias", MODEL,
        "--threads", str(options.model_threads), "--ctx-size", "1024",
        "--parallel", "1", "--n-gpu-layers", "0", "--no-webui",
    )
    env = {"PATH": os.defpath, "LLAMA_API_KEY": options.model_token}
    # Guard subprocess creation as well as inference against a mid-run signal.
    spawn = asyncio.create_task(asyncio.create_subprocess_exec(
        *command, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True, env=env,
    ))
    try:
        process = await asyncio.shield(spawn)
    except asyncio.CancelledError:
        process = await spawn
        await stop(process)
        raise
    try:
        await ready(process, options.port, options.model_token, options.model_startup_timeout)
        yield process.pid
    finally:
        await stop(process)
