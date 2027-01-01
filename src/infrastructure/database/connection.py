"""Database connection."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import aiosqlite

from src.config import settings
from src.infrastructure.database.seeds.entity_natures import genre_nature_rows, nature_rows
from src.infrastructure.database.seeds.genre_catalog import genre_rows, subgenre_rows


async def get_connection() -> aiosqlite.Connection:
    """Get database connection.

    Convención SQLAlchemy para SQLite:
      - `sqlite+aiosqlite:///foo.db`   → relativo `foo.db`
      - `sqlite+aiosqlite:////abs.db`  → absoluto `/abs.db`
    """
    raw = settings.database_url
    if raw.startswith("sqlite+aiosqlite:////"):
        db_url = "/" + raw[len("sqlite+aiosqlite:////") :]
    elif raw.startswith("sqlite+aiosqlite:///"):
        db_url = raw[len("sqlite+aiosqlite:///") :]
    elif raw.startswith("sqlite+aiosqlite://"):
        db_url = raw[len("sqlite+aiosqlite://") :]
    else:
        db_url = raw
    conn = await aiosqlite.connect(db_url, timeout=30.0)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON")
    await conn.execute("PRAGMA journal_mode = WAL")
    return conn


@asynccontextmanager
async def connection() -> AsyncIterator[aiosqlite.Connection]:
    """Conexión que se cierra siempre, también ante una excepción.

    Una conexión aiosqlite sin cerrar deja vivo su hilo y puede colgar el proceso
    (p. ej. `export-yaml` sobre un esquema viejo).
    """
    conn = await get_connection()
    try:
        yield conn
    finally:
        await conn.close()


async def init_db() -> None:
    """Initialize database tables."""
    conn = await get_connection()

    # Spec-440 §2: catálogo de géneros. La PK compuesta permite `otro` en cada género.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS genre (
            id TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            order_index INTEGER NOT NULL
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS subgenre (
            genre_id TEXT NOT NULL,
            id TEXT NOT NULL,
            label TEXT NOT NULL,
            order_index INTEGER NOT NULL,
            PRIMARY KEY (genre_id, id),
            FOREIGN KEY (genre_id) REFERENCES genre(id) ON DELETE RESTRICT
        )
    """)
    await conn.executemany(
        "INSERT OR IGNORE INTO genre (id, label, order_index) VALUES (?, ?, ?)", genre_rows()
    )
    await conn.executemany(
        "INSERT OR IGNORE INTO subgenre (genre_id, id, label, order_index) VALUES (?, ?, ?, ?)",
        subgenre_rows(),
    )

    # Spec-450 §1: naturalezas de entidad. El seed manda (upsert); el mapeo solo agrega.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS entity_nature (
            id TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            order_index INTEGER NOT NULL
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS genre_entity_nature (
            genre_id TEXT NOT NULL,
            nature_id TEXT NOT NULL,
            PRIMARY KEY (genre_id, nature_id),
            FOREIGN KEY (genre_id) REFERENCES genre(id),
            FOREIGN KEY (nature_id) REFERENCES entity_nature(id)
        )
    """)
    await conn.executemany(
        "INSERT INTO entity_nature (id, label, order_index) VALUES (?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET label = excluded.label, order_index = excluded.order_index",
        nature_rows(),
    )
    await conn.executemany(
        "INSERT OR IGNORE INTO genre_entity_nature (genre_id, nature_id) VALUES (?, ?)",
        genre_nature_rows(),
    )

    await conn.execute(_STORY_TABLE.format(name="IF NOT EXISTS story"))

    # Spec-450 §1: entidades (máx. 3 por historia; order_index 0 = principal).
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS entity (
            id TEXT PRIMARY KEY,
            story_id TEXT NOT NULL,
            order_index INTEGER NOT NULL,
            name TEXT,
            nature_id TEXT NOT NULL,
            description TEXT DEFAULT '',
            manifestations TEXT DEFAULT '',
            limits TEXT DEFAULT '',
            reveal_level TEXT NOT NULL DEFAULT 'insinuada',
            UNIQUE (story_id, order_index),
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            FOREIGN KEY (nature_id) REFERENCES entity_nature(id)
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS character (
            id TEXT PRIMARY KEY,
            story_id TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT,
            kind TEXT NOT NULL DEFAULT 'persona',
            relation TEXT DEFAULT '',
            order_index INTEGER NOT NULL,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS rule (
            id TEXT PRIMARY KEY,
            story_id TEXT NOT NULL,
            content TEXT NOT NULL,
            applies_to_beat INTEGER,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            CHECK (applies_to_beat IS NULL OR applies_to_beat >= 1)
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS macro_beat (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            story_id TEXT NOT NULL,
            number INTEGER NOT NULL,
            generated_act TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            stale INTEGER NOT NULL DEFAULT 0,
            system_prompt TEXT,
            user_prompt TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            UNIQUE(story_id, number)
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS scenario (
            id TEXT PRIMARY KEY,
            story_id TEXT NOT NULL,
            order_index INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS narrative_journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            story_id TEXT NOT NULL,
            beat_number INTEGER NOT NULL,
            last_events TEXT DEFAULT '',
            physical_emotional_state TEXT DEFAULT '',
            used_motifs TEXT DEFAULT '[]',
            body_state TEXT DEFAULT '',
            narrator_traits TEXT DEFAULT '[]',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            UNIQUE(story_id, beat_number)
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS generated_narrative (
            id TEXT PRIMARY KEY,
            story_template_id TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT DEFAULT 'completed',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            -- Spec-750: el largo con que se escribió (NULL en las viejas: se deduce)
            structure TEXT,
            FOREIGN KEY (story_template_id) REFERENCES story(id) ON DELETE CASCADE
        )
    """)
    # Spec-750: las bases de antes no tienen la columna (ALTER sin reconstruir).
    if "structure" not in await _columns(conn, "generated_narrative"):
        await conn.execute("ALTER TABLE generated_narrative ADD COLUMN structure TEXT")

    # Spec-530: taller del asistente. Una fila por criterio y nivel, con la pregunta
    # vigente, la respuesta y las preguntas de rondas anteriores (`asked`).
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS story_workshop (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            story_id TEXT NOT NULL,
            level TEXT NOT NULL DEFAULT 'direccion',
            criterion TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'falta',
            question TEXT DEFAULT '',
            options TEXT DEFAULT '[]',
            answer TEXT DEFAULT '',
            round INTEGER NOT NULL DEFAULT 1,
            question_round INTEGER NOT NULL DEFAULT 0,
            asked TEXT DEFAULT '[]',
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            UNIQUE (story_id, level, criterion)
        )
    """)
    # Spec-530: escaleta (entrada de cada acto; `macro_beat` es la salida generada).
    # Escenario y personajes en escena van por nombre: se reescriben con ids nuevos.
    # Spec-710: `event_places` (el lugar de cada hecho) reemplaza a `needs_review`.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS act_outline (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            story_id TEXT NOT NULL,
            number INTEGER NOT NULL CHECK (number BETWEEN 1 AND 5),
            goal TEXT DEFAULT '',
            events TEXT DEFAULT '[]',
            change_from TEXT DEFAULT '',
            change_to TEXT DEFAULT '',
            scenario TEXT DEFAULT '',
            on_stage TEXT DEFAULT '[]',
            held_back TEXT DEFAULT '',
            seeds TEXT DEFAULT '[]',
            payoffs TEXT DEFAULT '[]',
            decisions TEXT DEFAULT '[]',
            warnings TEXT DEFAULT '[]',
            event_places TEXT DEFAULT '[]',
            draft INTEGER NOT NULL DEFAULT 0,
            synopsis TEXT DEFAULT '',
            bridge TEXT DEFAULT '',
            reveal_act INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            UNIQUE (story_id, number)
        )
    """)

    # Spec-460: jobs de generación asíncrona.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS generation_job (
            id TEXT PRIMARY KEY,
            story_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            stage TEXT,
            beat INTEGER,
            total_beats INTEGER,
            params TEXT DEFAULT '{}',
            error TEXT,
            narrative_id TEXT,
            created_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE
        )
    """)
    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_generation_job_story_status
        ON generation_job(story_id, status)
    """)
    # Un solo job activo por historia: la idempotencia también la garantiza la DB.
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_generation_job_active_story
        ON generation_job(story_id) WHERE status IN ('queued', 'running')
    """)

    # Spec-790: la miniatura de cada historia (lo que cargó Yael, las piezas y las tandas), en
    # JSON. Tabla nueva: aparece sola al arrancar. Los archivos viven en `miniaturas/<story_id>/`.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS thumbnail (
            story_id TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE
        )
    """)

    # Spec-795: las opiniones del tablero. Las entregas viven en disco (`tablero/`), por eso no
    # hay FK. Tabla nueva: aparece sola al arrancar.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS tablero_opinion (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entrega TEXT NOT NULL,
            archivo TEXT NOT NULL,
            tipo TEXT NOT NULL CHECK (tipo IN ('me_gusta', 'no_va', 'nota')),
            texto TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            navegador TEXT NOT NULL DEFAULT ''
        )
    """)
    # Spec-795 D6: un voto por navegador. La tabla de antes no tiene la columna (ALTER sin
    # reconstruir; las opiniones viejas quedan con '' y no son de nadie).
    if "navegador" not in await _columns(conn, "tablero_opinion"):
        await conn.execute(
            "ALTER TABLE tablero_opinion ADD COLUMN navegador TEXT NOT NULL DEFAULT ''"
        )
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_tablero_opinion_entrega ON tablero_opinion(entrega)"
    )
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_tablero_voto
        ON tablero_opinion(entrega, archivo, navegador)
        WHERE tipo IN ('me_gusta', 'no_va') AND navegador != ''
    """)

    # Spec-980: «Ideas», el anotador de las autoras. Si se elimina la historia que salió de
    # una idea, la idea vuelve a la lista. Tabla nueva: aparece sola al arrancar.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS idea (
            id TEXT PRIMARY KEY,
            texto TEXT NOT NULL,
            respuestas TEXT NOT NULL DEFAULT '{}',
            sinopsis TEXT NOT NULL DEFAULT '',
            nivel TEXT NOT NULL DEFAULT 'verde' CHECK (nivel IN ('ya', 'algo', 'verde')),
            orden INTEGER NOT NULL DEFAULT 0,
            story_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE SET NULL
        )
    """)

    # Spec-740 Parte B: cada llamada a la IA de un job, con quién respondió de verdad. Tabla
    # nueva: aparece sola al arrancar (sin ALTER). Se borra con la historia o el relato.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS llm_call (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            story_id TEXT NOT NULL,
            job_id TEXT NOT NULL,
            narrative_id TEXT,
            profile TEXT,
            role TEXT,
            act INTEGER,
            provider TEXT,
            model TEXT,
            via TEXT,
            fallback_attempts INTEGER NOT NULL DEFAULT 0,
            fallback_trail TEXT,
            respaldo INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER,
            output_tokens INTEGER,
            elapsed_s REAL,
            created_at TEXT,
            FOREIGN KEY (story_id) REFERENCES story(id) ON DELETE CASCADE,
            FOREIGN KEY (narrative_id) REFERENCES generated_narrative(id) ON DELETE CASCADE
        )
    """)
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_llm_call_narrative ON llm_call(narrative_id)"
    )
    await conn.execute("CREATE INDEX IF NOT EXISTS idx_llm_call_job ON llm_call(job_id)")

    # Spec-610: el paquete para el video, uno por variante del relato.
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS video_script (
            id TEXT PRIMARY KEY,
            narrative_id TEXT NOT NULL UNIQUE,
            data TEXT NOT NULL,
            parrafos_por_acto TEXT NOT NULL,
            narrative_hash TEXT NOT NULL,
            seed INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (narrative_id) REFERENCES generated_narrative(id) ON DELETE CASCADE
        )
    """)

    await conn.commit()
    await _story_with_three_lengths(conn)
    await conn.close()


# genero/subgenero vacíos se guardan NULL: la FK compuesta no se verifica con un NULL.
_STORY_TABLE = """
    CREATE TABLE {name} (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        protagonista TEXT,
        relator TEXT,
        sinopsis TEXT,
        genero TEXT,
        subgenero TEXT,
        narrator_config TEXT,
        direction TEXT,
        -- Spec-650/750: estructura del relato (llm_beats_definition.yaml → estructuras)
        structure TEXT NOT NULL DEFAULT 'medio' CHECK (structure IN ('corto', 'medio', 'largo')),
        status TEXT DEFAULT 'pending',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (genero) REFERENCES genre(id),
        FOREIGN KEY (genero, subgenero) REFERENCES subgenre(genre_id, id)
    )
"""


async def _columns(conn: aiosqlite.Connection, table: str) -> set[str]:
    return {r[1] for r in await (await conn.execute(f"PRAGMA table_info({table})")).fetchall()}


_OLD_STRUCTURE_CHECK = "CHECK (structure IN ('largo', 'corto'))"


async def _story_with_three_lengths(conn: aiosqlite.Connection) -> None:
    """Spec-750 S1: `story` con el CHECK de dos largos pasa a tres; `largo` (5 actos) → `medio`.

    SQLite no cambia un CHECK con ALTER: se reconstruye la tabla con su procedimiento
    (https://sqlite.org/lang_altertable.html#otheralter). Las FK se apagan **antes** de la
    transacción (adentro no tiene efecto): con ellas prendidas, `DROP TABLE story` borraría
    en cascada todas las tablas hijas. Idempotente: con el CHECK nuevo no hace nada.
    """
    row = await (
        await conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'story'")
    ).fetchone()
    if row is None or _OLD_STRUCTURE_CHECK not in row[0]:
        return
    await conn.execute("PRAGMA foreign_keys = OFF")
    try:
        await conn.execute("BEGIN")
        await conn.execute(_STORY_TABLE.format(name="story_new"))
        cols = [r[1] for r in await (await conn.execute("PRAGMA table_info(story)")).fetchall()]
        listed = ", ".join(cols)
        picked = ", ".join(
            "CASE structure WHEN 'largo' THEN 'medio' ELSE structure END" if c == "structure" else c
            for c in cols
        )
        await conn.execute(f"INSERT INTO story_new ({listed}) SELECT {picked} FROM story")
        await conn.execute("DROP TABLE story")
        await conn.execute("ALTER TABLE story_new RENAME TO story")
        # El estimador de tiempos (Spec-510) separa por largo: los jobs viejos son de la Media.
        await conn.execute(
            "UPDATE generation_job SET params = json_set(params, '$.structure', 'medio') "
            "WHERE json_valid(params) AND json_extract(params, '$.structure') = 'largo'"
        )
        broken = await (await conn.execute("PRAGMA foreign_key_check")).fetchall()
        if broken:
            raise RuntimeError(f"Spec-750: la reconstrucción de story rompe FK: {broken[:5]}")
        await conn.commit()
    except BaseException:
        await conn.rollback()
        raise
    finally:
        await conn.execute("PRAGMA foreign_keys = ON")
