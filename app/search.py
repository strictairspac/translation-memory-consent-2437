from app.domain.contracts import DEMOS
from app.domain.citations import resolve_terms
from app.domain.engine import evaluate
from app.errors import BusinessError, Missing
from app.jsoncodec import dump, load, object_value
from app.policies import get
from app.postings import candidate_ids, generation_has_postings, terms as index_terms
from app.releases import active, checked_snapshot

CANDIDATE_LIMIT = 64
VOCABULARY_LIMIT = 96
# The domain tokenizer rejects query text beyond this length; planning must
# not expand an oversized surface into an unbounded token list first.
PLAN_TEXT_LIMIT = 300


def context_for(actor, current, query):
    context = {"actor": actor.name, "role": actor.role,
               "revision": current["revision"], "generation": current["generation"]}
    if "minute" in query:
        context["minute"] = query["minute"]
    return context


def execute(query, rows, policy, context):
    query = object_value(query, "query")
    if sum(len(str(key)) for key in query) > 1500 or len(dump(query).encode("utf-8")) > 16000:
        raise BusinessError("Query exceeds its size limit")
    try:
        result = object_value(evaluate(query, rows, policy, context), "result")
        items = result.get("items")
        if not isinstance(items, list) or any(not isinstance(item, dict) or
             not isinstance(item.get("id"), str) or not item["id"] for item in items):
            raise BusinessError("Invalid item list returned by search")
        dump(result)
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        raise BusinessError(str(error)[:300]) from error
    return result


def query_vocabulary(text, policy):
    """Index vocabulary covering the raw surface and every dictionary hop."""
    if not isinstance(text, str) or len(text.strip()) > PLAN_TEXT_LIMIT:
        return []
    phrases = []
    try:
        resolution = resolve_terms(text, policy)
        phrases = list(resolution.chain)
    except (ValueError, TypeError, KeyError):
        phrases = [text]
    vocabulary = []
    for phrase in phrases:
        vocabulary.extend(index_terms(phrase))
    return list(dict.fromkeys(vocabulary))[:VOCABULARY_LIMIT]


def load_documents(db, generation, ids):
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(
        f"SELECT body FROM release_documents WHERE generation=? AND document_id IN ({placeholders})",
        (generation, *ids),
    ).fetchall()
    return [load(row["body"]) for row in rows]


def candidate_rows(db, current, query, policy):
    """Load only the documents that can answer this query.

    The online path must stay memory-bounded even when the library holds
    hundreds of unrelated examples, so it drives retrieval through the
    generation-scoped inverted index instead of materializing the snapshot.
    Follow-up anchors are always loaded explicitly so citation re-checks keep
    working regardless of the query text.  A release without any index rows
    (legacy or specially stored) falls back to the full pinned snapshot.
    """
    generation = current["generation"]
    text = query.get("text", "")
    ids = candidate_ids(db, generation, query_vocabulary(text, policy), CANDIDATE_LIMIT)
    anchor = query.get("followup")
    if isinstance(anchor, dict):
        anchor_id = anchor.get("id")
        if isinstance(anchor_id, str) and anchor_id and anchor_id not in ids:
            ids = [*ids, anchor_id]
    if ids:
        return load_documents(db, generation, ids)
    if not generation_has_postings(db, generation):
        return [body for _, _, body in checked_snapshot(db, current)]
    return []


def live_search(db, query, actor):
    query = object_value(query, "query")
    current = active(db)
    if current is None:
        raise Missing("Publish a catalog before searching")
    policy = get(db, current["revision"])
    context = context_for(actor, current, query)
    rows = candidate_rows(db, current, query, policy)
    result = execute(query, rows, policy, context)
    return {**result, "generation": current["generation"], "revision": current["revision"],
            "snapshot": current["checksum"]}


def validate_examples(rows, policy, actor, examples=None, current=None):
    current = current or {"revision": 0, "generation": 0}
    cases = examples if examples is not None else DEMOS
    if not isinstance(cases, (list, tuple)) or not 1 <= len(cases) <= 100:
        raise BusinessError("Supply 1–100 query examples")
    output = []
    for case in cases:
        if not isinstance(case, (list, tuple)) or len(case) != 2:
            raise BusinessError("Each example is [query, expected_top_id]")
        query, expected = case
        query = object_value(query, "example query")
        if expected is not None and not isinstance(expected, str):
            raise BusinessError("Expected item ID must be a string or null")
        result = execute(query, rows, policy, context_for(actor, current, query))
        actual = result["items"][0]["id"] if result["items"] else None
        output.append({"expected": expected, "actual": actual, "pass": actual == expected})
    return {"matched": sum(row["pass"] for row in output), "total": len(output), "cases": output}
