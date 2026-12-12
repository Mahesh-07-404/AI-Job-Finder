"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bell, Check, Clipboard, Download, FilePenLine, Plus } from "lucide-react";
import type { ApplicationStatus, DraftVersion } from "../lib/hiring-client";
import { date, errorText, identifier, label, type Capabilities, type Profile, type WorkspaceClient } from "../lib/workspace";
import { Badge, Button, Card, Empty, ErrorMessage, Loading } from "./ui";
import { RunProgress } from "./research";

function RecordInput({ value, onChange, text }: { value: string; onChange: (value: string) => void; text: string }) {
  return <label className="field">{text}<input placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" value={value} onChange={(event) => onChange(event.target.value)} /></label>;
}

export function Candidate({ client, profile, setProfile, caps }: { client: WorkspaceClient; profile: string; setProfile: (value: string) => void; caps: Capabilities }) {
  const cache = useQueryClient();
  const [lookup, setLookup] = useState(profile);
  const [existing, setExisting] = useState<Profile["profile"] | null>(null);
  const [name, setName] = useState("");
  const [skills, setSkills] = useState("");
  const [titles, setTitles] = useState("");
  const [consent, setConsent] = useState(false);
  const [schedule, setSchedule] = useState(false);
  const [notifications, setNotifications] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const load = useMutation({ mutationFn: () => client.profile(identifier.parse(lookup.trim())), onSuccess: (data) => {
    setExisting(data.profile); setProfile(data.profile.id); setName(data.profile.preferred_name ?? "");
    setSkills(data.profile.skills.map((skill) => skill.name).join(", "));
    setTitles(data.profile.preferences?.titles.join(", ") ?? "");
    setConsent(true); setSchedule(data.scheduled_discovery); setNotifications(data.in_app_notifications);
  }});
  const save = useMutation({ mutationFn: () => {
    const id = profile || crypto.randomUUID();
    const list = (value: string) => value.split(",").map((item) => item.trim()).filter(Boolean).slice(0, 30);
    const payload: Profile = { profile: { ...existing, id, preferred_name: name.trim() || null, skills: list(skills).map((name) => existing?.skills.find((skill) => skill.name.toLowerCase() === name.toLowerCase()) ?? { name }), preferences: { ...existing?.preferences, titles: list(titles) } }, consent: true, in_app_notifications: notifications, scheduled_discovery: schedule };
    return client.saveProfile(payload);
  }, onSuccess: ({ profile }) => { setExisting(profile); setProfile(profile.id); setLookup(profile.id); }});
  const remove = useMutation({ mutationFn: () => client.removeProfile(profile), onSuccess: () => { setExisting(null); setProfile(""); setLookup(""); setName(""); setSkills(""); setTitles(""); setConsent(false); setSchedule(false); setNotifications(false); setDeleting(false); cache.clear(); } });
  if (!caps.candidate_profiles) return <Empty title="Candidate profiles are disabled" />;
  return <div className="research-layout"><div className="stack"><Card>
    <div className="card-title"><h2>Candidate profile</h2><p>Only skills you confirm here can be used in drafts.</p></div>
    <form className="stack" onSubmit={(event) => {event.preventDefault(); if (consent) save.mutate();}}>
      <label className="field">Preferred name<input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} placeholder="Optional" /></label>
      <label className="field">Confirmed skills<textarea rows={4} value={skills} onChange={(event) => setSkills(event.target.value)} maxLength={3000} placeholder="Python, SQL, data analysis" /></label>
      <label className="field">Discovery title keywords<input value={titles} onChange={(event) => setTitles(event.target.value)} maxLength={500} placeholder="Engineer, analyst" /></label>
      <label className="checkbox"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />I consent to processing this profile for career intelligence.</label>
      <label className="checkbox"><input type="checkbox" checked={schedule} onChange={(event) => setSchedule(event.target.checked)} />Enable scheduled discovery</label>
      <label className="checkbox"><input type="checkbox" checked={notifications} onChange={(event) => setNotifications(event.target.checked)} />Show in-app alerts</label>
      <div className="action-line"><Button disabled={!consent || save.isPending || Boolean(profile && existing?.id !== profile)}>Save profile</Button></div>
      {save.error && <ErrorMessage>{errorText(save.error)}</ErrorMessage>}
      {save.isSuccess && <p className="success" role="status"><Check size={16} aria-hidden />Profile saved</p>}
    </form></Card></div><aside className="stack"><Card className="stack"><h2>Open saved profile</h2><RecordInput value={lookup} onChange={setLookup} text="Profile ID" /><Button variant="secondary" onClick={() => load.mutate()} disabled={!identifier.safeParse(lookup.trim()).success || load.isPending}>Load profile</Button>{load.error && <ErrorMessage>{errorText(load.error)}</ErrorMessage>}</Card>
    {profile && <Card className="stack"><h2>Profile privacy</h2><p>Deleting the profile removes its derived artifacts and alerts.</p>{deleting ? <><Button variant="secondary" disabled={remove.isPending} onClick={() => remove.mutate()}>Confirm delete profile</Button><Button variant="ghost" onClick={() => setDeleting(false)}>Keep profile</Button></> : <Button variant="secondary" onClick={() => setDeleting(true)}>Delete profile</Button>}{remove.error && <ErrorMessage>{errorText(remove.error)}</ErrorMessage>}</Card>}
  </aside></div>;
}

export function Discovery({ client, caps, profile, draft = false }: { client: WorkspaceClient; caps: Capabilities; profile: string; draft?: boolean }) {
  const [subject, setSubject] = useState("");
  const [kind, setKind] = useState<"matches" | "drafts" | "discovery">(draft ? "drafts" : "discovery");
  const [run, setRun] = useState("");
  const sources = useQuery({ queryKey: ["source-boards"], queryFn: () => client.sources(), enabled: Boolean(caps.discovery && kind === "discovery"), retry: false });
  const submit = useMutation({ mutationFn: () => client.career(profile, kind, subject), onSuccess: (value) => setRun(value.run_id) });
  const result = useQuery({ queryKey: ["career-artifact", run], queryFn: () => client.artifact(run), enabled: false });
  const data = result.data?.result;
  const allowed = kind === "matches" ? caps.matching : kind === "drafts" ? caps.drafts : caps.discovery;
  return <div className="stack"><Card className="stack"><div><h2>{draft ? "Generate a draft" : "Discover and match"}</h2><p>{draft ? "Create a reviewable draft for a saved vacancy." : "Find opportunities on an approved board or match a saved job."}</p></div>
    {!draft && <label className="field">Action<select value={kind} onChange={(event) => {setKind(event.target.value === "matches" ? "matches" : "discovery"); setSubject("");}}><option value="discovery">Discover on an approved board</option><option value="matches">Match a saved vacancy</option></select></label>}
    {kind === "discovery" && Object.keys(sources.data ?? {}).length > 0 ? <label className="field">Approved board<select value={subject} onChange={(event) => setSubject(event.target.value)}><option value="">Choose a board</option>{Object.entries(sources.data!).map(([id, value]) => <option value={id} key={id}>{value}</option>)}</select></label> : <RecordInput value={subject} onChange={setSubject} text={kind === "discovery" ? "Approved source ID" : "Saved vacancy ID"} />}
    {!profile ? <p className="notice">Save or open a candidate profile before starting.</p> : !allowed ? <p className="notice">This capability is disabled.</p> : null}
    <div className="action-line"><Button disabled={!profile || !allowed || !identifier.safeParse(subject).success || submit.isPending} onClick={() => submit.mutate()}>{draft ? "Generate draft" : "Start run"}<ArrowUpRight size={16} aria-hidden /></Button></div>
    {submit.error && <ErrorMessage>{errorText(submit.error)}</ErrorMessage>}
    {run && <><RunProgress client={client} kind="career" id={run} /><Button variant="secondary" onClick={() => result.refetch()}>Load result</Button></>}
    {result.error && <ErrorMessage>{errorText(result.error)}</ErrorMessage>}
    {data && kind === "matches" && <div className="result-summary"><h3>Skill match</h3><p>{typeof data.score === "number" ? `${data.score}% explicit skill overlap` : "Insufficient skill requirements to score"}</p><p>{typeof data.eligibility === "string" ? label(data.eligibility) : ""}</p>{Array.isArray(data.skill_gaps) && data.skill_gaps.length > 0 && <ul>{data.skill_gaps.filter((item): item is string => typeof item === "string").map((item) => <li key={item}>{item}</li>)}</ul>}</div>}
    {data && kind === "discovery" && <div className="result-summary"><h3>Opportunities</h3>{Array.isArray(data.opportunities) && data.opportunities.length ? <ul>{data.opportunities.filter((item): item is string => typeof item === "string").map((item) => <li key={item}>{item}</li>)}</ul> : <p>No vacancy met these preferences.</p>}</div>}
    {data && draft && <p role="status" className="success"><Check size={16} aria-hidden />Draft saved. Refresh the draft list to review it.</p>}
  </Card></div>;
}

export function Notifications({ client, profile, caps }: { client: WorkspaceClient; profile: string; caps: Capabilities }) {
  const query = useQuery({ queryKey: ["notices", profile], queryFn: () => client.notices(profile), enabled: Boolean(profile && caps.notifications) });
  const read = useMutation({ mutationFn: (job: string) => client.markRead(profile, job), onSuccess: () => query.refetch() });
  return <Card><div className="card-title"><h2>Discovery alerts</h2><p>New opportunities that matched your saved preferences.</p></div>{query.isLoading ? <Loading /> : query.error ? <ErrorMessage>{errorText(query.error)}</ErrorMessage> : query.data?.length ? <ul className="rows">{query.data.map((item) => <li className="list-row" key={item.job_id}><Bell size={18} aria-hidden /><div><strong>Matching vacancy</strong><p>{date(item.created_at)} · {item.job_id}</p></div>{item.read_at ? <Badge>Read</Badge> : <Button variant="secondary" onClick={() => read.mutate(item.job_id)}>Mark read</Button>}</li>)}</ul> : <Empty title="No alerts">{!profile ? "Open a candidate profile to check its alerts." : "Matching opportunities appear here when in-app alerts are enabled."}</Empty>}{read.error && <ErrorMessage>{errorText(read.error)}</ErrorMessage>}</Card>;
}

const stages: ApplicationStatus[] = ["saved", "research_completed", "draft_prepared", "applied_manually", "response_received", "interview_scheduled", "rejected", "offer_received", "withdrawn"];
export function Applications({ client, profile }: { client: WorkspaceClient; profile: string }) {
  const [job, setJob] = useState("");
  const list = useQuery({ queryKey: ["applications"], queryFn: () => client.applications() });
  const create = useMutation({ mutationFn: () => client.saveApplication(identifier.parse(job)), onSuccess: () => {setJob(""); return list.refetch();} });
  const update = useMutation({ mutationFn: ({ id, previous, next }: { id: string; previous: ApplicationStatus; next: ApplicationStatus }) => client.setStatus(id, previous, next), onSuccess: () => list.refetch() });
  const followup = useMutation({ mutationFn: async (id: string) => {const check = await client.followUpReady(id); if (!check.available) return label(check.reason); await client.followUp(id, profile, crypto.randomUUID()); return "Follow-up draft saved."; } });
  return <div className="stack"><Card className="stack"><h2>Track an application</h2><RecordInput value={job} onChange={setJob} text="Saved vacancy ID" /><div><Button disabled={!identifier.safeParse(job).success || create.isPending} onClick={() => create.mutate()}><Plus size={16} aria-hidden />Save vacancy</Button></div>{create.error && <ErrorMessage>{errorText(create.error)}</ErrorMessage>}</Card><Card><div className="card-title"><h2>Application history</h2><p>Record progress after taking action yourself.</p></div>{list.isLoading ? <Loading /> : list.error ? <ErrorMessage>{errorText(list.error)}</ErrorMessage> : list.data?.length ? <ul className="rows">{list.data.map((item) => <li key={item.id} className="list-row"><div><strong>{label(item.status)}</strong><p>{date(item.updated_at)} · {item.job_id}</p></div><label className="field"><span className="sr-only">Application status for {item.job_id}</span><select value={item.status} disabled={update.isPending} onChange={(event) => update.mutate({ id: item.id, previous: item.status, next: event.target.value as ApplicationStatus })}>{stages.map((stage) => <option key={stage} value={stage}>{label(stage)}</option>)}</select></label>{profile && <Button variant="secondary" onClick={() => followup.mutate(item.id)} disabled={followup.isPending}>Follow-up draft</Button>}</li>)}</ul> : <Empty title="No applications tracked" />}{followup.data && <p className="notice" role="status">{followup.data}</p>}{(update.error || followup.error) && <ErrorMessage>{errorText(update.error ?? followup.error)}</ErrorMessage>}</Card></div>;
}

export function Drafts({ client, profile, caps }: { client: WorkspaceClient; profile: string; caps: Capabilities }) {
  const [selected, setSelected] = useState<DraftVersion | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [feedback, setFeedback] = useState("");
  const list = useQuery({ queryKey: ["drafts"], queryFn: () => client.drafts() });
  const edit = useMutation({ mutationFn: () => client.editDraft(selected!.draft.id, selected!.draft.revision, subject.trim() || null, body), onSuccess: (draft) => {setSelected(draft); return list.refetch();} });
  const archive = useMutation({ mutationFn: () => client.archive(selected!.draft.id, selected!.draft.revision, !selected!.archived), onSuccess: () => {setSelected(null); return list.refetch();} });
  return <div className="research-layout"><div className="stack"><Card><div className="split card-title"><div><h2>Saved drafts</h2><p>Review and edit before using a draft.</p></div><Button variant="secondary" onClick={() => list.refetch()}>Refresh</Button></div>{list.isLoading ? <Loading /> : list.error ? <ErrorMessage>{errorText(list.error)}</ErrorMessage> : list.data?.length ? <ul className="rows">{list.data.map((item) => <li key={item.draft.id} className="list-row"><FilePenLine size={17} aria-hidden /><div><strong>{item.draft.subject || "Untitled draft"}</strong><p>{label(item.draft.draft_type)} · Revision {item.draft.revision}</p></div>{item.archived && <Badge>Archived</Badge>}<Button variant="secondary" onClick={() => {setSelected(item); setSubject(item.draft.subject ?? ""); setBody(item.draft.body); setFeedback("");}}>Open</Button></li>)}</ul> : <Empty title="No drafts saved" />}</Card>
    {selected && <Card className="stack"><div className="split"><h2>Edit draft</h2><Badge>Revision {selected.draft.revision}</Badge></div><label className="field">Subject<input value={subject} maxLength={200} onChange={(event) => setSubject(event.target.value)} readOnly={selected.archived} /></label><label className="field">Draft body<textarea rows={10} maxLength={12000} value={body} onChange={(event) => setBody(event.target.value)} readOnly={selected.archived} /></label><div className="inline-form"><Button onClick={() => edit.mutate()} disabled={!body.trim() || selected.archived || edit.isPending}>Save revision</Button><Button variant="secondary" onClick={async () => {try {await navigator.clipboard.writeText([subject, body].filter(Boolean).join("\n\n")); setFeedback("Draft copied.");} catch {setFeedback("Clipboard unavailable. Select and copy the draft text.");}}}><Clipboard size={16} aria-hidden />Copy</Button><Button variant="secondary" onClick={async () => {try {
      const blob = await client.exportDraft(selected.draft.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = "draft.txt"; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setFeedback("Saved revision exported.");
    } catch (error) {setFeedback(errorText(error));}}}><Download size={16} aria-hidden />Export saved draft</Button><Button variant="ghost" onClick={() => archive.mutate()}>{selected.archived ? "Restore" : "Archive"}</Button></div>{feedback && <p role="status">{feedback}</p>}{(edit.error || archive.error) && <ErrorMessage>{errorText(edit.error ?? archive.error)}</ErrorMessage>}</Card>}
  </div><Discovery client={client} caps={caps} profile={profile} draft /></div>;
}
