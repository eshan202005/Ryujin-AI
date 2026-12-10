-- Supabase stores identity; this Neon table records who owns each chat.
-- No foreign key to auth.users: Supabase Auth lives in a different database.
CREATE TABLE IF NOT EXISTS public.conversations (
    thread_id UUID PRIMARY KEY,
    user_id UUID NOT NULL,
    title TEXT NOT NULL DEFAULT 'New Chat'
        CHECK (char_length(title) BETWEEN 1 AND 120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS conversations_user_updated_idx
    ON public.conversations (user_id, updated_at DESC);
