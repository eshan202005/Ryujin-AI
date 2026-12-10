# 🐉 Ryujin AI

Ryujin AI is a Python-based multi-agent assistant with a Streamlit interface, a FastAPI backend, and LangGraph workflows. It routes requests to general, coding, research, or writing agents and can use tools or search uploaded PDFs, depending on the task.

## Current features

- **Streaming chat** through the Streamlit frontend and FastAPI backend.
- **Personal saved conversations:** Neon stores conversation ownership and LangGraph checkpoints. After login, Streamlit loads only that user's chat list through FastAPI; selecting a chat restores its saved messages and file metadata.
- **Agent routing** through a supervisor that selects a general, coding, research, or writing workflow.
- **Signup, login, and logout:** Supabase verifies identity; FastAPI checks ownership before reading history, chatting, streaming responses, or accepting a PDF upload.
- **General assistant tools:** calculator, unit conversion, current date and time, web search, and Wikipedia lookup.
- **Coding assistant:** code generation, debugging, explanation, web search, planning and review. Direct Python/shell execution on the API host is disabled until an isolated execution sandbox is available, because host execution could bypass ownership checks and read backend credentials.
- **Research assistant:** research planning and review, with web search, Wikipedia, and retrieval from PDFs uploaded to the active conversation.
- **Writing assistant:** creates, revises, and proofreads content through planning, drafting, review, and revision workflows.
- **PDF upload and retrieval:** documents are split into chunks and stored in Chroma with file metadata. Retrieval filters by the file IDs associated with the current conversation.
- **LangSmith tracing:** inspect LangGraph runs, agent routing, model calls, and writing review cycles.
- **Custom Streamlit UI:** Ryujin theme, chat interface, conversation sidebar, and document list.

## Tech stack

- **Language:** Python
- **Frontend:** Streamlit
- **Backend / API:** FastAPI
- **Agent workflows:** LangGraph and LangChain
- **Language models and embeddings:** LangChain OpenAI integrations
- **Conversation checkpoints:** PostgreSQL / Neon
- **User identity:** Supabase Auth (backend verification implemented)
- **Document vector store:** Chroma

## Project structure

```text
backend/
  agents/       Agent tools for general, coding, and research tasks
  graphs/       LangGraph workflows, shared state, and checkpoint setup
  migrations/   SQL for the conversation ownership table
  rag/          PDF loading, chunking, embeddings, and vector retrieval
  routers/      FastAPI routes for chat and file upload
  services/     Chat and streaming orchestration
frontend/
  components/   Streamlit chat, input, header, and sidebar
  styles/       UI stylesheets
  utils/        API calls, conversation state, and persistence helpers
```

## Running locally

Install dependencies with `python -m pip install -r requirements.txt`. Set `OPENAI_API_KEY` and the PostgreSQL `DATABASE_URL` in your environment or project-root `.env`, then start the backend and frontend in separate terminals from the project root:

```bash
python -m backend.run
```

```bash
streamlit run frontend/app.py
```

The frontend defaults to `http://127.0.0.1:8001`. Set `RYUJIN_API_URL` to use a hosted backend. Supabase settings for identity verification are explained below.

The local launcher uses a Postgres-compatible event loop on Windows. Hosting can
continue to use `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` on Linux.

## Current development focus

### Login and personal chat history, explained simply

Supabase tells us **who the person is**. FastAPI checks **which chats that person can open**. Neon keeps the saved chat data.

#### What we have built

- `backend/models.py`: `AuthUser` defines the verified user ID and email we return.
- `backend/services/auth_service.py`: `get_current_user()` reads the Bearer token, asks Supabase to verify it, and returns the identity. It uses `httpx` to call the Auth API directly.
- `backend/routers/auth.py`: exposes `GET /auth/me`. FastAPI runs the identity checker before the endpoint function.
- `backend/main.py`: registers that router under `/auth`.
- `backend/migrations/001_conversations.sql`: creates the ownership table and a user/activity index. Startup runs this idempotently; it does not erase checkpoint data.
- `backend/services/conversation_service.py`: creates, lists and checks conversation ownership, reads authorized checkpoints, and records recent activity using the existing Neon connection pool.
- `backend/routers/conversations.py`: exposes authenticated create/list/open endpoints. `backend/routers/chat.py` and `backend/routers/files.py` enforce ownership before accessing graph state or storing documents.
- `frontend/utils/api.py`: sends the access token with conversation, chat and upload requests.
- `frontend/utils/persistence.py`: loads the signed-in user's chat list through FastAPI. There is no direct Streamlit-to-Neon checkpoint scan.
- `frontend/utils/conversation.py`: saves a new chat through the backend and loads messages/files when a saved chat is selected.
- `frontend/components/auth.py`: renders the themed login/signup screen, requires sign-in before showing chat, and provides sidebar logout.
- `frontend/utils/auth.py`: calls Supabase signup/login/logout/refresh endpoints and checks the returned access token through `/auth/me`. Tokens are held in the individual Streamlit session, never a shared cached client.
- `frontend/styles/auth.css`: styles the login page for desktop and mobile.
- Tests cover authentication, ownership denial before model/storage work, saved-history restoration, account switching, signup/login/logout, and frontend creation/opening of chats. The opt-in database test uses real Neon with disposable IDs and checkpoint snapshots, then removes only that test data. It makes no model calls or Supabase accounts. Real Supabase email/password login has also been tested manually.

```text
GET /auth/me + user access token
                 ↓
FastAPI asks Supabase: is this token valid?
                 ↓
Valid → return user ID and email
Invalid → reject the request
```

This endpoint does not sign someone in, create a chat, load history, or protect the existing chat/upload endpoints by itself.

#### What happens after verification (implemented)

1. **Find your user ID:** FastAPI verifies your Supabase token. It never trusts an owner ID sent in the request body.
2. **Fill the sidebar:** `GET /conversations` selects rows owned by that ID, newest activity first. A new account has no rows and sees an empty workspace.
3. **Start a chat:** your first message triggers `POST /conversations`. FastAPI generates a new thread ID and saves it with your verified user ID and the chat title. Streamlit does not pick or claim an existing thread ID.
4. **Send a message:** the chat endpoint verifies that the thread belongs to you before starting the graph or response stream. LangGraph saves messages in its existing checkpoint tables under that thread ID.
5. **Reopen a chat:** `GET /conversations/{thread_id}` checks ownership, then loads user/assistant messages and file metadata from the latest root checkpoint. Internal tool messages are not displayed as chat replies.
6. **Upload a PDF:** the backend checks ownership first. It saves PDFs under generated user/thread/file-ID paths, so equal filenames cannot overwrite another user's file. PDFs are limited to 10 MB; parsing/embedding runs off the async event loop.
7. **Return later:** refresh the page or sign out, sign in again, and your chat list is fetched from Neon. Select a chat to continue it. Login itself is still stored in Streamlit session memory, so page refresh requires signing in again; the saved chats survive this.

#### The ownership table

| Column | Easy meaning |
|---|---|
| `thread_id` | Unique chat ID, also used by LangGraph |
| `user_id` | Verified Supabase ID of the person who owns the chat |
| `title` | Sidebar label, initially taken from the first message |
| `created_at` | When the chat was created |
| `updated_at` | Most recent chat/upload request activity |

The owner ID comes from authentication. It is not an email address, password, or login token. Supabase is a separate database service, so this table has no cross-database foreign key to Supabase's `auth.users`.

| Endpoint | Job |
|---|---|
| `POST /conversations` | Create an owned chat; body contains only `title` |
| `GET /conversations` | List the signed-in user's chats |
| `GET /conversations/{thread_id}` | Load an owned chat's messages and file metadata |
| `POST /chat/` and `POST /chat/stream` | Continue an owned chat |
| `POST /files/upload` | Add a PDF to an owned chat |

All these endpoints require a Bearer token. Missing/invalid login returns 401. A nonexistent or different user's thread returns 404, without revealing who owns it.

#### How a new user gets a fresh workspace

Suppose Eshan has saved chats, and a new user signs in as Priya:

```text
Supabase verifies Priya's token → FastAPI gets Priya's user ID
                                      ↓
Look for conversations owned by Priya
                                      ↓
No conversations found → display an empty sidebar and welcome screen
                                      ↓
Priya starts a chat → create a new thread owned by Priya
```

Eshan's data stays saved. We do not erase the database or rebuild the agents for each person. We select the right conversations by owner, and each chat has its own LangGraph thread ID.

| Who signs in? | Current behavior |
|---|---|
| A new user with no chats | Empty personal workspace |
| A returning user | Their saved conversation list; selecting a chat loads its messages |
| A different user on the same browser | Clear the previous display and load only the new user's chats |

#### Where the data lives

| Place | What it stores |
|---|---|
| Supabase Auth | User accounts and login sessions |
| Neon `conversations` table | Chat ownership, titles, thread IDs, and timestamps |
| Neon LangGraph checkpoint tables (already used) | Messages and saved graph state for each thread |
| Streamlit dictionary | Temporary chats/messages/files shown in the current session |
| Local uploads and Chroma | PDF files and embeddings; durable document storage still needs work |

Checkpoint tables are managed by LangGraph. The ownership table sits alongside them; we do not replace checkpoints. Older chats created before this table have no owner record. They are preserved but unavailable through the API until an explicit ownership migration is agreed; logging in never automatically claims them.

#### What still comes later

- Keep login across browser refreshes with appropriate session storage.
- Move local PDFs and Chroma to durable hosting storage; restoring file metadata from Neon does not restore a lost vector store or PDF.
- Add an isolated coding execution sandbox. The API server currently runs neither user Python nor shell test commands.
- Decide whether to migrate any older unowned chats to a particular verified account.

#### Supabase connection settings

Set these in the project-root `.env`. When deploying, provide them to both FastAPI and Streamlit through their host environment/secrets settings:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_PUBLISHABLE_KEY=your-publishable-key
```

`GET /auth/me` accepts `Authorization: Bearer <user-access-token>`. FastAPI
asks Supabase Auth to verify that token and returns the user's `id` and `email`.
The publishable key is application configuration; it is not a user access token.
Missing or rejected tokens return 401. Configuration or provider availability
problems return 503.

Keep the backend running while testing login. The frontend defaults to
`http://127.0.0.1:8001`; set `RYUJIN_API_URL` to the correct backend URL when hosting it.
In Supabase Authentication URL Configuration, set Site URL to the Streamlit app
URL (normally `http://localhost:8501` for local development) so confirmation links
return to the right page. Confirm the email, then sign in using the form.

Supabase's default email sender is for testing and restricts delivery to project
team addresses. Public signup confirmation needs custom SMTP configuration:
[Supabase email setup](https://supabase.com/docs/guides/auth/auth-smtp).
The form explains confirmation, invalid-password, email-delivery and rate-limit errors.

Both the login screen and backend ownership checks are implemented. Restart the
backend after updating; startup creates the ownership table/index automatically.
Deploy the frontend and backend together, because chat creation now goes through
the authenticated conversation endpoint instead of using a frontend-generated ID.

Run the authentication and UI tests with `python -m unittest discover -s tests -p "test*.py"`.
The default tests simulate Supabase and storage responses; the live database test
is skipped unless explicitly enabled. To run it in PowerShell:

```powershell
$env:RYUJIN_DATABASE_TESTS = "1"
python -m unittest discover -s tests -p "test_database_conversations.py" -v
Remove-Item Env:RYUJIN_DATABASE_TESTS
```

This opt-in test uses `DATABASE_URL`, creates temporary chats for two synthetic
owner IDs, checks saved messages/files and cross-user denial, and removes only its
own random test IDs. It never creates Supabase users or runs the models.

The new dragon logo is `frontend/assets/ryujin-logo.png`, used by the login page,
sidebar, assistant avatar and browser icon. The original `logo.png` is retained.
Generation prompts are recorded in `frontend/assets/logo-generation.txt`.

The core chat, agent workflows, PDF retrieval, and persistence paths are implemented. The project is still under active development; the UI, agent feedback, error handling, and setup documentation can continue to improve.

## Longer-term direction

- Make agent activity and research sources clearer in the chat interface.
- Improve document handling and answer citations.
- Expand testing, configuration, and deployment support.
- Continue developing Ryujin as a practical assistant for research, coding, and document understanding.
