import json
from html import escape
import subprocess
import webbrowser
from pathlib import Path

from graph import Graph


def to_dot(graph: Graph, title: str = "Graph") -> str:
    def quote(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    def style_key(label: str) -> str | None:
        if label in graph.edge_styles:
            return label
        # Индексированные связи child[i] используют общий стиль child
        kind = label.split("[", 1)[0]
        return kind if kind in graph.edge_styles else None

    used_styles = {style_key(label) for _, _, label in graph.edges}
    legend = [
        (kind, style) for kind, style in graph.edge_styles.items()
        if kind in used_styles
    ]
    graph_label = quote(title)
    if legend:
        rows = [f'<TR><TD COLSPAN="2"><B>{escape(title)}</B></TD></TR>']
        for kind, style in legend:
            color = escape(style.get("color", "#333333"), quote=True)
            description = escape(style.get("tooltip", kind))
            rows.append(
                f'<TR><TD ALIGN="LEFT"><FONT COLOR="{color}">{escape(kind)}</FONT></TD>'
                f'<TD ALIGN="LEFT">{description}</TD></TR>'
            )
        graph_label = (
            '<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="2" CELLPADDING="10">'
            + "".join(rows) + '</TABLE>>'
        )

    lines = [
        "digraph G {",
        f"    graph [label={graph_label}, labelloc=t, rankdir=TB];",
        '    node [shape=box, fontname="DejaVu Sans"];',
        '    edge [fontname="DejaVu Sans"];',
    ]

    for node_id, label in graph.nodes.items():
        shape = graph.shapes.get(node_id, "box")
        lines.append(f"    {quote(node_id)} [label={quote(label)}, shape={quote(shape)}];")

    for source, target, label in graph.edges:
        if source not in graph.nodes or target not in graph.nodes:
            raise ValueError(f"Ребро ссылается на отсутствующую вершину: {source} -> {target}")
        attributes = {"label": label}
        key = style_key(label)
        if key is not None:
            attributes.update(graph.edge_styles[key])
        attribute_text = ", ".join(f"{key}={quote(value)}" for key, value in attributes.items())
        lines.append(f"    {quote(source)} -> {quote(target)} [{attribute_text}];")

    lines.append("}")
    return "\n".join(lines) + "\n"


def draw_graph(
    graph: Graph,
    output: Path,
    title: str = "Graph",
    view: bool = False,
) -> Path:
    output = Path(output)
    image_format = output.suffix.lower().removeprefix(".")
    if image_format not in ("dot", "svg", "png"):
        raise ValueError("Укажите расширение .dot, .svg или .png")
    if view and image_format == "dot":
        raise ValueError("Для просмотра выберите .svg или .png")

    dot_text = to_dot(graph, title)
    output.parent.mkdir(parents=True, exist_ok=True)
    dot_path = output.with_suffix(".dot")
    dot_path.write_text(dot_text, encoding="utf-8")

    if image_format != "dot":
        try:
            subprocess.run(
                ["dot", f"-T{image_format}", str(dot_path), "-o", str(output)],
                capture_output=True,
                text=True,
                check=True,
            )
        except FileNotFoundError as error:
            raise RuntimeError(
                f"Graphviz (команда dot) не найден. DOT сохранён: {dot_path}"
            ) from error
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f"Graphviz: {error.stderr.strip()}") from error

    if view:
        webbrowser.open(output.resolve().as_uri())

    return output
