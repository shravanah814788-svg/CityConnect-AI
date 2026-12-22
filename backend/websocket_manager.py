from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any
from fastapi import WebSocket


class ConnectionManager:
    """Room-scoped WebSocket connection manager for opt-in real-time mobility & emergency events."""

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self._ws_rooms: dict[WebSocket, set[str]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, rooms: list[str]) -> None:
        await websocket.accept()
        async with self._lock:
            for room in rooms:
                self._rooms[room].add(websocket)
                self._ws_rooms[websocket].add(room)

    async def join_room(self, websocket: WebSocket, room: str) -> None:
        async with self._lock:
            self._rooms[room].add(websocket)
            self._ws_rooms[websocket].add(room)

    async def leave_room(self, websocket: WebSocket, room: str) -> None:
        async with self._lock:
            self._rooms[room].discard(websocket)
            if not self._rooms[room]:
                self._rooms.pop(room, None)
            self._ws_rooms[websocket].discard(room)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            rooms = list(self._ws_rooms.pop(websocket, set()))
            for room in rooms:
                self._rooms[room].discard(websocket)
                if not self._rooms[room]:
                    self._rooms.pop(room, None)

    async def broadcast_room(self, room: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._rooms.get(room, set()))
        if not targets:
            return
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(ws)

    async def broadcast_rooms(self, rooms: list[str], payload: dict[str, Any]) -> None:
        seen: set[WebSocket] = set()
        async with self._lock:
            for room in rooms:
                for ws in self._rooms.get(room, set()):
                    seen.add(ws)
        dead: list[WebSocket] = []
        for ws in seen:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(ws)

    def active_counts(self) -> dict[str, int]:
        return {room: len(sockets) for room, sockets in self._rooms.items()}


ws_manager = ConnectionManager()
