"""Only the bundled synthetic demo may make model calls."""
from contextvars import ContextVar
import gzip
from hashlib import sha256
import json
from pathlib import Path

_DATA = Path(__file__).resolve().parents[1] / "data"
_PINS = {
    "sessions.json": "8f93182464cdef7bcbc29464a3ea77af0b4e092deb25f874577120d950f43310",
    "intake.json": "677600726b4250c3d9babfda40c365b496d17b2319b5e2e6c41b274e0d4ce89f",
    "true_personas.json": "ce2339e2566d9b79c529f86cd42c9a97cbc1616bb91835c3b15f11ceb26b5600",
    "nemotron_pool.jsonl.gz": "ff4e5508c226c3fd24d4dcab43d28126825b02864cad0e37ee3d3774f1169a83",
}
_active = ContextVar("reviewed_demo", default=False)
_DENIED = "Model access is restricted to the bundled synthetic demo."


def require_demo():
    if not _active.get():
        raise PermissionError(_DENIED)


def reviewed_bytes(name, path=None):
    data = (Path(path) if path is not None else _DATA / name).read_bytes()
    if sha256(data).hexdigest() != _PINS[name]:
        raise PermissionError(_DENIED)
    return data


def demo_pool():
    data = gzip.decompress(reviewed_bytes("nemotron_pool.jsonl.gz"))
    return tuple(json.loads(line) for line in data.splitlines() if line.strip())


def demo_inputs(session, intake, persona, pool):
    # Always use fresh verified objects downstream. The caller's dicts and the
    # cached decoy pool can be mutated even after an equality check.
    sessions = json.loads(reviewed_bytes("sessions.json"))
    sid = session.get("id")
    sample = next((s for s in sessions if s["id"] == sid), None)
    if sample is None or sample != session:
        raise PermissionError(_DENIED)
    form = json.loads(reviewed_bytes("intake.json"))[sid]
    card = json.loads(reviewed_bytes("true_personas.json"))[sid]
    if form != intake or card != persona:
        raise PermissionError(_DENIED)
    decoys = demo_pool()
    if pool is not None and (not isinstance(pool, (list, tuple)) or tuple(pool) != decoys):
        raise PermissionError(_DENIED)
    return sample, form, card, decoys
