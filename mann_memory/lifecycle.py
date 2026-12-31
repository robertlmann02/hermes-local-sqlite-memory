"""Identity comparisons for native Hermes lifecycle events."""
import re

from . import _legacy as legacy


def transcript_matches(content, text):
    """Compare Hermes transcript display forms without changing stored evidence."""
    if isinstance(content, list):
        parts = [part['text'] for part in content if isinstance(part, dict)
                 and part.get('type') in ('text', 'input_text', 'output_text')
                 and isinstance(part.get('text'), str)]
        content = '\n'.join(parts)
    if not isinstance(content, str):
        return False
    content = content.strip()
    return content == text or re.sub(
        r'^\[Voice(?: input(?: — [^\]\n]*)?| message| transcript)?\]\s+', '', content,
        count=1, flags=re.IGNORECASE) == text


def seen_receipt(conn, namespace, sid, key, old_key, provenance, user, assistant):
    """Under the writer lock, bind a unique 1.1.1 receipt to one platform only."""
    candidates = []
    for row in conn.execute('''SELECT id,metadata,user_content,assistant_content FROM turns
            WHERE namespace=? AND session_id=? AND CASE WHEN json_valid(metadata)
            THEN json_extract(metadata,'$.sync_event') END IN (?,?)''', (namespace, sid, key, old_key)):
        meta = legacy._loads_json_dict(row['metadata'])
        if (meta.get('imported') or meta.get('provider') != 'mann_memory'
                or meta.get('provenance') != provenance):
            continue
        if meta['sync_event'] == key:
            return True
        if 'sync_version' not in meta:
            candidates.append(row)
    if len(candidates) != 1:
        return False
    row = candidates[0]
    if (row['user_content'] != legacy._clean_text(user)
            or (not user and row['assistant_content'] != legacy._clean_text(assistant))):
        return False
    conn.execute("""UPDATE turns SET metadata=json_set(metadata,'$.sync_event',?,'$.sync_version',2)
                    WHERE namespace=? AND session_id=? AND id=?""", (key, namespace, sid, row['id']))
    return True


def native_entry(text):
    """Mirror MemoryStore's universal-newline disk read and whole-entry strip."""
    return text.replace('\r\n', '\n').replace('\r', '\n').strip()