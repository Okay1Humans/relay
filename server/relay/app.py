"""Relay HTTP API. Run with: uvicorn relay.app:create_app --factory"""
import csv
import hashlib
import hmac
import inspect
import io
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import timezone
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from anyio import to_thread
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, ValidationError
from starlette.datastructures import Headers, MutableHeaders

from . import db, flights, limits
from .flags import flags_for
from .metrics import challenge_metrics, person
from .packs import Exercise, Pack, canonical, digest, grade

ROOT = Path(__file__).resolve().parents[2]
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
MAX_BODY = 1_000_000


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: list[str] | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details or []


def _clean(value: str) -> str:
    value = " ".join(value.split())
    if not value or not value.isprintable():
        raise ValueError("must contain ordinary visible text")
    return value


Name = Annotated[str, Field(max_length=80), AfterValidator(_clean)]
Nickname = Annotated[str, Field(max_length=30), AfterValidator(_clean)]


class OrganizerIn(BaseModel):
    name: Name
    invite: str = ""


class ChallengeIn(BaseModel):
    pack_id: str
    pack_version: int
    title: Name
    is_test: bool = False


class ChallengePatch(BaseModel):
    closed: bool


class JoinIn(BaseModel):
    id: UUID
    token: Annotated[str, Field(min_length=32, max_length=128)]
    nickname: Nickname


class SubmissionIn(BaseModel):
    id: UUID
    exercise_id: Annotated[str, Field(max_length=60)]
    answer: Any
    answered_at: AwareDatetime


class SyncIn(BaseModel):
    submissions: Annotated[list[SubmissionIn], Field(max_length=200)]


def _hash(secret: str) -> str:
    # These are long random secrets, not passwords, so a plain fast hash is enough.
    return hashlib.sha256(secret.encode()).hexdigest()


async def _bearer(authorization: Annotated[str, Header()] = "") -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "no_key", "This needs a key.")
    return token


def _organizer(conn: Connection, key: str) -> dict:
    row = conn.execute("SELECT id, name FROM organizers WHERE key_hash = %s", (_hash(key),)).fetchone()
    if not row:
        raise ApiError(401, "bad_key", "That organizer key is not recognized.")
    return row


def _participant(conn: Connection, key: str) -> UUID:
    row = conn.execute("SELECT id FROM participants WHERE token_hash = %s", (_hash(key),)).fetchone()
    if not row:
        raise ApiError(401, "bad_key", "This device is not joined to that challenge.")
    return row["id"]


# Parameters of these types are filled in by transaction(), not by FastAPI.
Conn = Annotated[Connection, "the transaction"]
Organizer = Annotated[dict, _organizer]
Participant = Annotated[UUID, _participant]


def transaction(endpoint):
    """Run an endpoint, its key check and its commit as one transaction in one worker thread.

    As separate FastAPI dependencies, each of those steps needed a thread of its own
    while the request kept its connection. With enough requests at once, every
    thread was waiting for a connection and every connection was waiting for a
    thread. Now a request that has a connection never waits for anything else.
    """
    signature = inspect.signature(endpoint)
    checks = {name: p.annotation.__metadata__[0] for name, p in signature.parameters.items()
              if p.annotation in (Organizer, Participant)}
    outside = [p for name, p in signature.parameters.items() if name not in checks and p.annotation is not Conn]
    given = [inspect.Parameter("_request", inspect.Parameter.KEYWORD_ONLY, annotation=Request)]
    if checks:
        given.append(inspect.Parameter("_key", inspect.Parameter.KEYWORD_ONLY,
                                       annotation=Annotated[str, Depends(_bearer)]))

    @wraps(endpoint)
    def call(*, _request, _key="", **values):
        with _request.app.state.pool.connection() as conn:
            values |= {name: check(conn, _key) for name, check in checks.items()}
            return endpoint(conn=conn, **values)
    call.__signature__ = signature.replace(
        parameters=[p.replace(kind=inspect.Parameter.KEYWORD_ONLY) for p in outside] + given)
    return call


def parse_pack(raw: Any) -> tuple[Pack, dict]:
    try:
        pack = Pack.model_validate(raw)
    except ValidationError as error:
        details = []
        for item in error.errors()[:20]:
            where = ".".join(str(part) for part in item["loc"])
            details.append(f"{where}: {item['msg']}" if where else item["msg"])
        raise ApiError(422, "bad_pack", "This pack file has problems.", details)
    content = pack.model_dump(exclude_none=True)
    if "\\u0000" in json.dumps(content):
        raise ApiError(422, "bad_pack", "This pack file contains an unusable character (NUL).")
    return pack, content


def store_pack(conn: Connection, raw: Any, organizer_id: int | None) -> dict:
    pack, content = parse_pack(raw)
    sha = digest(content)
    owner = conn.execute("SELECT uploaded_by FROM packs WHERE pack_id = %s ORDER BY version LIMIT 1",
                         (pack.id,)).fetchone()
    if owner and owner["uploaded_by"] != organizer_id:
        raise ApiError(409, "pack_owned", f"The pack id '{pack.id}' belongs to someone else. "
                       "Give your adaptation its own id and fill in adapted_from.")
    created = conn.execute(
        "INSERT INTO packs (pack_id, version, content, sha256, uploaded_by) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT DO NOTHING RETURNING pack_id",
        (pack.id, pack.version, Jsonb(content), sha, organizer_id)).fetchone()
    if not created:
        existing = conn.execute("SELECT sha256, uploaded_by FROM packs WHERE pack_id = %s AND version = %s",
                                (pack.id, pack.version)).fetchone()
        if existing["sha256"] != sha or existing["uploaded_by"] != organizer_id:
            raise ApiError(409, "version_exists", f"Version {pack.version} is already published and cannot change. "
                           "Raise the version number.")
    return {"pack_id": pack.id, "version": pack.version, "created": bool(created)}


_packs: dict[str, tuple[Pack, str]] = {}  # by content hash, so an entry can never be out of date


def load_pack(conn: Connection, pack_id: str, version: int) -> tuple[Pack, str]:
    """The pack, parsed and as JSON text. The content is only fetched the first time."""
    row = conn.execute("SELECT sha256 FROM packs WHERE pack_id = %s AND version = %s", (pack_id, version)).fetchone()
    if not row:
        raise ApiError(404, "no_pack", "That pack does not exist.")
    if not (found := _packs.get(row["sha256"])):
        content = conn.execute("SELECT content FROM packs WHERE pack_id = %s AND version = %s",
                               (pack_id, version)).fetchone()["content"]
        text = canonical(content)
        if len(_packs) >= 100:
            _packs.pop(next(iter(_packs)), None)
        found = _packs[row["sha256"]] = (Pack.model_validate_json(text), text)
    return found


def sync(conn: Connection, participant_id: UUID, batch: list[SubmissionIn]) -> dict:
    """Apply a batch exactly once. Everything here is one transaction."""
    # Locking the participant makes two devices or overlapping retries take turns,
    # so the completion check below always sees every earlier answer.
    who = conn.execute(
        "SELECT c.id AS challenge_id, c.pack_id, c.pack_version, c.closed_at, now() AS now FROM participants p "
        "JOIN challenges c ON c.id = p.challenge_id WHERE p.id = %s FOR UPDATE OF p", (participant_id,)).fetchone()
    if not who:
        raise ApiError(401, "bad_key", "This participant no longer exists.")
    pack, _ = load_pack(conn, who["pack_id"], who["pack_version"])
    exercises = {e.id: (e, None) for e in pack.exercises()} | pack.quiz_phases(participant_id)
    results, counts = [], {"accepted": 0, "duplicate": 0, "rejected": 0}

    def record(item: SubmissionIn, status: str, **extra) -> None:
        counts[status] += 1
        results.append({"id": str(item.id), "status": status, **extra})

    for item in batch:
        exercise, phase = exercises.get(item.exercise_id, (None, None))
        correct = grade(exercise, item.answer) if exercise else None
        if phase and item.answer is None:
            correct = False  # "I don't know yet" is a real quiz answer
        if exercise is None:
            record(item, "rejected", reason="unknown_exercise")
            continue
        if correct is None:
            record(item, "rejected", reason="bad_answer")
            continue
        late = who["closed_at"] and item.answered_at > who["closed_at"]
        # Insert first: nearly every answer is new, so asking beforehand would waste a round trip.
        if not late and conn.execute(
                "INSERT INTO submissions (id, participant_id, exercise_id, answer, correct, answered_at, phase, "
                "challenge_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING RETURNING id",
                (item.id, participant_id, item.exercise_id, Jsonb(item.answer), correct,
                 min(item.answered_at, who["now"]), phase, who["challenge_id"])).fetchone():
            record(item, "accepted", correct=correct)
            continue
        existing = conn.execute("SELECT participant_id, exercise_id, answer, correct FROM submissions WHERE id = %s",
                                (item.id,)).fetchone()
        if late and not existing:
            record(item, "rejected", reason="challenge_closed")
            continue
        same = existing and (existing["participant_id"], existing["exercise_id"], existing["answer"]) == (
            participant_id, item.exercise_id, item.answer)
        if same:
            record(item, "duplicate", correct=existing["correct"])
        else:
            record(item, "rejected", reason="id_conflict")

    solved = {r["exercise_id"]: r["at"] for r in conn.execute(
        "SELECT exercise_id, min(answered_at) AS at FROM submissions WHERE participant_id = %s AND correct "
        "AND phase IS NULL GROUP BY exercise_id", (participant_id,))}
    completed = {}
    for day in pack.days:
        needed = [b.id for b in day.blocks if isinstance(b, Exercise)]
        if all(e in solved for e in needed):
            completed[day.id] = max(solved[e] for e in needed)
    if completed:
        conn.execute("INSERT INTO day_completions (participant_id, day_id, completed_at) "
                     "SELECT %s, * FROM unnest(%s::text[], %s::timestamptz[]) ON CONFLICT DO NOTHING",
                     (participant_id, list(completed), list(completed.values())))
    if batch:
        conn.execute("INSERT INTO sync_batches (participant_id, accepted, duplicate, rejected) VALUES (%s, %s, %s, %s)",
                     (participant_id, counts["accepted"], counts["duplicate"], counts["rejected"]))
    return {"results": results, "solved": sorted(solved), "completed_days": list(completed)}


class Guard:
    """Request limits, body size and headers. Plain ASGI: Starlette's @app.middleware costs a task per request."""

    def __init__(self, app, limiter: limits.Limiter | None):
        self.app, self.limiter = app, limiter

    def refusal(self, scope) -> JSONResponse | None:
        headers = Headers(scope=scope)
        if self.limiter:
            seconds = self.limiter.wait(scope["method"], scope["path"], scope["client"][0] if scope["client"] else "",
                                        headers.get("authorization", ""))
            if seconds:
                return JSONResponse({"error": "slow_down", "message": f"Too many requests. Try again in {seconds} seconds.",
                                     "details": []}, 429, headers={"Retry-After": str(seconds)})
        if scope["method"] in ("POST", "PATCH", "PUT"):
            size = headers.get("content-length", "")
            if not size.isdigit():
                return JSONResponse({"error": "no_length", "message": "Content-Length is required.", "details": []}, 411)
            if int(size) > MAX_BODY:
                return JSONResponse({"error": "too_large", "message": "That is over 1 MB.", "details": []}, 413)
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)
        await (self.refusal(scope) or self.app)(scope, receive, send_with_headers)


def create_app(url: str | None = None, web_dist: Path | None = None, invite: str | None = None,
               rate_limit: str | None = None) -> FastAPI:
    limiter = limits.from_setting(rate_limit if rate_limit is not None else os.environ.get("RELAY_RATE_LIMIT", ""))
    invite_code = invite if invite is not None else os.environ.get("RELAY_INVITE_CODE", "")
    dist = web_dist or Path(os.environ.get("RELAY_WEB_DIST", ROOT / "web" / "dist"))
    search_url = os.environ.get("RELAY_SEARCH_URL", "").rstrip("/")
    packs_dir = Path(os.environ.get("RELAY_PACKS_DIR", ROOT / "packs"))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = app.state.pool = db.open_pool(url or db.database_url())
        # More threads than connections would only wait, and compete for the interpreter.
        to_thread.current_default_thread_limiter().total_tokens = pool.max_size
        db.migrate(pool)
        for file in sorted(packs_dir.glob("*/pack.json")):
            with pool.connection() as conn:
                store_pack(conn, json.loads(file.read_text(encoding="utf-8")), None)
        yield
        pool.close()
        db.stop_dev_server()

    app = FastAPI(title="Relay", version="0.1.0", lifespan=lifespan)

    @app.exception_handler(ApiError)
    async def api_error(_: Request, e: ApiError):
        return JSONResponse({"error": e.code, "message": e.message, "details": e.details}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        details = [f"{'.'.join(str(p) for p in i['loc'][1:])}: {i['msg']}" for i in e.errors()[:20]]
        return JSONResponse({"error": "bad_request", "message": "That request was not valid.", "details": details}, 422)

    app.add_middleware(Guard, limiter=limiter)

    def own_challenge(conn: Connection, organizer: dict, challenge_id: int) -> dict:
        row = conn.execute("SELECT * FROM challenges WHERE id = %s AND organizer_id = %s",
                           (challenge_id, organizer["id"])).fetchone()
        if not row:
            raise ApiError(404, "no_challenge", "You have no challenge with that number.")
        return row

    # --- anyone -------------------------------------------------------------

    @app.get("/api/health")
    @transaction
    def health(conn: Conn):
        conn.execute("SELECT 1")
        return {"ok": True}

    @app.get("/api/config")
    @transaction
    def config(conn: Conn, x_relay_device: Annotated[str, Header(max_length=64)] = ""):
        flags = flags_for(conn, x_relay_device)
        practice = conn.execute(
            "SELECT c.code, c.title, k.content->>'language' AS language, jsonb_array_length(k.content->'days') AS days "
            "FROM challenges c JOIN packs k ON k.pack_id = c.pack_id AND k.version = c.pack_version "
            "WHERE c.practice AND c.closed_at IS NULL ORDER BY c.id LIMIT 20").fetchall() if flags["open-practice"] else []
        return {"invite_required": bool(invite_code), "flags": flags, "practice": practice}

    @app.get("/api/flights")
    @transaction
    def flight_list(conn: Conn, q: Annotated[str, Query(max_length=100)] = "",
                    where: Literal["", "air", "ground", "off", "failsafe"] = "",
                    x_relay_device: Annotated[str, Header(max_length=64)] = ""):
        elastic = search_url if flags_for(conn, x_relay_device)["typo-search"] else ""
        return {"overview": flights.overview(conn), **flights.search(conn, q, where, elastic)}

    @app.get("/api/flights/{flight}")
    @transaction
    def flight_trace(flight: str, conn: Conn):
        found = flights.trace(conn, flight)
        if not found:
            raise ApiError(404, "no_flight", "There is no flight with that number.")
        return found

    @app.get("/api/challenges/{code}")
    @transaction
    def open_challenge(code: str, conn: Conn):
        row = conn.execute(
            "SELECT c.code, c.title, c.pack_id, c.pack_version, c.closed_at, o.name AS organizer FROM challenges c "
            "JOIN organizers o ON o.id = c.organizer_id WHERE c.code = %s", (code.upper(),)).fetchone()
        if not row:
            raise ApiError(404, "no_challenge", "No challenge has that code.")
        pack = load_pack(conn, row["pack_id"], row["pack_version"])[1]
        row["closed_at"] = row["closed_at"] and row["closed_at"].isoformat()
        # The pack is already JSON text; decoding and encoding it again was most of the cost of this request.
        return Response(json.dumps(row)[:-1] + ', "pack": ' + pack + "}", media_type="application/json")

    @app.post("/api/challenges/{code}/join")
    @transaction
    def join(code: str, body: JoinIn, conn: Conn):
        row = conn.execute("SELECT id, closed_at FROM challenges WHERE code = %s", (code.upper(),)).fetchone()
        if not row:
            raise ApiError(404, "no_challenge", "No challenge has that code.")
        # The client picks the id and token, so a join whose reply was lost can simply be sent again.
        existing = conn.execute("SELECT challenge_id, token_hash FROM participants WHERE id = %s", (body.id,)).fetchone()
        if not existing:
            if row["closed_at"]:
                raise ApiError(409, "challenge_closed", "This challenge has ended.")
            conn.execute("INSERT INTO participants (id, challenge_id, nickname, token_hash) VALUES (%s, %s, %s, %s) "
                         "ON CONFLICT DO NOTHING", (body.id, row["id"], body.nickname, _hash(body.token)))
            existing = conn.execute("SELECT challenge_id, token_hash FROM participants WHERE id = %s",
                                    (body.id,)).fetchone()
        if not existing or existing["challenge_id"] != row["id"] or not hmac.compare_digest(existing["token_hash"], _hash(body.token)):
            raise ApiError(409, "id_conflict", "That participant id is already in use.")
        return {"id": str(body.id)}

    # --- participants -------------------------------------------------------

    @app.post("/api/sync")
    @transaction
    def sync_route(body: SyncIn, who: Participant, conn: Conn):
        return sync(conn, who, body.submissions)

    @app.delete("/api/me", status_code=204)
    @transaction
    def leave(who: Participant, conn: Conn):
        conn.execute("DELETE FROM participants WHERE id = %s", (who,))

    # --- organizers ---------------------------------------------------------

    @app.post("/api/organizers", status_code=201)
    @transaction
    def new_organizer(body: OrganizerIn, conn: Conn):
        if invite_code and not hmac.compare_digest(body.invite.encode(), invite_code.encode()):
            raise ApiError(403, "bad_invite", "That invite code is not right.")
        key = "relay_" + secrets.token_urlsafe(24)
        conn.execute("INSERT INTO organizers (name, key_hash) VALUES (%s, %s)", (body.name, _hash(key)))
        return {"name": body.name, "key": key}

    @app.get("/api/organizer")
    @transaction
    def me(organizer: Organizer, conn: Conn):
        challenges = conn.execute(
            "SELECT c.id, c.code, c.title, c.pack_id, c.pack_version, c.is_test, c.created_at, c.closed_at, "
            "(SELECT count(*) FROM participants p WHERE p.challenge_id = c.id) AS joined "
            "FROM challenges c WHERE organizer_id = %s ORDER BY c.id DESC", (organizer["id"],)).fetchall()
        packs = conn.execute(
            "SELECT DISTINCT ON (pack_id) pack_id, version, content->>'title' AS title, "
            "content->>'summary' AS summary, content->>'language' AS language, content->>'level' AS level, "
            "content->>'license' AS license, jsonb_array_length(content->'days') AS days, "
            "uploaded_by IS NOT NULL AS mine FROM packs WHERE uploaded_by IS NULL OR uploaded_by = %s "
            "ORDER BY pack_id, version DESC", (organizer["id"],)).fetchall()
        return {"name": organizer["name"], "challenges": challenges, "packs": packs}

    def visible_pack(conn: Connection, organizer: dict, pack_id: str, version: int) -> dict:
        row = conn.execute("SELECT content FROM packs WHERE pack_id = %s AND version = %s "
                           "AND (uploaded_by IS NULL OR uploaded_by = %s)",
                           (pack_id, version, organizer["id"])).fetchone()
        if not row:
            raise ApiError(404, "no_pack", "That pack does not exist.")
        return row["content"]

    @app.post("/api/packs")
    @transaction
    def upload_pack(body: dict[str, Any], organizer: Organizer, conn: Conn):
        return store_pack(conn, body, organizer["id"])

    @app.get("/api/packs/{pack_id}/{version}")
    @transaction
    def download_pack(pack_id: str, version: int, organizer: Organizer, conn: Conn):
        return visible_pack(conn, organizer, pack_id, version)

    @app.post("/api/challenges", status_code=201)
    @transaction
    def create_challenge(body: ChallengeIn, organizer: Organizer, conn: Conn):
        visible_pack(conn, organizer, body.pack_id, body.pack_version)
        for _ in range(5):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            row = conn.execute(
                "INSERT INTO challenges (code, organizer_id, pack_id, pack_version, title, is_test) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (code) DO NOTHING RETURNING id, code",
                (code, organizer["id"], body.pack_id, body.pack_version, body.title, body.is_test)).fetchone()
            if row:
                return row
        raise ApiError(503, "no_code", "Could not pick a join code. Try again.")

    @app.patch("/api/organizer/challenges/{challenge_id}")
    @transaction
    def update_challenge(challenge_id: int, body: ChallengePatch, organizer: Organizer, conn: Conn):
        own_challenge(conn, organizer, challenge_id)
        conn.execute("UPDATE challenges SET closed_at = CASE WHEN %s THEN coalesce(closed_at, now()) END WHERE id = %s",
                     (body.closed, challenge_id))
        return {"closed": body.closed}

    @app.get("/api/organizer/challenges/{challenge_id}")
    @transaction
    def dashboard(challenge_id: int, organizer: Organizer, conn: Conn):
        challenge = own_challenge(conn, organizer, challenge_id)
        pack, _ = load_pack(conn, challenge["pack_id"], challenge["pack_version"])
        info = {k: challenge[k] for k in ("id", "code", "title", "pack_id", "pack_version", "is_test",
                                          "created_at", "closed_at")}
        return {"challenge": info, "pack_title": pack.title, **challenge_metrics(conn, challenge, pack)}

    @app.get("/api/organizer/challenges/{challenge_id}/people/{participant_id}")
    @transaction
    def one_person(challenge_id: int, participant_id: UUID, organizer: Organizer, conn: Conn):
        challenge = own_challenge(conn, organizer, challenge_id)
        found = person(conn, challenge, load_pack(conn, challenge["pack_id"], challenge["pack_version"])[0], participant_id)
        if not found:
            raise ApiError(404, "no_person", "Nobody with that number is in this challenge.")
        return found

    @app.get("/api/organizer/challenges/{challenge_id}/answers.csv")
    @transaction
    def export(challenge_id: int, organizer: Organizer, conn: Conn):
        own_challenge(conn, organizer, challenge_id)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["participant", "nickname", "exercise", "quiz", "answer", "correct", "answered_at", "received_at"])
        for r in conn.execute(
                "SELECT p.id, p.nickname, s.exercise_id, s.phase, s.answer, s.correct, s.answered_at, s.received_at "
                "FROM submissions s JOIN participants p ON p.id = s.participant_id WHERE p.challenge_id = %s "
                "ORDER BY s.answered_at, s.id", (challenge_id,)):
            # A leading apostrophe stops spreadsheets from running a nickname as a formula.
            nickname = "'" + r["nickname"] if r["nickname"][0] in "=+-@" else r["nickname"]
            writer.writerow([r["id"], nickname, r["exercise_id"], r["phase"] or "", canonical(r["answer"]), r["correct"],
                             r["answered_at"].astimezone(timezone.utc).isoformat(),
                             r["received_at"].astimezone(timezone.utc).isoformat()])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="relay-{challenge_id}.csv"'})

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"], include_in_schema=False)
    def unknown(rest: str):
        raise ApiError(404, "not_found", "There is nothing at that address.")

    # --- the built web app --------------------------------------------------

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str):
        file = (dist / path).resolve()
        if path and file.is_file() and file.is_relative_to(dist.resolve()):
            hashed = path.startswith("assets/")
            return FileResponse(file, headers={
                "Cache-Control": "public, max-age=31536000, immutable" if hashed else "no-cache"})
        if path.startswith("assets/") or not (dist / "index.html").is_file():
            raise ApiError(404, "not_found", "Not found. Has the web app been built?")
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app
