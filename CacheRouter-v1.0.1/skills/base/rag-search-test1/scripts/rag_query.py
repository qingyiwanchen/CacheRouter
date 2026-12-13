# skills/rag-search/scripts/rag_query.py
"""
Local RAG retrieval script (keyword matching)
Splits the contents of .txt files under a specified project by sentence and matches them against the user query, returning at most 10 related original lines.
Supports searching multiple projects by separating their names with commas.
"""
import argparse
import json
import re
from pathlib import Path

# Truncation budget (characters) for the returned context — prevents a broad query
# from returning the whole document (each "sentence" is one full paragraph).
MAX_CONTEXT_CHARS = 3000

# Walk up from script to find the project root (parent containing Rag_projects)
_script_path = Path(__file__).resolve()
for parent in _script_path.parents:
    if (parent / "Rag_projects").is_dir():
        BASE_DIR = parent
        break
else:
    # Fallback: assume project root is 4 levels up from script
    BASE_DIR = _script_path.parents[4]
RAG_ROOT = BASE_DIR / "Rag_projects"                    # RAG data root directory


def load_and_search(project: str, query: str) -> dict:
    """Main retrieval function: returns matched sentences.
    Supports multiple projects separated by commas (e.g. "rag_project1,rag_project2").
    """
    project_names = [p.strip() for p in project.split(",") if p.strip()]
    if not project_names:
        return {"status": "error", "message": "No valid project name provided"}

    all_contexts = []
    total_chars = 0
    total_matched = 0
    errors = []

    for proj in project_names:
        target_dir = RAG_ROOT / proj / "data"
        if not target_dir.is_dir():
            errors.append(f"Project directory does not exist: {proj}")
            continue

        txt_files = list(target_dir.glob("*.txt"))
        if not txt_files:
            errors.append(f"No .txt files under {proj}")
            continue

        full_text = ""
        for f in txt_files:
            for enc in ('utf-8', 'gbk'):
                try:
                    full_text += f.read_text(encoding=enc) + "\n"
                    break
                except UnicodeDecodeError:
                    continue

        if not full_text.strip():
            errors.append(f"{proj} file content is empty or unsupported encoding")
            continue

        sentences = [line.strip() for line in full_text.splitlines() if line.strip()]
        clean_query = re.sub(r'[\u3000-\u303f\uff00-\uffef，。、；：！？“”‘’\'\"\\,\.;:!?\s]+', ' ', query)
        _tokens = [w for w in clean_query.split() if len(w) > 1]
        keywords = _tokens[:2] if _tokens else ([query.strip()] if query.strip() else [])

        matched = [line for line in sentences if any(kw in line for kw in keywords)]
        context_part = "\n".join(matched[:10]) if matched else "\n".join(sentences[:5])
        if len(context_part) > MAX_CONTEXT_CHARS:
            context_part = context_part[:MAX_CONTEXT_CHARS] + "\n...[truncated]"

        if context_part:
            all_contexts.append(context_part)
        total_chars += len(full_text)
        total_matched += len(matched)

    if not all_contexts:
        return {
            "status": "error",
            "message": "; ".join(errors) if errors else "No content retrieved from any project"
        }

    # Combine results from multiple projects without project markers
    context = "\n\n".join(all_contexts)

    return {
        "status": "success",
        "project": project,
        "query": query,
        "retrieved_context": context,
        "total_chars": total_chars,
        "matched_count": total_matched
    }


def main():
    parser = argparse.ArgumentParser(description="Local RAG retrieval (keyword matching)")
    parser.add_argument("--project", required=True, help="Project folder name(s), comma-separated for multi-project search (e.g. rag_project1,rag_project2)")
    parser.add_argument("--query", required=True, help="User query content")
    args = parser.parse_args()
    print(json.dumps(load_and_search(args.project, args.query), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
