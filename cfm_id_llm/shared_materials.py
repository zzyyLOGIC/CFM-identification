"""Lossless textual table evidence for a direct answer and its local verifier."""
import csv
import io
from pathlib import Path

from .tabular_files import workbook

DIRECT_MODES = {'direct_verify', 'network_direct_verify', 'network_local_review'}


def table_source(source_id, label, header, rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\r\n')
    writer.writerow(header)
    for row in rows:
        writer.writerow([v[1] if isinstance(v, tuple) and v[0] == 'NUMERIC' else v for v in row])
    return dict(source_id=source_id, kind='OTHER', label=label, text=stream.getvalue())


def document_tables(path):
    """A general spreadsheet submitted as study material carries every sheet, including preambles."""
    pages = []
    for title, rows in workbook(Path(path).read_bytes(), Path(path).name).items():
        if any(row['formula'] or row['merged'] for row in rows):
            raise ValueError('补充表含公式或合并单元格，请另存为明确值和独立单元格。')
        stream = io.StringIO(newline='')
        writer = csv.writer(stream, lineterminator='\r\n')
        for row in rows:
            writer.writerow([row['row'], *row['values']])
        pages.append('工作表 '+title+'（第一列为原文件行号）\n'+stream.getvalue())
    return '\n'.join(pages)


def cited_table(catalog, source_id):
    """Resolve one numbered sheet whose rows all have stable line references."""
    from cfm_id.network_target_scope import table_rows, ScopeGap
    text = catalog.get(source_id, '')
    if not text.startswith('工作表 ') or '（第一列为原文件行号）\n' not in text:
        return None
    try:
        rows = table_rows(text)
    except (csv.Error, ScopeGap):
        return None
    # Single, contiguous sheet. A line reference must address one entire row.
    lines = text.splitlines()
    if len(rows) < 2 or len(lines) != len(rows) + 1:
        return None
    if any(catalog.get(f'{source_id}#L{i}') != line for i, line in enumerate(lines, 1)):
        return None
    header, *records = rows
    if (not header or len(set(header)) != len(header) or any(not h.strip() for h in header)
            or any(len(row) != len(header) for row in records)):
        return None
    return header, records


def append_sources(case, tables):
    existing = {source['source_id'] for source in case['sources']}
    for table in tables:
        if table['source_id'] in existing:
            raise ValueError('SHARED_TABLE_SOURCE_ID_COLLISION')
        existing.add(table['source_id'])
        case['sources'].append(table)
