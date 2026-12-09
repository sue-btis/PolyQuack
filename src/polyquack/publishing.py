import html
import re
from pathlib import Path

from polyquack.source_status import SOURCE_KIND_OF_GAP, Source, gather_sources
from polyquack.storage.db import Database
from polyquack.times import iso

METHODOLOGY = Path(__file__).with_name("site") / "methodology.md"
INDEX = "index.html"
VISIBILITIES = ("public", "private")

_HEADING = re.compile(r"(#{1,2}) (.+)")
_VISIBILITY_UPDATES = {
    "method": "UPDATE method SET visibility = ? WHERE name = ?",
    "study": "UPDATE study SET visibility = ? WHERE title = ?",
}


class InvalidStudy(Exception):
    pass


def parse_study(text: str) -> tuple[str, str]:
    first, _, rest = text.partition("\n")
    if not first.startswith("# ") or not first[2:].strip():
        raise InvalidStudy("the first line must be `# <title>`")
    return first[2:].strip(), rest.strip()


def save_study(db: Database, title: str, content: str, now_ms: int) -> str:
    """Add the study or replace its content; returns the visibility it has afterwards."""
    with db.conn:
        db.conn.execute(
            "INSERT INTO study (title, content, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT (title) DO UPDATE SET content = excluded.content,"
            " updated_at = excluded.updated_at",
            (title, content, iso(now_ms)),
        )
        row = db.conn.execute("SELECT visibility FROM study WHERE title = ?", (title,)).fetchone()
    return str(row[0])


def set_visibility(db: Database, kind: str, name: str, visibility: str) -> bool:
    """Set the visibility of the method or study with that name; False when none matches."""
    if visibility not in VISIBILITIES:
        raise ValueError(f"visibility must be one of {', '.join(VISIBILITIES)}")
    with db.conn:
        return db.conn.execute(_VISIBILITY_UPDATES[kind], (visibility, name)).rowcount > 0


def render_text(text: str, top_level: int) -> str:
    """Headings (`# `, `## `) and paragraphs only; every piece of text is escaped."""
    blocks: list[str] = []
    paragraph: list[str] = []
    for line in [*text.splitlines(), ""]:
        heading = _HEADING.fullmatch(line.strip())
        if heading or not line.strip():
            if paragraph:
                blocks.append(f"<p>{html.escape(' '.join(paragraph))}</p>")
                paragraph = []
        else:
            paragraph.append(line.strip())
        if heading:
            level = top_level + len(heading[1]) - 1
            blocks.append(f"<h{level}>{html.escape(heading[2].strip())}</h{level}>")
    return "\n".join(blocks)


def export_site(db: Database, assets: tuple[str, ...], directory: Path, now_ms: int) -> Path:
    """Write the public page: methodology, ingestion status and public studies, nothing else."""
    sources = gather_sources(db, db.targets(assets), now_ms)
    page = _page(sources, _public_studies(db), now_ms)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / INDEX
    path.write_text(page, encoding="utf-8")
    return path


def _public_studies(db: Database) -> list[tuple[str, str]]:
    exists = db.conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'study'"
    ).fetchone()
    if exists is None:
        return []
    rows = db.conn.execute(
        "SELECT title, content FROM study WHERE visibility = 'public'"
        " ORDER BY updated_at DESC, title"
    ).fetchall()
    return [(str(title), str(content)) for title, content in rows]


def _page(sources: list[Source], studies: list[tuple[str, str]], now_ms: int) -> str:
    latest = [s.latest_ms for s in sources if s.latest_ms is not None]
    data_as_of = iso(max(latest)) if latest else "no data"
    methodology = render_text(METHODOLOGY.read_text(encoding="utf-8"), 2)
    study_blocks = "\n".join(
        f"<h3>{html.escape(title)}</h3>\n{render_text(content, 4)}" for title, content in studies
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Polyquack</title>
<style>
body{{font-family:sans-serif;margin:1.5rem auto;max-width:48rem;padding:0 1rem;line-height:1.5}}
table{{border-collapse:collapse;margin-bottom:1rem}}
td,th{{border:1px solid #bbb;padding:.3rem .6rem;text-align:left;vertical-align:top}}
</style></head><body>
<h1>Polyquack</h1>
{methodology}
<h2>Ingestion status</h2>
<p>Data as of {html.escape(data_as_of)} &middot; page generated {html.escape(iso(now_ms))}</p>
<table><tr><th>Platform</th><th>Source</th><th>Latest reading</th><th>State</th>
<th>Gaps in the last 24 h</th></tr>
{"".join(_source_row(s) for s in sources)}</table>
<h2>Studies</h2>
{study_blocks or "<p>No public studies yet.</p>"}
</body></html>
"""


def _source_row(source: Source) -> str:
    state = "No recent data" if source.stale else "Up to date"
    latest = "no data" if source.latest_ms is None else iso(source.latest_ms)
    gaps = "".join(
        f"<div>{html.escape(g.status)} {html.escape(SOURCE_KIND_OF_GAP[g.kind])} gap"
        f" {html.escape(g.starts_at)} to {html.escape(g.ends_at)},"
        f" cause {html.escape(str(g.cause))}</div>"
        for g in source.gaps
    )
    return (
        f"<tr><td>{html.escape(source.platform)}</td><td>{html.escape(source.kind)}</td>"
        f"<td>{html.escape(latest)}</td><td>{state}</td><td>{gaps or 'none'}</td></tr>\n"
    )
