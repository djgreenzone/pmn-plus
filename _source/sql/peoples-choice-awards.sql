-- People's Choice Awards schema. ALREADY APPLIED to the live pmn-plus Supabase
-- project (zacfssfjlmixnqhjuoed) on 2026-12-15. Kept here for the record / other envs.
-- Tables: pca_nominations, pca_votes. Functions (service-role only, mirror fan_vote_*):
--   pca_nominate_cast  — upsert a nomination; duplicates (same category + normalized
--                        artist/title) are blocked and just bump nominations_count.
--   pca_vote_cast      — one vote per email per category; nomination must be 'verified'.
--   pca_board          — verified entries for one category with live vote counts.

create table if not exists public.pca_nominations (
  id uuid primary key default gen_random_uuid(),
  category text not null check (category in ('song','video')),
  artist text not null,
  title text not null,
  norm text not null,
  release_year int,
  source text,
  source_url text,
  artwork_url text,
  status text not null default 'pending' check (status in ('pending','verified','rejected')),
  nominations_count int not null default 1,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (category, norm)
);
create index if not exists pca_nominations_cat_status on public.pca_nominations (category, status);

create table if not exists public.pca_votes (
  id bigint generated always as identity primary key,
  category text not null check (category in ('song','video')),
  nomination_id uuid not null references public.pca_nominations(id) on delete cascade,
  email_hash text not null,
  voter text,
  ip_hash text,
  created_at timestamptz not null default now(),
  unique (category, email_hash)
);
create index if not exists pca_votes_nom on public.pca_votes (nomination_id);

alter table public.pca_nominations enable row level security;
alter table public.pca_votes enable row level security;

create or replace function public.pca_nominate_cast(
  p_category text, p_artist text, p_title text, p_norm text,
  p_release_year int, p_source text, p_source_url text, p_artwork_url text, p_status text
) returns json language plpgsql security definer set search_path = public as $$
declare v_id uuid; v_new boolean := false;
begin
  select id into v_id from pca_nominations where category = p_category and norm = p_norm limit 1;
  if v_id is not null then
    update pca_nominations set nominations_count = nominations_count + 1, updated_at = now() where id = v_id;
  else
    insert into pca_nominations(category, artist, title, norm, release_year, source, source_url, artwork_url, status)
      values (p_category, p_artist, p_title, p_norm, p_release_year, p_source, p_source_url, p_artwork_url, coalesce(p_status,'pending'))
      returning id into v_id;
    v_new := true;
  end if;
  return json_build_object('status', case when v_new then 'ok' else 'exists' end, 'id', v_id);
end $$;

create or replace function public.pca_vote_cast(
  p_category text, p_nomination_id uuid, p_email_hash text, p_voter text, p_ip text
) returns json language plpgsql security definer set search_path = public as $$
declare v_status text;
begin
  select status into v_status from pca_nominations where id = p_nomination_id and category = p_category;
  if v_status is null or v_status <> 'verified' then return json_build_object('status','invalid'); end if;
  if exists (select 1 from pca_votes where category = p_category and email_hash = p_email_hash) then
    return json_build_object('status','already');
  end if;
  begin
    insert into pca_votes(category, nomination_id, email_hash, voter, ip_hash)
      values (p_category, p_nomination_id, p_email_hash, p_voter, p_ip);
  exception when unique_violation then
    return json_build_object('status','already');
  end;
  return json_build_object('status','ok');
end $$;

create or replace function public.pca_board(p_category text)
returns json language sql security definer set search_path = public as $$
  select coalesce(json_agg(row order by votes desc, cnt desc, created_at asc), '[]'::json)
  from (
    select coalesce(v.c,0) as votes, n.nominations_count as cnt, n.created_at,
           json_build_object('id',n.id,'artist',n.artist,'title',n.title,
             'artwork_url',n.artwork_url,'source_url',n.source_url,'votes',coalesce(v.c,0)) as row
    from pca_nominations n
    left join (select nomination_id, count(*) c from pca_votes group by nomination_id) v on v.nomination_id = n.id
    where n.category = p_category and n.status = 'verified'
  ) s;
$$;

revoke all on function public.pca_nominate_cast(text,text,text,text,int,text,text,text,text) from public, anon, authenticated;
revoke all on function public.pca_vote_cast(text,uuid,text,text,text) from public, anon, authenticated;
revoke all on function public.pca_board(text) from public, anon, authenticated;
grant execute on function public.pca_nominate_cast(text,text,text,text,int,text,text,text,text) to service_role;
grant execute on function public.pca_vote_cast(text,uuid,text,text,text) to service_role;
grant execute on function public.pca_board(text) to service_role;
