# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

LibraAI is an AI-powered book consultation chatbot that crawls Tiki (Vietnamese e-commerce) periodically, builds a knowledge graph, and answers natural language queries. It is built on **LightRAG** — a graph + vector hybrid RAG framework bundled in `lightrag/`.

## Setup & Run Commands

```bash
# Install dependencies (Python 3.11 required)
pip install -e .

# Pull Ollama models (required)
ollama pull nomic-embed-text
ollama pull gemma2:2b

# Start Ollama (must be running before backend)
ollama serve

# Run backend API (FastAPI on port 8000)
python src/main/lightrag_ollama_api.py

# Run frontend (static, port 3000)
cd LibraAI_webui && python3 -m http.server 3000

# Trigger one automated update cycle manually
python src/main/automate_update_data.py

# Schedule automated updates via cron (daily at 18:51)
# 51 18 * * * cd /path/to/LibraAI && python ./src/main/automate_update_data.py >> ./logs/cron_log.txt 2>&1
```

Copy `env.example` to `.env` and configure before running.

## Environment Configuration (`.env`)

| Variable | Purpose | Default |
|---|---|---|
| `LLM_MODEL_NAME` | Entity extraction model (Ollama) | `gemma2:9b` |
| `LLM_RESPONSE_MODEL_NAME` | Response generation model | `gemma2:9b` |
| `EMBED_MODEL` | Embedding model (Ollama) | `nomic-embed-text` |
| `DEFAULT_QUERY_MODE` | RAG mode: local/global/hybrid/naive/mix | `local` |
| `TOP_K` | Number of retrieved results | `6` |
| `INSERT_BATCH_SIZE` | Parallel batch size for insertion | `5` |
| `INSERT_BATCH_API` | Endpoint used by the update script | `http://localhost:8000/insert_custom_kg` |
| `CRAWL_DIR` / `COMPARE_DIR` | Directories for crawled and diff data | `data/crawl_tiki_data` |

## Architecture

### Layers

```
Tiki API → get_books.py → CSV
              ↓
         compare_data.py (delta detection)
              ↓
         insert_custom_kg.py (CSV → KG format: chunks + entities + relationships)
              ↓
         /insert_custom_kg endpoint (lightrag_ollama_api.py)
              ↓
         LightRAG core (entity extraction, graph + vector indexing)
              ↓
         Storage in ./dickens_ollama/ (JSON KV, NanoVectorDB, NetworkX graph)
              ↓
         /query endpoint → hybrid retrieval → Ollama LLM → JSON response
              ↓
         LibraAI_webui/ (static HTML/JS/CSS chat UI)
```

### Key Files

| File | Role |
|---|---|
| `src/main/lightrag_ollama_api.py` | FastAPI server — main entry point |
| `src/main/automate_update_data.py` | Orchestrates the full crawl → insert pipeline |
| `src/data_ingestion/get_books.py` | Tiki API crawler |
| `src/data_preprocessing/insert_custom_kg.py` | Converts CSV rows to KG `{chunks, entities, relationships}` |
| `src/data_comparison/compare_data.py` | Detects new/updated books between crawl runs |
| `lightrag/lightrag.py` | Core `LightRAG` class — orchestrates storage, insertion, querying |
| `lightrag/operate.py` | Entity extraction, chunking, retrieval logic |
| `lightrag/prompt.py` | All prompt templates including `think_response` |
| `lightrag/kg/` | 18+ storage backend implementations |
| `lightrag/llm/` | 12+ LLM provider adapters |
| `LibraAI_webui/` | Static single-page chat UI |

### API Endpoints (`localhost:8000`)

- `POST /insert` — Insert raw text document
- `POST /insert_custom_kg` — Insert books from CSV path; body: `{"path": "...", "batch_size": 100}`
- `POST /insert_batch` — Insert/replace batch of documents with IDs
- `DELETE /delete` — Delete document by `doc_id`
- `POST /query` — Query with `{query, mode, conversation_history, top_k}`; keeps last 3 history turns

### Knowledge Graph Schema

Each book row from Tiki CSV is mapped to:
- **Entities**: Book Name, Author, Seller, Manufacturer, Current Price, Original Price, Discount, Rating, Category, Link, Description
- **Relationships**: Book → each attribute (authorship, "sold by", "published by", "has price", etc.)
- **Chunk**: Free-text block with all fields for vector retrieval

### Storage

LightRAG persists all data in `./dickens_ollama/` (default `WORKING_DIR`):
- JSON files for KV store and document status
- NanoVectorDB for embeddings
- NetworkX graph for entity-relationship data

LLM caching is **disabled** (`enable_llm_cache=False`) because book data changes frequently.

### LightRAG Query Modes

- `local` — entity-focused retrieval (good for specific book lookups)
- `global` — relationship-focused (good for cross-category queries)
- `hybrid` — combined local + global
- `naive` — simple vector similarity only
- `mix` — KG traversal + vector combined
