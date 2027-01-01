"""Package for repositories."""

from src.infrastructure.database.repositories.beat_repository import SQLBeatRepository
from src.infrastructure.database.repositories.generated_narrative_repository import (
    SQLGeneratedNarrativeRepository,
)
from src.infrastructure.database.repositories.genre_repository import SQLGenreRepository
from src.infrastructure.database.repositories.idea_repository import SQLIdeaRepository
from src.infrastructure.database.repositories.job_repository import SQLJobRepository
from src.infrastructure.database.repositories.llm_call_repository import SQLLLMCallRepository
from src.infrastructure.database.repositories.story_repository import SQLStoryRepository
from src.infrastructure.database.repositories.tablero_repository import SQLTableroRepository
from src.infrastructure.database.repositories.thumbnail_repository import SQLThumbnailRepository
from src.infrastructure.database.repositories.video_script_repository import (
    SQLVideoScriptRepository,
)

__all__ = [
    "SQLStoryRepository",
    "SQLBeatRepository",
    "SQLGeneratedNarrativeRepository",
    "SQLIdeaRepository",
    "SQLJobRepository",
    "SQLLLMCallRepository",
    "SQLGenreRepository",
    "SQLVideoScriptRepository",
    "SQLThumbnailRepository",
    "SQLTableroRepository",
]
