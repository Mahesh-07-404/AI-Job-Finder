import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import { AlertCircle, ArrowUpRight, Inbox, LoaderCircle } from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...values: ClassValue[]) {
  return twMerge(clsx(values));
}

export function Button({ className, variant = "primary", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" }) {
  return <button className={cn("button", `button-${variant}`, className)} {...props} />;
}

export function Card({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return <section className={cn("card", className)} {...props} />;
}

export function Badge({ children, tone = "muted" }: { children: ReactNode; tone?: "muted" | "accent" | "caution" }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><span className="empty-icon"><Inbox size={20} aria-hidden /></span><strong>{title}</strong>{children && <p>{children}</p>}</div>;
}

export function ErrorMessage({ children }: { children: ReactNode }) {
  return <p className="error" role="alert"><AlertCircle size={16} aria-hidden />{children}</p>;
}

export function Loading({ children = "Loading" }: { children?: ReactNode }) {
  return <p className="loading" role="status"><LoaderCircle size={16} aria-hidden />{children}</p>;
}

export function ExternalLink({ url, children }: { url: string | null | undefined; children: ReactNode }) {
  if (!url || !URL.canParse(url)) return null;
  const parsed = new URL(url);
  if (parsed.protocol !== "https:" || parsed.username || parsed.password) return null;
  return <a className="external" href={parsed.href} target="_blank" rel="noopener noreferrer">{children}<ArrowUpRight size={14} aria-hidden /></a>;
}
