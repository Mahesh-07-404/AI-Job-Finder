import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { Badge, ExternalLink } from "../components/ui";
import { HiringClient } from "../lib/hiring-client";
import { identifier, usableUrl } from "../lib/workspace";

describe("untrusted report content", () => {
  it("renders labels as text and rejects non-HTTPS citations", () => {
    expect(renderToStaticMarkup(<Badge>{"<strong>untrusted</strong>"}</Badge>)).toContain("&lt;strong&gt;");
    expect(renderToStaticMarkup(<ExternalLink url="http://example.org">Source</ExternalLink>)).toBe("");
    expect(renderToStaticMarkup(<ExternalLink url="https://example.org/evidence">Source</ExternalLink>)).toContain('rel="noopener noreferrer"');
  });

  it("keeps route IDs typed and prohibits embedded credentials", () => {
    expect(identifier.safeParse("record-name").success).toBe(false);
    expect(usableUrl("https://example.org/jobs/1")).toBe(true);
    expect(usableUrl("file:///tmp/document")).toBe(false);
    expect(usableUrl("https://user:password@example.org/job")).toBe(false);
  });
});

describe("authenticated request handling", () => {
  it("injects Bearer authentication and disables redirects and caching", async () => {
    const mock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("[]"));
    try {
      await new HiringClient("https://fixture.example", () => "fixture-token").applications();
      const [url, request] = mock.mock.calls[0];
      expect(String(url)).toBe("https://fixture.example/v1/applications?offset=0&limit=50");
      expect(new Headers(request?.headers).get("Authorization")).toBe("Bearer fixture-token");
      expect(request).toMatchObject({ cache: "no-store", redirect: "error" });
    } finally {
      mock.mockRestore();
    }
  });
});
