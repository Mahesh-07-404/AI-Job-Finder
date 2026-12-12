"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useMemo, useRef, useState, type FormEvent } from "react";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Bell, BriefcaseBusiness, Compass, FilePenLine, Fingerprint, Layers3, Menu, ScanSearch, Settings2, ShieldCheck, UserRound, X } from "lucide-react";
import { isSecureService } from "../lib/hiring-client";
import { apiUrl, errorText, localOperator, publishableKey, supabaseUrl, WorkspaceClient, type Capabilities } from "../lib/workspace";
import { Applications, Candidate, Discovery, Drafts, Notifications } from "./career";
import { Contact, Research } from "./research";
import { Badge, Button, Card, Empty, ErrorMessage, Loading } from "./ui";

const nav = [
  { href: "/", name: "Research workspace", icon: ScanSearch, description: "Analyze a vacancy and find evidence-backed recruitment routes." },
  { href: "/reports", name: "Contact intelligence", icon: ShieldCheck, description: "Inspect published recruitment routes and their evidence." },
  { href: "/discovery", name: "Job discovery", icon: Compass, description: "Find approved opportunities and compare explicit requirements." },
  { href: "/candidate", name: "Candidate profile", icon: UserRound, description: "Manage the confirmed information used for matching and drafts." },
  { href: "/applications", name: "Applications", icon: BriefcaseBusiness, description: "Track applications and prepare grounded follow-up drafts." },
  { href: "/drafts", name: "Drafts", icon: FilePenLine, description: "Prepare and review professional communication drafts." },
  { href: "/notifications", name: "Notifications", icon: Bell, description: "Review opportunities that matched your preferences." },
  { href: "/settings", name: "Settings", icon: Settings2, description: "Inspect system capabilities, provider availability and research limits." },
];

function Settings({ caps }: { caps: Capabilities }) {
  const providers = [
    ["Local model", caps.local_model, "Structured model proposals"],
    ["Search provider", caps.search_enabled, "Configured search capability"],
    ["Mailbox validation", caps.verification_enabled, "Optional technical mailbox observations"],
    ["Private Storage", caps.private_storage, "Owner-scoped document processing"],
    ["Background worker", caps.worker_enabled, "Durable research and career runs"],
  ] as const;
  const budget = [
    ["Requests", caps.budget.max_requests], ["Sources", caps.budget.max_sources],
    ["Tokens", caps.budget.max_tokens], ["Time", `${caps.budget.max_duration_seconds}s`],
    ["Estimated cost ceiling", caps.budget.max_estimated_cost ? `$${caps.budget.max_estimated_cost}` : "Unavailable"],
  ];
  return <div className="research-layout"><Card><div className="card-title"><h2>Runtime capabilities</h2><p>Provider configuration is managed on the backend.</p></div><ul className="rows">{providers.map(([name, enabled, detail]) => <li className="list-row" key={name}><div><strong>{name}</strong><p>{detail}</p></div><Badge tone={enabled ? "accent" : "muted"}>{enabled ? "Configured" : "Disabled"}</Badge></li>)}</ul></Card><Card><div className="card-title"><h2>Research limits</h2><p>Configured ceilings per run.</p></div><dl className="budget">{budget.map(([name, value]) => <div className="split" key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl></Card></div>;
}

function App() {
  const pathname = usePathname();
  const router = useRouter();
  const section = nav.find((item) => item.href === pathname);
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [secret, setSecret] = useState("");
  const [login, setLogin] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [sidebar, setSidebar] = useState(false);
  const [report, setReport] = useState("");
  const [profile, setProfile] = useState("");
  const [account, setAccount] = useState("");
  const auth = useRef<SupabaseClient | null>(null);
  const cache = useMemo(() => new QueryClient({ defaultOptions: { queries: { staleTime: 10_000, retry: false } } }), []);
  const client = useMemo(() => token ? new WorkspaceClient(apiUrl, () => token) : null, [token]);

  async function signIn(event: FormEvent) {
    event.preventDefault();
    setError(""); setPending(true);
    try {
      let access = secret;
      if (!localOperator) {
        if (!supabaseUrl || !publishableKey || !isSecureService(new URL(supabaseUrl))) throw new Error("configuration");
        auth.current ??= createClient(supabaseUrl, publishableKey, { auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false } });
        const result = await auth.current.auth.signInWithPassword({ email, password: secret });
        if (result.error || !result.data.session) throw new Error("credentials");
        access = result.data.session.access_token;
      }
      const connected = new WorkspaceClient(apiUrl, () => access);
      const who = await connected.me();
      cache.clear();
      setAccount(who.user_id);
      setToken(access); setSecret(""); setLogin(false);
    } catch (err) {
      if (auth.current) await auth.current.auth.signOut({ scope: "local" }).catch(() => undefined);
      setError(err instanceof Error && err.message === "configuration" ? "Supabase sign-in has not been configured." : errorText(err));
    } finally {
      setPending(false);
    }
  }

  async function disconnect() {
    setToken(""); setAccount(""); setEmail(""); setReport(""); setProfile(""); setSecret(""); setError(""); setLogin(false);
    cache.clear();
    if (auth.current) await auth.current.auth.signOut({ scope: "local" }).catch(() => undefined);
    router.push("/");
  }

  function onReport(id: string) {
    setReport(id);
    router.push("/reports");
  }

  return <QueryClientProvider client={cache}>
    <a className="skip" href="#main">Skip to workspace</a>
    <div className="app-shell">
      {sidebar && <button className="scrim" aria-label="Close navigation" onClick={() => setSidebar(false)} />}
      <aside className={`sidebar ${sidebar ? "sidebar-open" : ""}`} aria-label="Workspace sidebar">
        <Link href="/" className="brand" onClick={() => setSidebar(false)}><span className="brand-icon"><Layers3 size={22} aria-hidden /></span><span>Hiring<strong> Intel</strong></span></Link>
        <div className="workspace-label"><span className="workspace-avatar">H</span><span><strong>My workspace</strong><small>Career intelligence</small></span></div>
        <nav aria-label="Workspace">
          <span className="nav-heading">WORKSPACE</span>
          {nav.map(({ href, name, icon: Icon }) => <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined} onClick={() => setSidebar(false)}><Icon size={17} aria-hidden />{name}</Link>)}
        </nav>
        <div className="sidebar-footer"><Fingerprint size={17} aria-hidden /><span>Private workspace</span></div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="top-left"><Button variant="ghost" className="menu-button" onClick={() => setSidebar((value) => !value)} aria-label="Toggle navigation" aria-expanded={sidebar}>{sidebar ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}</Button><span>Workspace</span><span className="crumb-divider">/</span><strong>{section?.name ?? "Page not found"}</strong></div>
          {client ? <div className="top-actions"><span className="account" title={account}><span className="status-dot" />Connected</span><Button variant="secondary" onClick={() => void disconnect()}>Sign out</Button></div> : <Button variant="secondary" onClick={() => setLogin((value) => !value)}>{login ? "Close sign-in" : "Sign in"}</Button>}
        </header>
        <main id="main" className="main-content" tabIndex={-1}>
          <div className="page-title"><h1>{section?.name ?? "Page not found"}</h1>{section && <p>{section.description}</p>}</div>
          {login && !client && <Card className="signin-card"><div className="card-title"><h2>{localOperator ? "Connect local workspace" : "Sign in to your workspace"}</h2></div>
            <form className="stack" onSubmit={signIn}>
              {!localOperator && <label className="field">Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="username" required /></label>}
              <label className="field">{localOperator ? "Operator token" : "Password"}<input type="password" value={secret} onChange={(event) => setSecret(event.target.value)} autoComplete={localOperator ? "off" : "current-password"} required /></label>
              {error && <ErrorMessage>{error}</ErrorMessage>}
              <div><Button disabled={pending}>{pending ? "Connecting…" : "Continue"}</Button></div>
            </form></Card>}
          {section && <Content key={account || "anonymous"} client={client} path={pathname} profile={profile} setProfile={setProfile} report={report} onReport={onReport} />}
        </main>
      </div>
    </div>
  </QueryClientProvider>;
}

function Content({ client, path, profile, setProfile, report, onReport }: { client: WorkspaceClient | null; path: string; profile: string; setProfile: (id: string) => void; report: string; onReport: (id: string) => void }) {
  const settings = useQuery({ queryKey: ["workspace-capabilities"], queryFn: () => client!.settings(), enabled: Boolean(client) });
  const caps = settings.data;
  if (path === "/") return <Research client={client} caps={caps} onReport={onReport} />;
  if (path === "/reports") return <Contact key={report} client={client} id={report} onSelect={onReport} />;
  if (!client) return <Empty title="Sign in to continue" />;
  if (settings.error) return <Card><ErrorMessage>{errorText(settings.error)}</ErrorMessage><Button variant="secondary" onClick={() => settings.refetch()}>Retry</Button></Card>;
  if (!caps) return <Loading>Loading workspace access</Loading>;
  if (path === "/candidate") return <Candidate client={client} caps={caps} profile={profile} setProfile={setProfile} />;
  if (path === "/discovery") return <Discovery client={client} caps={caps} profile={profile} />;
  if (path === "/drafts") return caps.drafts ? <Drafts client={client} caps={caps} profile={profile} /> : <Empty title="Drafts are disabled" />;
  if (path === "/applications") return caps.applications ? <Applications client={client} profile={profile} /> : <Empty title="Application tracking is disabled" />;
  if (path === "/notifications") return <Notifications client={client} caps={caps} profile={profile} />;
  return <Settings caps={caps} />;
}

export default App;
