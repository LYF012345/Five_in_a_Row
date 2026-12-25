import asyncio
import unittest
from unittest.mock import patch

import httpx

from backend.main import app, line
from backend import ai
import json
import os


class GameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        app.state.client = None
        key = patch.dict(os.environ, DEEPSEEK_API_KEY="test")
        key.start()
        self.addCleanup(key.stop)

    async def start(self, mode):
        self.path = "/games/" + (await self.client.post("/games", json={"mode":mode})).json()["id"]

    async def post(self, action, version, status=200, **fields):
        response = await self.client.post(self.path + "/" + action, json=dict(version=version, **fields))
        self.assertEqual(response.status_code, status)
        return response.json()

    async def test_lines(self):
        for dr, dc in [(0,1),(1,0),(1,1),(1,-1)]:
            b = [[0]*15 for _ in range(15)]
            for i in range(-2,4):
                b[7+i*dr][7+i*dc] = -1
            self.assertEqual(len(line(b,7,7)),6)

    async def test_pvp(self):
        await self.start("pvp")
        await self.post("moves",0,422,row=True,col=2)
        await self.post("moves",0,422,row=-1,col=2)
        for i in range(9):
            g = await self.post("moves",i,row=i%2,col=i//2)
        self.assertEqual(g["status"],"black_won")
        await self.post("undo",9,409,requester=-1)
        await self.post("moves",9,409,row=2,col=4)
        g = await self.post("undo",9,requester=1)
        self.assertEqual(g["next_stone"],1)
        self.assertFalse(g["winning_line"])
        await self.post("undo",10,409,requester=-1)
        await self.post("moves",10,422,row=0,col=0)

    async def test_round(self):
        await self.start("pve")
        await self.post("moves",0,row=7,col=7)
        with patch("backend.ai.choose",return_value=((7,8),None)):
            await self.post("ai-move",1)
        g = await self.post("undo",2,requester=1)
        self.assertEqual((g["version"],g["history"]),(3,[]))

    async def test_late_reply(self):
        await self.start("pve")
        await self.post("moves",0,row=7,col=7)
        entered, release = asyncio.Event(), asyncio.Event()
        async def wait(*args):
            entered.set()
            await release.wait()
            return (7,8),None
        with patch("backend.ai.choose",wait):
            task = asyncio.create_task(self.post("ai-move",1,409))
            await asyncio.wait_for(entered.wait(),2)
            await self.post("ai-move",1,409)
            await self.post("undo",1,requester=1)
            await self.post("moves",2,row=6,col=6)
            release.set()
            await task
        g = (await self.client.get(self.path)).json()
        self.assertEqual(g["version"],3)
        self.assertEqual(g["board"][7][8],0)

    async def test_ai_win(self):
        await self.start("pve")
        for i in range(5):
            await self.post("moves",2*i,row=3,col=2*i)
            with patch("backend.ai.choose",return_value=((5,i),None)):
                g = await self.post("ai-move",2*i+1)
        self.assertEqual(g["status"],"white_won")
        await self.post("undo",10,409,requester=1)

    async def test_timeout(self):
        await self.start("pve")
        await self.post("moves",0,row=7,col=7)
        with patch("backend.ai.choose",side_effect=TimeoutError):
            g = await self.post("ai-move",1)
        self.assertEqual(g["last_move"]["reason"],"timeout")
        await self.post("undo",2,requester=1)

    async def test_local_tactics(self):
        board = [[0]*15 for _ in range(15)]
        board[0][0:5] = [1,1,0,1,1]
        with patch("backend.ai.choose") as model:
            self.assertEqual(await ai.decide(None, board, [0,4]), (0,2,"local","block"))
            for i in range(4):
                board[14-i][i] = -1
            self.assertEqual(await ai.decide(None, board, [0,4]), (10,4,"local","win"))
            model.assert_not_called()

    async def test_gateway(self):
        board = [[0]*15 for _ in range(15)]
        board[7][7] = 1
        points, _ = ai.rank(board)
        self.assertEqual(len(set(points)),12)
        self.assertNotIn((7,7),points)
        def mock(req):
            pos = json.loads(json.loads(req.content)["messages"][1]["content"])
            self.assertEqual(pos["black"],[[7,7]])
            self.assertEqual(pos["candidates"]["2"],list(points[1]))
            if status == 0:
                raise httpx.ConnectError("offline")
            return httpx.Response(status,json={"choices":[{
                "finish_reason": finish, "message":{"content":content}}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
            for content,finish,status,reason in [
                ('{"choice":2}',"stop",200,None),
                ('{"choice":0}',"stop",200,"invalid_id"),
                ('{"choice":13}',"stop",200,"invalid_id"),
                ('{"choice":true}',"stop",200,"invalid_id"),
                ('{"row":7,"col":7}',"stop",200,"format"),
                ('',"length",200,"truncated"),
                (' ',"stop",200,"empty"),
                ('oops',"stop",200,"format"),
                ('',"stop",429,"http_429"),
                ('',"stop",0,"network")]:
                with self.subTest(reason=reason):
                    result = await ai.decide(client,board,[7,7])
                    if reason:
                        self.assertEqual(result,(*points[0],"local",reason))
                    else:
                        self.assertEqual(result,(*points[1],"deepseek",None))

    async def test_time_budget(self):
        async def hang(*args):
            await asyncio.sleep(30)
        board = [[0]*15 for _ in range(15)]
        board[0][0] = 1
        with patch("backend.ai.choose",hang), patch("backend.ai.TIME_LIMIT",.02):
            result = await asyncio.wait_for(ai.decide(None,board,[0,0]),1)
        self.assertEqual(result[2:],("local","timeout"))

    async def test_offline(self):
        with patch.dict(os.environ, DEEPSEEK_API_KEY=""):
            await self.start("pve")
            g = (await self.client.get(self.path)).json()
            for i in range(5):
                col = g["board"][0].index(0)
                g = await self.post("moves",2*i,row=0,col=col)
                if not g["next_stone"]:
                    break
                g = await self.post("ai-move",2*i+1)
                self.assertEqual(g["last_move"]["source"],"local")
                if not g["next_stone"]:
                    break
