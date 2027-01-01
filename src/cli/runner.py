"""CLI Runner for NarrativeForge."""

import argparse
import sys
from pathlib import Path

from src.cli import commands, respaldo
from src.cli.exceptions import CLIError
from src.cli.logger import logger
from src.config import settings
from src.domain.exceptions import InvalidStoryInputError


def main() -> None:
    """Entry point for CLI."""
    parser = argparse.ArgumentParser(
        prog="narrative",
        description="NarrativeForge - CLI de generación de relatos de terror",
        epilog="Usa --help después de un comando para ver más detalles.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(settings.output_dir),
        help="Directorio de output",
    )
    parser.add_argument(
        "--provider",
        choices=["ollama", "gemini", "mock"],
        help="Proveedor de LLM a utilizar (sobrescribe .env)",
    )

    subparsers = parser.add_subparsers(dest="command", help="Comandos disponibles")

    generate_parser = subparsers.add_parser(
        "generate",
        help="Generar historia completa (plan + beats narrados)",
    )
    generate_parser.add_argument(
        "--story-id",
        help="ID de historia existente en DB (formato: nombre_timestamp)",
    )
    generate_parser.add_argument("--title", help="Título de la historia")
    generate_parser.add_argument("--protagonist", help="Protagonista")
    generate_parser.add_argument(
        "--relator",
        default="tercera_persona",
        choices=["primera_persona", "tercera_persona"],
        help="Tipo de relator",
    )
    generate_parser.add_argument("--escenarios", help="Escenario(s)")
    generate_parser.add_argument("--sinopsis", help="Sinopsis de la historia")
    generate_parser.add_argument(
        "--genero",
        help="Género de la historia (atmósfera). El YAML (--input) trae además el subgénero.",
    )
    generate_parser.add_argument(
        "--input",
        help="Archivo markdown de input (en input_stories/)",
    )
    generate_parser.add_argument(
        "--mock", action="store_true", help="Usar Mock LLM (solo para tests)"
    )
    generate_parser.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Genera debug_prompts_responses_YYYYMMDDHHМM.md con prompts y respuestas completas",
    )
    generate_parser.add_argument(
        "--output",
        type=Path,
        default=Path(settings.output_dir),
        help="Directorio de output",
    )

    export_yaml_parser = subparsers.add_parser(
        "export-yaml",
        help="Exportar una historia a YAML canónico (Spec-217). Round-trip con generate --input.",
    )
    export_yaml_parser.add_argument(
        "story_id",
        nargs="?",
        help="UUID de la historia a exportar (o --all)",
    )
    export_yaml_parser.add_argument(
        "--all",
        action="store_true",
        help="Exportar todas las historias (requiere --output-dir)",
    )
    export_yaml_parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directorio de salida para --all",
    )
    export_yaml_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path de salida (default: input_stories/<slug>.yaml)",
    )

    import_yaml_parser = subparsers.add_parser(
        "import-yaml",
        help="Crear historias como borrador desde YAML, sin generar (Spec-440).",
    )
    import_yaml_parser.add_argument("files", nargs="+", type=Path, help="Archivos YAML")
    import_yaml_parser.add_argument(
        "--descartar-subgenero-invalido",
        action="store_true",
        help="Si el subgénero no corresponde al género, importar sin subgénero (con aviso)",
    )

    # Spec-795: el tablero (lo usa Claude para publicar entregas y leer opiniones).
    tablero_parser = subparsers.add_parser("tablero", help="Tablero: publicar y leer opiniones")
    tablero_sub = tablero_parser.add_subparsers(dest="tablero_cmd", required=True)
    for nombre in ("publicar", "opiniones", "lista"):
        sp = tablero_sub.add_parser(nombre)
        sp.add_argument("--env", choices=["dev", "prod"], default="dev")
        if nombre == "publicar":
            sp.add_argument("carpeta", type=Path)
            sp.add_argument("--reemplazar", action="store_true")
        if nombre == "opiniones":
            sp.add_argument("--entrega")
            sp.add_argument("--desde", help="AAAA-MM-DD")

    respaldo.sumar(subparsers)  # Spec-990

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    try:
        if args.command == "generate":
            if args.story_id:
                commands.generate_from_db(
                    story_id=args.story_id,
                    use_mock=args.mock,
                    output_dir=args.output,
                    provider=args.provider,
                    debug=args.debug,
                )
            elif args.input:
                commands.generate(
                    title="",
                    protagonista="",
                    relator="",
                    escenarios="",
                    sinopsis="",
                    genero="",
                    use_mock=args.mock,
                    output_dir=args.output,
                    provider=args.provider,
                    input_file=args.input,
                    debug=args.debug,
                )
            else:
                # Validación de campos obligatorios para nueva historia SIN --input
                campos_faltantes = []
                if not args.title:
                    campos_faltantes.append("--title")
                if not args.protagonist:
                    campos_faltantes.append("--protagonist")
                if not args.escenarios:
                    campos_faltantes.append("--escenarios")
                if not args.sinopsis:
                    campos_faltantes.append("--sinopsis")
                if not args.genero:
                    campos_faltantes.append("--genero")

                if campos_faltantes:
                    print(
                        f"Error: Faltan argumentos obligatorios: {', '.join(campos_faltantes)}",
                        file=sys.stderr,
                    )
                    print(
                        "Usa --help para ver todos los parámetros o provee --story-id.",
                        file=sys.stderr,
                    )
                    sys.exit(1)

                commands.generate(
                    title=args.title,
                    protagonista=args.protagonist,
                    relator=args.relator or "tercera_persona",
                    escenarios=args.escenarios,
                    sinopsis=args.sinopsis,
                    genero=args.genero,
                    use_mock=args.mock,
                    output_dir=args.output,
                    provider=args.provider,
                    input_file=args.input,
                    debug=args.debug,
                )
        elif args.command == "export-yaml":
            if args.all:
                if args.output_dir is None:
                    export_yaml_parser.error("--all requiere --output-dir")
                commands.export_all_yaml(args.output_dir)
            elif args.story_id:
                commands.export_yaml(story_id=args.story_id, output=args.output)
            else:
                export_yaml_parser.error("indicá un story_id o --all")
        elif args.command == "import-yaml":
            commands.import_yaml(args.files, args.descartar_subgenero_invalido)
        elif args.command == "respaldo":
            sys.exit(respaldo.correr(args))
        elif args.command == "tablero":
            from src.cli import tablero

            if args.tablero_cmd == "publicar":
                print(tablero.cmd_publicar(args.carpeta, args.env, args.reemplazar))
            elif args.tablero_cmd == "lista":
                print(tablero.cmd_lista(args.env))
            else:
                print(tablero.cmd_opiniones(args.env, args.entrega, args.desde))
    except CLIError as e:
        logger.error(f"[CLI] {e.message}")
        print(f"Error: {e.message}", file=sys.stderr)
        sys.exit(e.exit_code)
    except InvalidStoryInputError as e:
        logger.error(f"[CLI] {e.message}")
        print(f"Error de validación: {e.message}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        logger.error(f"[ERROR_INESPERADO] {str(e)}")
        print(f"Error inesperado: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
