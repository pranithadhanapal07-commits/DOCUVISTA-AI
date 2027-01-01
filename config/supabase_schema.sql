-- DOCUVISTA AI — Production Supabase / PostgreSQL Schema with Row Level Security
-- Apply in Supabase SQL Editor or via Supabase CLI migration.
-- Mirrors backend/db.py (SQLite) 1:1 for seamless migration between local SQLite and Supabase.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Profiles (extends auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL DEFAULT 'User',
    email TEXT UNIQUE NOT NULL,
    role_type TEXT NOT NULL DEFAULT 'General Public'
        CHECK (role_type IN ('Student', 'College Administrator', 'Government User', 'Employee', 'Small Business', 'General Public')),
    preferred_language TEXT NOT NULL DEFAULT 'English',
    organization TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Documents
CREATE TABLE IF NOT EXISTS public.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    original_file_name TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_ext TEXT NOT NULL,
    file_size BIGINT NOT NULL CHECK (file_size >= 0),
    sha256_hash TEXT NOT NULL,
    storage_path TEXT,
    category TEXT NOT NULL DEFAULT 'General',
    status TEXT NOT NULL DEFAULT 'uploaded'
        CHECK (status IN ('uploaded', 'processing', 'completed', 'completed_with_errors', 'failed')),
    page_count INTEGER NOT NULL DEFAULT 1 CHECK (page_count >= 0),
    word_count INTEGER NOT NULL DEFAULT 0 CHECK (word_count >= 0),
    char_count INTEGER NOT NULL DEFAULT 0 CHECK (char_count >= 0),
    full_text TEXT NOT NULL DEFAULT '',
    processing_engine TEXT NOT NULL DEFAULT 'local_evidence_engine',
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_user_created ON public.documents (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_user_hash ON public.documents (user_id, sha256_hash);
CREATE INDEX IF NOT EXISTS idx_documents_category ON public.documents (user_id, category);

-- 3. Document Pages (page-exact RuleTrace source storage)
CREATE TABLE IF NOT EXISTS public.document_pages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL CHECK (page_number >= 1),
    text_content TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT 'text',
    UNIQUE (document_id, page_number)
);

CREATE INDEX IF NOT EXISTS idx_document_pages_doc ON public.document_pages (document_id, page_number);

-- 4. Document Analyses (structured intelligence results per language)
CREATE TABLE IF NOT EXISTS public.document_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    target_language TEXT NOT NULL DEFAULT 'English',
    engine_used TEXT NOT NULL DEFAULT 'local_evidence_engine',
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    entities_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    simple_explanations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    clauses_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    deadlines_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    risks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    decision_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    translation_text TEXT NOT NULL DEFAULT '',
    translation_mode TEXT NOT NULL DEFAULT 'original',
    risk_high_count INTEGER NOT NULL DEFAULT 0,
    risk_medium_count INTEGER NOT NULL DEFAULT 0,
    risk_low_count INTEGER NOT NULL DEFAULT 0,
    errors_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, target_language)
);

CREATE INDEX IF NOT EXISTS idx_analyses_doc ON public.document_analyses (document_id);

-- 5. RuleTrace Evidence Items
CREATE TABLE IF NOT EXISTS public.ruletrace_evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    label TEXT NOT NULL,
    extracted_value TEXT NOT NULL,
    source_quote TEXT NOT NULL,
    page_number INTEGER NOT NULL CHECK (page_number >= 1),
    start_offset INTEGER,
    end_offset INTEGER,
    confidence NUMERIC(4,3) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    confidence_label TEXT NOT NULL,
    explanation TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ruletrace_doc ON public.ruletrace_evidence (document_id, page_number);

-- 6. AI Document Chat Messages
CREATE TABLE IF NOT EXISTS public.chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    citations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    follow_ups_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    grounded BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_doc_created ON public.chat_messages (document_id, created_at ASC);

-- 7. Checklists (AI-generated + user-interactive action items)
CREATE TABLE IF NOT EXISTS public.checklists (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    due_date TEXT,
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('high', 'medium', 'low')),
    page_number INTEGER,
    is_done BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_checklists_doc ON public.checklists (document_id);

-- 8. Document Comparisons
CREATE TABLE IF NOT EXISTS public.comparisons (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    doc_a_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    doc_b_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_comparisons_user ON public.comparisons (user_id, created_at DESC);

-- 9. Activity Logs
CREATE TABLE IF NOT EXISTS public.activity_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    document_id UUID REFERENCES public.documents(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_activity_user_created ON public.activity_logs (user_id, created_at DESC);

-- =========================================================
-- ROW LEVEL SECURITY (RLS) — Strict user isolation
-- =========================================================

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_analyses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ruletrace_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.checklists ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.comparisons ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.activity_logs ENABLE ROW LEVEL SECURITY;

-- Profiles policies
CREATE POLICY profiles_select_own ON public.profiles FOR SELECT USING ((SELECT auth.uid()) = id);
CREATE POLICY profiles_insert_own ON public.profiles FOR INSERT WITH CHECK ((SELECT auth.uid()) = id);
CREATE POLICY profiles_update_own ON public.profiles FOR UPDATE USING ((SELECT auth.uid()) = id) WITH CHECK ((SELECT auth.uid()) = id);

-- Generic user-owned policies
CREATE POLICY documents_own ON public.documents FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY document_pages_own ON public.document_pages FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY document_analyses_own ON public.document_analyses FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY ruletrace_evidence_own ON public.ruletrace_evidence FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY chat_messages_own ON public.chat_messages FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY checklists_own ON public.checklists FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY comparisons_own ON public.comparisons FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);
CREATE POLICY activity_logs_own ON public.activity_logs FOR ALL USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id);

-- Updated-at trigger
CREATE OR REPLACE FUNCTION public.touch_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_profiles_updated ON public.profiles;
CREATE TRIGGER trg_profiles_updated BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

DROP TRIGGER IF EXISTS trg_documents_updated ON public.documents;
CREATE TRIGGER trg_documents_updated BEFORE UPDATE ON public.documents
    FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

-- Storage bucket policies (create private bucket `docuvista-documents` first in Supabase Dashboard)
-- INSERT INTO storage.buckets (id, name, public) VALUES ('docuvista-documents', 'docuvista-documents', false) ON CONFLICT DO NOTHING;
CREATE POLICY docuvista_storage_select ON storage.objects FOR SELECT
    USING (bucket_id = 'docuvista-documents' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);
CREATE POLICY docuvista_storage_insert ON storage.objects FOR INSERT
    WITH CHECK (bucket_id = 'docuvista-documents' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);
CREATE POLICY docuvista_storage_delete ON storage.objects FOR DELETE
    USING (bucket_id = 'docuvista-documents' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);
