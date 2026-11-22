import argparse
from pathlib import Path

from clang_ast import (
    parse_cpp,
    find_function,
    print_tree,
)

from cfg import build_cfg
from basic_blocks import merge_basic_blocks
from dot import draw_graph


def main():
    parser = argparse.ArgumentParser(description="Анализ функции из C++ файла")
    parser.add_argument("source", type=Path, help="Путь к C++ файлу")
    parser.add_argument("function", help="Имя функции для анализа")
    parser.add_argument(
        "--output", type=Path, default=Path("output/cfg.svg"),
        help="Путь для графа (.svg, .png или .dot), по умолчанию output/cfg.svg",
    )
    parser.add_argument("--view", action="store_true", help="Открыть изображение графа")
    parser.add_argument(
        "--no-merge", action="store_true",
        help="Не объединять последовательные инструкции в базовые блоки",
    )
    args = parser.parse_args()

    ast = parse_cpp(args.source)
    function = find_function(ast, args.function)

    source = args.source.read_bytes()
    cfg = build_cfg(function, source)
    if not args.no_merge:
        cfg = merge_basic_blocks(cfg)
    print(cfg)
    try:
        output = draw_graph(cfg, args.output, title=f"CFG: {args.function}", view=args.view)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Ошибка отрисовки: {error}\n")
    print(f"Граф сохранён: {output}")
    # asg = build_asg(function)

    # print_tree(function)


if __name__ == "__main__":
    main()
