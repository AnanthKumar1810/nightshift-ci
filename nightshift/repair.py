"""Produce a new, compile-verified candidate file on explicit operator request."""
import os
from tempfile import NamedTemporaryFile

from .event import InvalidEvent, read_artifact
from .worker import compile_candidate


def export_candidate(source, output):
    raw = read_artifact(source)
    try:
        result, candidate = compile_candidate(raw.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise InvalidEvent("invalid source snapshot") from error
    if candidate is None:
        raise InvalidEvent("no compile-verified candidate for this source")
    # A hard link commits the file atomically and refuses an existing output path.
    with NamedTemporaryFile(dir=output.parent) as temporary:
        temporary.write(candidate.encode("utf-8"))
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, output)
    return result
