import type { Metadata } from "next";
import type { ReactNode } from "react";
import Workspace from "../components/workspace";
import "./globals.css";

export const metadata: Metadata = { title: "Hiring Intelligence" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body><Workspace />{children}</body>
    </html>
  );
}
