import { notFound } from "next/navigation";

const sections = new Set(["reports", "discovery", "candidate", "applications", "drafts", "notifications", "settings"]);

export default async function Section({ params }: { params: Promise<{ section: string }> }) {
  if (!sections.has((await params).section)) notFound();
  return null;
}
