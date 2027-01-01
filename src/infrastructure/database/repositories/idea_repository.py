"""SQL repository de «Ideas» (Spec-980): una sola lista, sin dueño; vale el último cambio."""

from __future__ import annotations

import json
from datetime import datetime
from uuid import uuid4

from src.domain.idea import NIVEL_NUEVA, Idea, Nivel
from src.infrastructure.database.connection import connection
from src.utils.timezone import now_argentina

_SELECT = """SELECT idea.*, story.title AS story_title
    FROM idea LEFT JOIN story ON story.id = idea.story_id"""


def _idea(row) -> Idea:
    return Idea(
        id=row["id"],
        texto=row["texto"],
        respuestas=json.loads(row["respuestas"]),
        sinopsis=row["sinopsis"],
        nivel=row["nivel"],
        orden=row["orden"],
        story_id=row["story_id"],
        story_title=row["story_title"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


class SQLIdeaRepository:
    async def todas(self) -> list[Idea]:
        async with connection() as conn:
            cursor = await conn.execute(f"{_SELECT} ORDER BY idea.orden, idea.created_at DESC")
            return [_idea(r) for r in await cursor.fetchall()]

    async def una(self, idea_id: str) -> Idea | None:
        async with connection() as conn:
            cursor = await conn.execute(f"{_SELECT} WHERE idea.id = ?", (idea_id,))
            row = await cursor.fetchone()
        return _idea(row) if row else None

    async def agregar(self, texto: str) -> Idea:
        """La nueva entra primera en «Está verde»."""
        idea_id, ahora = str(uuid4()), now_argentina().isoformat()
        async with connection() as conn:
            await conn.execute(
                """INSERT INTO idea (id, texto, nivel, orden, created_at, updated_at)
                VALUES (?, ?, ?,
                    (SELECT COALESCE(MIN(orden), 1) - 1 FROM idea WHERE nivel = ?), ?, ?)""",
                (idea_id, texto, NIVEL_NUEVA, NIVEL_NUEVA, ahora, ahora),
            )
            await conn.commit()
        creada = await self.una(idea_id)
        assert creada is not None
        return creada

    async def cambiar(
        self,
        idea_id: str,
        texto: str | None = None,
        respuestas: dict[str, str] | None = None,
        sinopsis: str | None = None,
    ) -> None:
        """Guarda solo lo que llega; de las respuestas, solo las preguntas que vienen."""
        async with connection() as conn:
            await conn.execute("BEGIN IMMEDIATE")
            cursor = await conn.execute("SELECT respuestas FROM idea WHERE id = ?", (idea_id,))
            row = await cursor.fetchone()
            if row is None:
                await conn.rollback()
                return
            juntas = {**json.loads(row["respuestas"]), **(respuestas or {})}
            await conn.execute(
                """UPDATE idea SET texto = COALESCE(?, texto), respuestas = ?,
                sinopsis = COALESCE(?, sinopsis), updated_at = ? WHERE id = ?""",
                (
                    texto,
                    json.dumps({k: v for k, v in juntas.items() if v}, ensure_ascii=False),
                    sinopsis,
                    now_argentina().isoformat(),
                    idea_id,
                ),
            )
            await conn.commit()

    async def mover(self, idea_id: str, nivel: Nivel, posicion: int) -> None:
        """La pone en ese lugar de la columna y renumera la columna.

        `posicion` cuenta solo las que se ven: las que ya son relatos no ocupan lugar.
        """
        async with connection() as conn:
            await conn.execute("BEGIN IMMEDIATE")
            cursor = await conn.execute(
                """SELECT id FROM idea WHERE nivel = ? AND story_id IS NULL AND id != ?
                ORDER BY orden, created_at DESC""",
                (nivel, idea_id),
            )
            ids = [r["id"] for r in await cursor.fetchall()]
            ids.insert(max(0, min(posicion, len(ids))), idea_id)
            await conn.executemany(
                "UPDATE idea SET nivel = ?, orden = ? WHERE id = ?",
                [(nivel, orden, i) for orden, i in enumerate(ids)],
            )
            await conn.commit()

    async def enlazar(self, idea_id: str, story_id: str | None) -> None:
        async with connection() as conn:
            await conn.execute(
                "UPDATE idea SET story_id = ?, updated_at = ? WHERE id = ?",
                (story_id, now_argentina().isoformat(), idea_id),
            )
            await conn.commit()

    async def borrar(self, idea_id: str) -> bool:
        async with connection() as conn:
            cursor = await conn.execute("DELETE FROM idea WHERE id = ?", (idea_id,))
            await conn.commit()
        return cursor.rowcount > 0
