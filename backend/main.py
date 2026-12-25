from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictInt

from . import ai


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient() as client:
        app.state.client = client
        yield


app = FastAPI(lifespan=lifespan)
games = {}
pending = set()


class NewGame(BaseModel):
    mode: Literal["pvp", "pve"]


class Version(BaseModel):
    version: StrictInt


class Move(Version):
    row: StrictInt
    col: StrictInt


class Undo(Version):
    requester: StrictInt


def line(board, r, c):
    for dy, dx in ((1, 0), (0, 1), (1, 1), (1, -1)):
        points = [[r, c]]
        for sign in (-1, 1):
            y, x = r + dy * sign, c + dx * sign
            while 0 <= y < 15 and 0 <= x < 15 and board[y][x] == board[r][c]:
                points.insert(0 if sign < 0 else len(points), [y, x])
                y, x = y + dy * sign, x + dx * sign
        if len(points) >= 5:
            return points
    return []


def place(g, r, c, source, reason=None):
    if not (0 <= r < 15 and 0 <= c < 15) or g["board"][r][c]:
        raise HTTPException(422, "这里不能落子")
    stone = g["next_stone"]
    g["board"][r][c] = stone
    m = dict(row=r, col=c, stone=stone, source=source)
    if reason:
        m["reason"] = reason
    g["history"].append(m)
    win = line(g["board"], r, c)
    pve = g["mode"] == "pve"
    status = "ai_pending" if pve and stone == 1 else "human_turn"
    if win:
        status = "black_won" if stone == 1 else "white_won"
    elif len(g["history"]) == 225:
        status = "draw"
    undo = (None if status == "white_won" else 1) if pve else stone
    g.update(version=g["version"] + 1, last_move=m, status=status, winning_line=win,
             next_stone=-stone if status in ("human_turn", "ai_pending") else None,
             undo_for=undo)
    return g


@app.post("/games")
async def create(body: NewGame):
    gid = uuid4().hex
    games[gid] = dict(id=gid, mode=body.mode, board=[[0]*15 for _ in range(15)],
                      history=[], version=0, next_stone=1, undo_for=None,
                      status="human_turn", last_move=None, winning_line=[])
    return games[gid]


def get_game(gid, version=None):
    if gid not in games:
        raise HTTPException(404, "对局不存在")
    g = games[gid]
    if version is not None and version != g["version"]:
        raise HTTPException(409, "棋局已更新")
    return g


@app.get("/games/{gid}")
async def read(gid: str):
    return get_game(gid)


@app.post("/games/{gid}/moves")
async def play(gid: str, body: Move):
    g = get_game(gid, body.version)
    if g["status"] != "human_turn":
        raise HTTPException(409, "当前无法落子")
    return place(g, body.row, body.col, "human")


@app.post("/games/{gid}/undo")
async def undo(gid: str, body: Undo):
    g = get_game(gid, body.version)
    if body.requester != g["undo_for"]:
        raise HTTPException(409, "此时无法悔棋")
    history = g["history"]
    while history:
        m = history.pop()
        g["board"][m["row"]][m["col"]] = 0
        if m["stone"] == body.requester:
            break
    g.update(last_move=history[-1] if history else None, next_stone=body.requester,
             version=g["version"] + 1, status="human_turn", winning_line=[], undo_for=None)
    return g


@app.post("/games/{gid}/ai-move")
async def respond(gid: str, body: Version):
    # Single event loop: all state mutations run without await. Recheck after I/O.
    g = get_game(gid, body.version)
    token = (gid, body.version)
    if g["status"] != "ai_pending" or token in pending:
        raise HTTPException(409, "AI 回合已处理或正在计算")
    pending.add(token)
    try:
        last = g["last_move"]
        decision = await ai.decide(app.state.client, [row[:] for row in g["board"]],
                                   [last["row"], last["col"]])
        return place(get_game(gid, body.version), *decision)
    finally:
        pending.discard(token)


dist = Path(__file__).resolve().parents[1] / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
