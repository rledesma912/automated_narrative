.PHONY: api ui dev-all dev-up dev-down dev-rebuild dev-status dev-logs dev-db install test lint format clean help db db-clean list status export generate init export-yaml deploy deploy-check muneco-install respaldo respaldo-lista respaldo-estado respaldo-restaurar respaldo-instalar

# ── Variables y Configuración ─────────────────────────────────────────────────

API_HOST      ?= 127.0.0.1:8040
FRONTEND_DIR   = frontend
PORT          ?= 3040
DATABASE_URL   ?= sqlite+aiosqlite:///data/dev/stories.db

# Nota (Spec-325 §3.1): el entorno de desarrollo se configura vía `.env`
# (cargado por src/config.py). No existe `.env.dev`.

# Extraer puerto de API_HOST para uvicorn
API_PORT = $(shell echo $(API_HOST) | cut -d: -f2)
API_IP   = $(shell echo $(API_HOST) | cut -d: -f1)

help:
	@echo "NarrativeForge Commands (Ambiente de DESARROLLO):"
	@echo ""
	@echo "  Dev siempre levantado (Spec-540: contenedores narrative-dev, storymaker.test)"
	@echo "    make dev-up       Levanta dev (API :8040, UI :3040) y lo verifica"
	@echo "    make dev-status   Rama, commit, contenedores y salud de dev"
	@echo "    make dev-logs     Últimas líneas de api y ui de dev"
	@echo "    make dev-rebuild  Reconstruye las imágenes de dev (dependencias nuevas)"
	@echo "    make dev-down     Baja dev"
	@echo ""
	@echo "  Dev a mano en la terminal (mismos puertos: antes make dev-down)"
	@echo "    make api          Levanta el Core API con hot-reload"
	@echo "    make ui           Levanta el Frontend con hot-reload"
	@echo "    make dev          Levanta ambos componentes en paralelo"
	@echo "    make install      Instala dependencias Python (uv) y Node (npm)"
	@echo ""
	@echo "  Calidad"
	@echo "    make test         Ejecuta todos los tests con pytest"
	@echo "    make lint         Ejecuta Ruff (linter + format)"
	@echo ""
	@echo "  Base de datos (DESARROLLO)"
	@echo "    make dev-db       Recrea la DB de dev vacía con los catálogos y la verifica"
	@echo "                      (si tiene historias, pide ARGS=--yes; make db = alias)"
	@echo "    make db-clean     Limpia todos los registros de desarrollo"
	@echo ""
	@echo "  Producción (Spec-520: prod cambia solo con make deploy desde main)"
	@echo "    make deploy-check Valida sin tocar nada (main, limpio, al día, sin jobs)"
	@echo "    make deploy       Valida, backup de la DB, build de imágenes y verificación"
	@echo "    make respaldo     Copia de todo ahora (respaldo-lista, respaldo-estado)"
	@echo "    make respaldo-restaurar FECHA=AAAA-MM-DD   Vuelve el sitio a esa fecha"
	@echo ""
	@echo "  Historia (CLI)"
	@echo "    make list                      Lista todas las historias"
	@echo "    make generate ARG=<story_id>   Genera una historia"
	@echo "    make export    ARG=<story_id>  Exporta a YAML canónico"
	@echo "    make export-yaml ARG=<story_id> OUTPUT=<path> Exporta a YAML con path específico"
	@echo ""
	@echo "  Variables"
	@echo "    API_HOST   Host:puerto del Core API (default: 0.0.0.0:8010)"

# ── Dev siempre levantado (Spec-540) ──────────────────────────────────────────

dev-up:
	@scripts/bash/dev_env.sh up

dev-down:
	@scripts/bash/dev_env.sh down

dev-rebuild:
	@scripts/bash/dev_env.sh rebuild

dev-status:
	@scripts/bash/dev_env.sh status

dev-logs:
	@scripts/bash/dev_env.sh logs

dev-db:
	@scripts/bash/dev_env.sh db $(ARGS)

# ── Producción (Spec-520) ─────────────────────────────────────────────────────

deploy-check:
	@scripts/bash/deploy_prod.sh --check

deploy:
	@scripts/bash/deploy_prod.sh

# ── Dependencias ──────────────────────────────────────────────────────────────

install:
	uv sync
	cd $(FRONTEND_DIR) && npm install

# El muñeco 3D de la Calabaza (Spec-910): lo copia a una carpeta fija y dice cómo prenderlo
muneco-install:
	@scripts/bash/muneco_install.sh

# ── La copia para volver a una fecha (Spec-990) ───────────────────────────────

RESPALDO = python3 $(HOME)/.local/share/storymaker-respaldo/respaldo.py

respaldo-instalar:
	@scripts/bash/respaldo_install.sh

respaldo:
	@$(RESPALDO) hacer || [ $$? -eq 3 ]

respaldo-lista:
	@$(RESPALDO) lista

respaldo-estado:
	@$(RESPALDO) estado

respaldo-restaurar:
	@$(RESPALDO) restaurar $(FECHA) $(ARGS)

# ── Desarrollo ────────────────────────────────────────────────────────────────

api:
	@echo "🚀 Core API (DEV) → http://$(API_IP):$(API_PORT)"
	@echo "   Database: $(DATABASE_URL)"
	@mkdir -p data/dev
	@touch data/dev/stories.db
	uv run uvicorn src.main:app --reload --host $(API_IP) --port $(API_PORT)

ui:
	@echo "🚀 Frontend UI (DEV) → http://localhost:$(PORT)"
	cd $(FRONTEND_DIR) && CORE_API_URL=http://localhost:$(API_PORT) PORT=$(PORT) DATABASE_URL=$(DATABASE_URL) npm run build:css && npm run dev

dev:
	@echo "Levantando entorno de desarrollo completo..."
	@$(MAKE) -j 2 api ui

# ── Calidad ───────────────────────────────────────────────────────────────────

test:
	PYTHONPATH=. uv run pytest tests -v --cov=src

lint:
	uv run ruff check .
	uv run ruff format .

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null

# ── Base de datos ─────────────────────────────────────────────────────────────

db: dev-db

db-clean:
	@chmod +x scripts/bash/db_clean.sh && ./scripts/bash/db_clean.sh

init: db

# ── Historia (CLI) ────────────────────────────────────────────────────────────

list:
	@chmod +x scripts/bash/list_stories.sh && ./scripts/bash/list_stories.sh

status:
	@chmod +x scripts/status.sh && ./scripts/status.sh $(ARG)

export:
	@chmod +x scripts/bash/run_export.sh && ./scripts/bash/run_export.sh $(ARG)

export-yaml:
	@chmod +x scripts/bash/run_export.sh && ./scripts/bash/run_export.sh $(ARG) $(OUTPUT)

generate:
	@chmod +x scripts/generate_story.sh && ./scripts/generate_story.sh $(ARG)
