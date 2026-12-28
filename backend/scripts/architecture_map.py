"""Draws the map in docs/architecture from the links between its notes, and checks that every link leads somewhere.

uv run python scripts/architecture_map.py            draw the map again
uv run python scripts/architecture_map.py --check    fail if a link is broken or the map is out of date
"""

from __future__ import annotations

import math
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "docs" / "architecture"
WIDTH, HEIGHT = 1200, 760
LAYERS = ["What people see", "Access", "Data in", "Calculation", "Decisions"]
THEMES = {
    "light": {
        "back": "#ffffff",
        "line": "#c9ced6",
        "text": "#1f2933",
        "nodes": ["#2563eb", "#c2410c", "#0f766e", "#7c3aed", "#7b8794"],
    },
    "dark": {
        "back": "#0d1117",
        "line": "#39414d",
        "text": "#e6edf3",
        "nodes": ["#6ea8fe", "#fb923c", "#2dd4bf", "#b794f6", "#8b96a5"],
    },
}
_LINK = re.compile(r"\[[^\]]*\]\(([^)#\s]+)[^)]*\)")


def links(path: Path) -> list[Path]:
    found = _LINK.findall(path.read_text())
    return [(path.parent / link).resolve() for link in found if "://" not in link]


def broken() -> list[str]:
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
    return [f"{page.relative_to(ROOT)} -> {to}" for page in pages for to in links(page) if not to.exists()]


def graph() -> tuple[dict[Path, tuple[str, int]], set[tuple[Path, Path]]]:
    """Each note's title and layer, and the pairs that are linked. The index links to all, so it is left out."""
    notes = {}
    for path in sorted(NOTES.rglob("*.md")):
        if path.name != "README.md":
            text = path.read_text()
            title, layer = re.match(r"# (.+)\n\nLayer: (.+)\n", text).groups()
            notes[path] = (title, LAYERS.index(layer))
    pairs = {tuple(sorted((a, b))) for a in notes for b in links(a) if b in notes and a != b}
    return notes, pairs


def place(notes: list[Path], pairs: set[tuple[Path, Path]]) -> dict[Path, tuple[float, float]]:
    """Notes push each other away and links pull them together. No randomness, so the same notes give the same map."""
    at = {n: [math.cos(i * 2.4) * (i + 1) ** 0.5, math.sin(i * 2.4) * (i + 1) ** 0.5] for i, n in enumerate(notes)}
    for step in range(600):
        push = {n: [-0.02 * at[n][0], -0.02 * at[n][1]] for n in notes}
        for i, a in enumerate(notes):
            for b in notes[i + 1 :]:
                dx, dy = at[a][0] - at[b][0], at[a][1] - at[b][1]
                far = math.hypot(dx, dy) or 0.01
                force = 1.6 / far**2 - (0.05 * far if (a, b) in pairs or (b, a) in pairs else 0)
                for node, sign in ((a, 1), (b, -1)):
                    push[node][0] += sign * force * dx
                    push[node][1] += sign * force * dy
        most = 0.5 * (1 - step / 600)
        for n in notes:
            size = math.hypot(*push[n]) or 0.01
            for axis in (0, 1):
                at[n][axis] += push[n][axis] / size * min(size, most)
    lows = [min(p[axis] for p in at.values()) for axis in (0, 1)]
    highs = [max(p[axis] for p in at.values()) for axis in (0, 1)]
    ranks = [{n: i for i, n in enumerate(sorted(notes, key=lambda n: at[n][axis]))} for axis in (0, 1)]
    room = ((150, WIDTH - 150), (40, HEIGHT - 110))
    spots = {}
    for n, p in at.items():  # Half by position and half by rank, so the notes fill the page instead of bunching up.
        even = [((p[k] - lows[k]) / (highs[k] - lows[k]) + ranks[k][n] / (len(notes) - 1)) / 2 for k in (0, 1)]
        spots[n] = [room[k][0] + even[k] * (room[k][1] - room[k][0]) for k in (0, 1)]
    for _ in range(300):  # Move names apart where they would overlap.
        for i, a in enumerate(notes):
            for b in notes[i + 1 :]:
                dx, dy = spots[b][0] - spots[a][0], spots[b][1] - spots[a][1]
                if abs(dx) < 175 and abs(dy) < 52:
                    move = 2 if dy >= 0 else -2
                    spots[a][1] = min(max(spots[a][1] - move, room[1][0]), room[1][1])
                    spots[b][1] = min(max(spots[b][1] + move, room[1][0]), room[1][1])
                    side = 1 if dx >= 0 else -1
                    spots[a][0] = min(max(spots[a][0] - side, room[0][0]), room[0][1])
                    spots[b][0] = min(max(spots[b][0] + side, room[0][0]), room[0][1])
    return {n: (round(p[0], 1), round(p[1], 1)) for n, p in spots.items()}


def draw(theme: dict, notes: dict, pairs: set, at: dict) -> str:
    degree = {n: sum(n in pair for pair in pairs) for n in notes}
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        'aria-label="Map of the architecture notes and the links between them" '
        'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="15">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{theme["back"]}"/>',
        f'<g stroke="{theme["line"]}" stroke-width="1.2">',
    ]
    for a, b in sorted(pairs):
        out.append(f'<line x1="{at[a][0]}" y1="{at[a][1]}" x2="{at[b][0]}" y2="{at[b][1]}"/>')
    out.append("</g>")
    halo = f'stroke="{theme["back"]}" stroke-width="4" paint-order="stroke" stroke-linejoin="round"'
    for note, (title, layer) in notes.items():
        (x, y), radius = at[note], round(5 + 1.3 * degree[note], 1)
        out.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{theme["nodes"][layer]}"/>')
        out.append(
            f'<text x="{x}" y="{round(y + radius + 16, 1)}" text-anchor="middle" fill="{theme["text"]}" {halo}>'
            f"{escape(title)}</text>"
        )
    for i, name in enumerate(LAYERS):
        x = 200 + i * 175
        out.append(f'<circle cx="{x}" cy="{HEIGHT - 24}" r="6" fill="{theme["nodes"][i]}"/>')
        out.append(f'<text x="{x + 13}" y="{HEIGHT - 19}" fill="{theme["text"]}">{name}</text>')
    return "\n".join([*out, "</svg>", ""])


def main() -> int:
    if problems := broken():
        print("Links that lead nowhere:", *problems, sep="\n  ")
        return 1
    notes, pairs = graph()
    at = place(list(notes), pairs)
    for name, theme in THEMES.items():
        path, svg = NOTES / f"map-{name}.svg", draw(theme, notes, pairs, at)
        if "--check" not in sys.argv:
            path.write_text(svg)
        elif not path.exists() or path.read_text() != svg:
            print(f"{path.name} is out of date. Run scripts/architecture_map.py")
            return 1
    print(f"{len(notes)} notes, {len(pairs)} links")
    return 0


if __name__ == "__main__":
    sys.exit(main())
