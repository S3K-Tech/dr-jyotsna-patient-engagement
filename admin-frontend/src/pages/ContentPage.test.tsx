import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("../services/api", () => ({
  api: vi.fn(() => new Promise(() => {})),
  mediaUrl: (path: string | null) => path,
}));

import { ContentPage } from "./ContentPage";

function text(node: ReactElement) {
  return renderToStaticMarkup(node);
}

describe("media library", () => {
  it("lets staff name and upload images or videos", () => {
    const markup = text(<ContentPage />);
    expect(markup).toContain("Media library");
    expect(markup).toContain("Upload media");
    expect(markup).toContain("Name this image or video");
    expect(markup).toContain("Save to library");
  });
});
