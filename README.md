# AI-Powered IT Helpdesk Assistant

A Streamlit chatbot that answers employee IT questions using:

| Capability | How |
|---|---|
| **RAG** | `data/it_sector.txt` is split into one chunk per FAQ section, embedded with **Voyage AI** and stored in a local **ChromaDB** vector database. Claude calls `search_it_knowledge_base` to retrieve answers. |
| **MCP** | `mcp_server/server.py` is the **IT Helpdesk MCP Server** (Python, FastMCP, streamable HTTP). It exposes `create_support_ticket` and `check_ticket_status`. Tickets live in an in-memory Python dictionary, seeded from `data/mcp_tool_data.json` (IT-101 to IT-103). |
| **Tool calling** | Claude decides when to call `web_search` (Anthropic's server-side web search), `get_current_datetime`, the FAQ search and the MCP tools. |
| **Chat UI** | `app.py` (Streamlit) shows answers, troubleshooting steps, ticket details and which tools were used. |

## Requirements

- Python 3.10 to 3.14. (`voyageai` does not support Python 3.15 yet.)
- A Voyage AI API key.
- Claude credentials: run `ant auth login` (browser sign-in to a Claude Console account) or set `ANTHROPIC_API_KEY`.

## Setup

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # then put your VOYAGE_API_KEY (and optionally ANTHROPIC_API_KEY) in .env
python -m scripts.ingest         # embeds the FAQ into ./chroma_db
```

## Run

Use two terminals, both with the virtualenv active:

```powershell
python -m mcp_server.server      # terminal 1: IT Helpdesk MCP Server on http://127.0.0.1:8765/mcp
streamlit run app.py             # terminal 2: chat UI
```

Tickets are kept in memory, so restarting the MCP server resets them to the seed data.

## Sample prompts

| Category | Prompt | Expected behaviour |
|---|---|---|
| RAG | How do I fix network connectivity issues? | Answer from the IT FAQ |
| RAG | My computer is running slow. What should I do? | Performance steps from the FAQ |
| RAG | How do I configure my email? | Email setup from the FAQ |
| RAG | How can I protect my laptop from malware? | Security guidance from the FAQ |
| Web search | Search for the latest Windows 11 Wi-Fi troubleshooting steps. | `web_search` |
| Web search | Find solutions for Outlook not syncing emails. | `web_search` |
| MCP | Create a ticket for my laptop running slowly. | `create_support_ticket` (asks for your name if needed) |
| MCP | Check the status of ticket IT-101. | `check_ticket_status` |
| Tool calling | What is the current date and time? | `get_current_datetime` |

## Configuration

All settings come from `.env` (see `.env.example`). Secrets are never written in code.

| Variable | Default | Purpose |
|---|---|---|
| `VOYAGE_API_KEY` | (required) | Voyage AI embeddings |
| `ANTHROPIC_API_KEY` | (optional) | Claude; omit if you used `ant auth login` |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Claude model |
| `CLAUDE_EFFORT` | `medium` | Reasoning effort (`low` to `max`) |
| `CLAUDE_MAX_TOKENS` | `16000` | Max output tokens per response |
| `MAX_TOOL_ROUNDS` | `8` | Max model calls per chat turn |
| `WEB_SEARCH_MAX_USES` | `3` | Max web searches per response |
| `VOYAGE_MODEL` | `voyage-3.5` | Embedding model |
| `CHROMA_PATH` | `./chroma_db` | Vector database folder |
| `CHROMA_COLLECTION` | `it_support_faq` | Collection name |
| `RAG_TOP_K` | `3` | FAQ sections retrieved per search |
| `MCP_HOST` / `MCP_PORT` | `127.0.0.1` / `8765` | MCP server address |

Refused requests automatically fall back to another Claude model (server-side fallbacks, beta `server-side-fallback-2026-07-01`).

## Project layout

```
app.py                      Streamlit chat UI
helpdesk/config.py          Settings from .env
helpdesk/assistant.py       Claude tool-calling loop
helpdesk/rag/               FAQ chunking + Voyage/Chroma vector store
helpdesk/tools/             Local tools (FAQ search, date/time) and the MCP client bridge
mcp_server/                 IT Helpdesk MCP Server + in-memory ticket store
scripts/ingest.py           Builds the vector database
data/                       FAQ document and seed tickets
tests/                      pytest suite (no network or keys needed)
```

## Tests

```powershell
pytest
```
