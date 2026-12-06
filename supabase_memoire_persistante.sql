-- DarkCodex persistent memory (SQLite local + Supabase cloud)
-- Apply once in the Supabase SQL Editor. No Storage bucket or vector extension required.
-- All tables are service-role only; the public/anon key receives no policies.

create table if not exists public.dc_conversations (
    user_id uuid not null references auth.users(id) on delete cascade,
    id uuid not null,
    title text not null default 'Nouvelle conversation',
    device_id text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (user_id, id)
);

create table if not exists public.dc_messages (
    user_id uuid not null,
    id uuid not null,
    conversation_id uuid not null,
    role text not null check (role in ('user', 'assistant', 'system', 'tool')),
    content text not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (user_id, id),
    constraint dc_messages_conversation_fk
      foreign key (user_id, conversation_id)
      references public.dc_conversations(user_id, id) on delete cascade
);

create table if not exists public.dc_memories (
    user_id uuid not null references auth.users(id) on delete cascade,
    id uuid not null,
    category text not null default 'general',
    content text not null,
    importance smallint not null default 3 check (importance between 1 and 5),
    source_conversation_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (user_id, id)
);

create index if not exists dc_conversations_updated_idx
    on public.dc_conversations (user_id, updated_at desc);
create index if not exists dc_messages_conversation_created_idx
    on public.dc_messages (user_id, conversation_id, created_at desc);
create index if not exists dc_messages_updated_idx
    on public.dc_messages (user_id, updated_at desc);
create index if not exists dc_memories_category_importance_idx
    on public.dc_memories (user_id, category, importance desc);
create index if not exists dc_memories_updated_idx
    on public.dc_memories (user_id, updated_at desc);

alter table public.dc_conversations enable row level security;
alter table public.dc_messages enable row level security;
alter table public.dc_memories enable row level security;

comment on table public.dc_conversations is
  'DarkCodex conversation metadata; accessed only by the authenticated application server.';
comment on table public.dc_messages is
  'DarkCodex conversation messages; accessed only by the authenticated application server.';
comment on table public.dc_memories is
  'Curated long-term memories for DarkCodex; accessed only by the authenticated application server.';
