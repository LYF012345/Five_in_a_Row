"""Hybrid Gomoku opponent. All points are zero-based (row, column)."""
import asyncio
import json
import logging
import os
from pathlib import Path
from time import monotonic

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
URL = os.getenv("DEEPSEEK_BASE_URL", "https://maas.whu.edu.cn/v1").rstrip("/")
MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
TIME_LIMIT = 4.5
log = logging.getLogger("uvicorn.error")
PROMPT = """15×15五子棋，你执白。坐标为[行,列]，从左上角[0,0]开始。
横竖斜连续至少五子胜。在 candidates 中选择最有利于进攻或防守的编号。
只返回 json 对象，例如 {"choice":1}，编号必须是整数，不要解释。"""


def windows():
    for r in range(15):
        for c in range(15):
            for dy, dx in ((1, 0), (0, 1), (1, 1), (1, -1)):
                if 0 <= r + 4*dy < 15 and 0 <= c + 4*dx < 15:
                    yield tuple((r+i*dy, c+i*dx) for i in range(5))


LINES = tuple(windows())


def rank(board):
    """Score all unblocked five-cell windows, including gaps and edge lines."""
    scores = {(r, c): 0 for r in range(15) for c in range(15) if not board[r][c]}
    wins, blocks = set(), set()
    for segment in LINES:
        stones = [board[r][c] for r, c in segment]
        black, white = stones.count(1), stones.count(-1)
        if (black and white) or not (black or white):
            continue
        for point, value in zip(segment, stones):
            if value:
                continue
            if white == 4:
                wins.add(point)
            elif black == 4:
                blocks.add(point)
            scores[point] += (0, 2, 25, 450, 0)[white] + (0, 2, 22, 400, 0)[black]

    def priority(point):
        r, c = point
        return (-scores[point], (r-7)**2+(c-7)**2, r, c)

    if wins or blocks:
        return [min(wins or blocks, key=priority)], "win" if wins else "block"

    nearby = [p for p in scores if any(
        board[y][x] for y in range(max(0,p[0]-2), min(15,p[0]+3))
        for x in range(max(0,p[1]-2), min(15,p[1]+3)))]
    points = sorted(nearby or scores, key=priority)[:12]
    return points, "only" if len(points) == 1 else None


async def choose(client, board, last, points, key):
    position = {
        name: [[r, c] for r in range(15) for c in range(15) if board[r][c] == stone]
        for name, stone in (("black", 1), ("white", -1))
    }
    position.update(last=last, candidates=dict(enumerate(points, 1)))
    payload = dict(model=MODEL, messages=[
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": json.dumps(position, separators=(',', ':'))},
    ], stream=False, max_tokens=1024, enable_thinking=False, thinking={"type": "disabled"},
        response_format={"type": "json_object"})
    res = await client.post(URL + "/chat/completions", json=payload,
                            headers={"Authorization": "Bearer " + key})
    res.raise_for_status()
    choice = res.json()["choices"][0]
    if choice["finish_reason"] != "stop":
        return None, "truncated"
    content = choice["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        return None, "empty"
    obj = json.loads(content)
    if not isinstance(obj, dict) or set(obj) != {"choice"}:
        return None, "format"
    number = obj["choice"]
    if type(number) is not int or not 1 <= number <= len(points):
        return None, "invalid_id"
    return points[number-1], None


async def decide(client, board, last):
    start = monotonic()
    points, reason = rank(board)
    key = os.getenv("DEEPSEEK_API_KEY")
    point = None
    if not reason and not key:
        reason = "no_key"
    if not reason:
        try:
            async with asyncio.timeout(TIME_LIMIT):
                point, reason = await choose(client, board, last, points, key)
        except (TimeoutError, httpx.TimeoutException):
            reason = "timeout"
        except httpx.HTTPStatusError as exc:
            reason = f"http_{exc.response.status_code}"
        except httpx.HTTPError:
            reason = "network"
        except (IndexError, KeyError, TypeError, ValueError):
            reason = "format"
    source = "deepseek" if point else "local"
    log.info("AI source=%s reason=%s candidates=%d elapsed=%.3fs",
             source, reason or "ok", len(points), monotonic()-start)
    return (* (point or points[0]), source, reason)
