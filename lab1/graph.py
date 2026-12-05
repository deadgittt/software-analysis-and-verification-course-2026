from dataclasses import dataclass, field


@dataclass
class Graph:
    nodes: dict[str, str] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)
    shapes: dict[str, str] = field(default_factory=dict)
    kinds: dict[str, str] = field(default_factory=dict)
    edge_styles: dict[str, dict[str, str]] = field(default_factory=dict)
