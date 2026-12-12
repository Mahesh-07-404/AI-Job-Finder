"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { ApiError } from "../lib/hiring-client";
import { ArrowRight, ChevronRight, FileText, Globe, Link2, ScanSearch, ShieldCheck } from "lucide-react";
import { date, errorText, identifier, initial, label, usableUrl, type Capabilities, type WorkspaceClient } from "../lib/workspace";
import { Badge, Button, Card, Empty, ErrorMessage, ExternalLink, Loading } from "./ui";

export function RunProgress({ client, kind, id, onCancel }: { client: WorkspaceClient; kind: "analysis" | "contact" | "career"; id: string; onCancel?: () => void }) {
  const query = useQuery({
    queryKey: ["progress", kind, id],
    queryFn: () => client.researchProgress(kind, id),
    refetchInterval: ({ state }) => {
      const data = state.data;
      return state.error || (data && data.pending === 0 && data.active_steps.length === 0) ? false : 1200;
    },
  });
  if (query.error) return <ErrorMessage>{errorText(query.error)}</ErrorMessage>;
  if (!query.data) return <Loading>Checking run status</Loading>;
  const progress = query.data;
  return <div className="progress-box">
    <div className="split"><strong>{progress.message}</strong><span>{progress.percent}%</span></div>
    <progress value={progress.percent} max={100} aria-label="Run progress" />
    <div className="split"><span>{progress.active_steps.map(label).join(", ") || (progress.failed ? "A step failed" : "Workflow status")}</span>{onCancel && progress.percent < 100 && <Button variant="ghost" onClick={onCancel}>Cancel run</Button>}</div>
  </div>;
}

export function Research({ client, caps, onReport }: { client: WorkspaceClient | null; caps?: Capabilities; onReport: (id: string) => void }) {
  const [mode, setMode] = useState<"url" | "description">("url");
  const [run, setRun] = useState("");
  const [lookup, setLookup] = useState("");
  const [error, setError] = useState("");
  const { register, handleSubmit, setValue } = useForm<{ posting: string }>();
  const analyze = useMutation({
    mutationFn: (posting: string) => client!.analyze(mode === "url" ? { url: posting } : { description: posting }),
    onSuccess: (data) => setRun(data.run_id),
  });
  const progress = useQuery({ queryKey: ["progress", "analysis", run], queryFn: () => client!.researchProgress("analysis", run), enabled: Boolean(client && run) });
  const result = useQuery({ queryKey: ["analysis", run], queryFn: () => client!.analysis(run), enabled: Boolean(progress.data && progress.data.pending === 0 && progress.data.active_steps.length === 0) });
  const listing = result.data?.job;
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => client!.jobs(), enabled: Boolean(caps?.job_analysis) });
  const contact = useMutation({
    mutationFn: (id: string) => client!.contactRun(id),
    onSuccess: ({ run_id }) => onReport(run_id),
  });
  const cancel = useMutation({ mutationFn: () => client!.cancel(run), onSuccess: () => progress.refetch() });
  return <div className="research-layout">
    <div className="stack">
      <Card className="research-card">
        <div className="card-heading"><span className="feature-icon"><ScanSearch size={21} aria-hidden /></span><div><h2>Analyze a job</h2><p>Start with a vacancy link or paste the job posting.</p></div></div>
        <div className="segmented" role="group" aria-label="Input type">
          <Button type="button" variant={mode === "url" ? "secondary" : "ghost"} aria-pressed={mode === "url"} onClick={() => {setMode("url"); setValue("posting", ""); setError("");}}><Link2 size={16} aria-hidden /> Job URL</Button>
          <Button type="button" variant={mode === "description" ? "secondary" : "ghost"} aria-pressed={mode === "description"} onClick={() => {setMode("description"); setValue("posting", ""); setError("");}}><FileText size={16} aria-hidden /> Job description</Button>
        </div>
        <form className="stack compact" onSubmit={handleSubmit(({ posting }) => {
          const value = posting?.trim();
          if (!value || (mode === "url" && !usableUrl(value))) {
            setError(mode === "url" ? "Enter a valid HTTP or HTTPS job URL." : "Paste a job description.");
            return;
          }
          if (!client || !caps?.job_analysis) {
            setError(client ? "Job analysis is unavailable in this workspace mode." : "Sign in to start a research run.");
            return;
          }
          setError("");
          analyze.mutate(value);
        })}>
          <label htmlFor="posting">{mode === "url" ? "Job posting URL" : "Job posting text"}</label>
          {mode === "url" ? <div className="input-with-icon"><Globe size={17} aria-hidden /><input id="posting" type="text" inputMode="url" placeholder="https://company.com/careers/job-title" maxLength={4096} {...register("posting")} /></div> : <textarea id="posting" rows={6} maxLength={60000} placeholder="Paste the responsibilities and requirements…" {...register("posting")} />}
          {error && <ErrorMessage>{error}</ErrorMessage>}
          {analyze.error && <ErrorMessage>{errorText(analyze.error)}</ErrorMessage>}
          <div className="action-line"><Button type="submit" disabled={analyze.isPending}>{analyze.isPending ? "Starting analysis…" : "Analyze job"}<ArrowRight size={16} aria-hidden /></Button></div>
        </form>
        {run && client && <RunProgress client={client} kind="analysis" id={run} onCancel={() => cancel.mutate()} />}
        {cancel.error && <ErrorMessage>{errorText(cancel.error)}</ErrorMessage>}
        {result.error && <ErrorMessage>{errorText(result.error)}</ErrorMessage>}
        {result.data && <div className="result-summary">
          <h3>{listing?.title ?? "No vacancy details were confirmed"}</h3>
          {listing?.company_name && <p>{listing.company_name}</p>}
          {result.data.limitations.map((item) => <p key={item}>{item}</p>)}
          {listing && caps?.contact_reports && <Button variant="secondary" onClick={() => contact.mutate(listing.id)} disabled={contact.isPending}>Run contact intelligence</Button>}
          {contact.error && <ErrorMessage>{errorText(contact.error)}</ErrorMessage>}
        </div>}
      </Card>
      <Card>
        <div className="split card-title"><div><h2>Saved vacancies</h2><p>Open a vacancy to continue your research.</p></div>{jobs.data && <Badge>{jobs.data.length} shown</Badge>}</div>
        {jobs.isLoading ? <Loading /> : jobs.error ? <ErrorMessage>{errorText(jobs.error)}</ErrorMessage> : jobs.data?.length ? <ul className="rows">{jobs.data.map((job) => <li key={job.id} className="list-row"><span className="initials">{initial(job.company_name || job.title)}</span><div><strong>{job.title}</strong><p>{job.company_name ?? "Company unconfirmed"}</p></div><ExternalLink url={job.canonical_url}>Posting</ExternalLink>{caps?.contact_reports && <Button variant="ghost" aria-label={`Research contacts for ${job.title}`} onClick={() => contact.mutate(job.id)}><ChevronRight size={17} aria-hidden /></Button>}</li>)}</ul> : <Empty title="No vacancies to show">{client && !caps?.job_analysis ? "Saved research is available in the local operator workspace." : "Analyzed jobs appear here when the backend saves them."}</Empty>}
      </Card>
    </div>
    <aside className="stack research-aside">
      <Card className="guide">
        <span className="guide-icon"><ShieldCheck size={24} aria-hidden /></span>
        <h2>Evidence comes first.</h2>
        <p>Confirm the employer, review the source, and check what the evidence actually supports.</p>
        <ul className="guide-list">
          <li><span>Employer identity</span><small>First-party vacancy evidence</small></li>
          <li><span>Recruitment routes</span><small>Official channels and published contacts</small></li>
          <li><span>Verification</span><small>Ownership, freshness and deliverability</small></li>
        </ul>
      </Card>
      <Card className="reopen">
        <h2>Open a report</h2><p>Use a report ID from a previous run.</p>
        <form className="stack compact" onSubmit={(event) => {event.preventDefault(); if (identifier.safeParse(lookup.trim()).success) onReport(lookup.trim()); else setError("Enter a valid report ID.");}}>
          <label className="sr-only" htmlFor="reopen-id">Report ID</label>
          <input id="reopen-id" value={lookup} onChange={(event) => setLookup(event.target.value)} placeholder="Report ID" />
          <Button variant="secondary" type="submit">Find report <ChevronRight size={16} aria-hidden /></Button>
        </form>
      </Card>
    </aside>
  </div>;
}

export function Contact({ client, id, onSelect }: { client: WorkspaceClient | null; id: string; onSelect: (id: string) => void }) {
  const [lookup, setLookup] = useState(id);
  const [issue, setIssue] = useState("");
  const [citation, setCitation] = useState("");
  const [showGraph, setShowGraph] = useState(false);
  const query = useQuery({ queryKey: ["report", id], queryFn: () => client!.report(id), enabled: Boolean(client && id), retry: false, refetchInterval: ({ state }) => state.error instanceof ApiError && state.error.status === 409 ? 1500 : false });
  const progress = useQuery({ queryKey: ["progress", "contact", id], queryFn: () => client!.researchProgress("contact", id), enabled: Boolean(client && id && !query.data && !query.isLoading), retry: false });
  const evidence = useQuery({ queryKey: ["evidence", id], queryFn: () => client!.evidence(id), enabled: Boolean(query.data) });
  const report = query.data;
  const graph = useQuery({ queryKey: ["hiring-graph", report?.job?.id], queryFn: () => client!.graph(report!.job!.id), enabled: Boolean(showGraph && report?.job), retry: false });
  const nodes = new Map(graph.data?.nodes.map((node) => [node.id, node.label]));
  return <div className="stack">
    <Card><div className="card-title"><h2>Contact intelligence report</h2><p>Review published routes and the observations behind them.</p></div><form className="inline-form" onSubmit={(event) => {event.preventDefault(); const parsed = identifier.safeParse(lookup.trim()); if (parsed.success) {onSelect(parsed.data); setIssue("");} else setIssue("Enter a valid report ID.");}}><label className="sr-only" htmlFor="report-id">Report ID</label><input id="report-id" placeholder="Report ID" value={lookup} onChange={(event) => setLookup(event.target.value)} /><Button>Open report</Button></form>{issue && <ErrorMessage>{issue}</ErrorMessage>}</Card>
    {!client ? <Empty title="Sign in to open a report" /> : !id ? <Empty title="Choose a report to review" /> : query.isLoading ? <Loading /> : !report && progress.data && progress.data.pending > 0 ? <Card><RunProgress client={client} kind="contact" id={id} /><Button variant="secondary" onClick={() => query.refetch()}>Check for report</Button></Card> : query.error ? <Card><ErrorMessage>{errorText(query.error)}</ErrorMessage><Button variant="secondary" onClick={() => query.refetch()}>Retry report</Button></Card> : null}
    {report && <div className="research-layout">
      <div className="stack">
        <Card>
          <div className="split card-title"><div><h2>{report.job?.title || "Recruitment routes"}</h2><p>{report.company?.official_name ?? "Company unconfirmed"}</p></div><Badge tone={report.status === "completed" ? "accent" : "caution"}>{label(report.status)}</Badge></div>
          {report.limitations.map((item) => <p key={item.code} className="notice">{item.description}</p>)}
          {report.recruitment_routes.length ? <ul className="rows">{report.recruitment_routes.map((route) => {
            const verification = report.verification.find((entry) => entry.route_id === route.id);
            return <li key={route.id} className="route-row"><div className="split"><strong>{label(route.route_type)}</strong><Badge tone={route.job_id ? "accent" : "muted"}>{route.job_id ? "Vacancy scoped" : "Organization scoped"}</Badge></div>{route.email && <p>{route.email}</p>}<ExternalLink url={route.url}>Open route</ExternalLink>
              {verification && <dl className="checks">{Object.entries({ Provenance: verification.provenance, Ownership: verification.ownership, Freshness: verification.freshness, Relevance: verification.relevance, Deliverability: verification.deliverability }).map(([name, item]) => <div key={name}><dt>{name}</dt><dd>{label(item.status)}</dd></div>)}</dl>}
              <div className="citation-buttons">{route.evidence.map((item, index) => <Button variant="secondary" key={item.record_id} onClick={() => {setCitation(item.record_id); document.getElementById("evidence-panel")?.focus();}}>Citation {index + 1}</Button>)}</div></li>;
          })}</ul> : <Empty title="No supported recruitment route" />}
          {report.official_application_fallback && <div className="notice"><ExternalLink url={report.official_application_fallback}>Official application fallback</ExternalLink></div>}
          {report.job && <Button variant="secondary" className="mt-3" aria-expanded={showGraph} onClick={() => setShowGraph(!showGraph)}>{showGraph ? "Hide relationships" : "Show relationships"}</Button>}
          {showGraph && <section className="result-summary" aria-label="Hiring relationships">
            {graph.isLoading ? <Loading /> : graph.error ? <ErrorMessage>{errorText(graph.error)}</ErrorMessage> : graph.data?.edges.length ? <ol className="rows">{graph.data.edges.map((edge) => <li className="route-row" key={`${edge.source}-${edge.target}-${edge.relation}`}><div className="split"><strong>{nodes.get(edge.source)} <ChevronRight size={14} className="inline" aria-hidden /> {nodes.get(edge.target)}</strong><Badge tone={edge.state === "supported" ? "accent" : "caution"}>{label(edge.state)}</Badge></div><p>{label(edge.relation)}</p></li>)}</ol> : <Empty title="No relationship evidence returned" />}
          </section>}
        </Card>
      </div>
      <Card><div id="evidence-panel" tabIndex={-1} className="card-title"><h2>Evidence</h2><p>Source, location and observation date.</p></div>{evidence.isLoading && <Loading />}{evidence.error && <ErrorMessage>{errorText(evidence.error)}</ErrorMessage>}
        {evidence.data?.length ? <ul className="rows">{evidence.data.map((item) => <li key={item.id} className={`evidence-row ${citation === item.id ? "selected-citation" : ""}`}><Badge>{label(item.status)}</Badge><p>{item.claim.statement}</p><small>{label(item.source.source_type)} · {date(item.source.retrieved_at)}{item.locator ? ` · ${item.locator}` : ""}</small><ExternalLink url={item.source.url}>Open source</ExternalLink></li>)}</ul> : !evidence.isLoading && !evidence.error ? <Empty title="No evidence attached" /> : null}
      </Card>
    </div>}
  </div>;
}
