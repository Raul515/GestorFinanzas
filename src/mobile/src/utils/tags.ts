const TAG_DISALLOWED_RE = /[^a-z0-9áéíóúüñ_-]+/g;
const MULTI_DASH_RE = /-{2,}/g;
const INLINE_HASHTAG_RE = /(?:^|\s)#([0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ_-]+)/g;
const MAX_TAGS_PER_TX = 8;
const MAX_TAG_LENGTH = 32;

export const normalizeSingleTag = (raw: string): string | null => {
  if (!raw) return null;
  let candidate = raw.trim().toLowerCase().replace(/^#+/, "").trim();
  if (!candidate) return null;
  candidate = candidate
    .replace(/\s+/g, "-")
    .replace(TAG_DISALLOWED_RE, "")
    .replace(MULTI_DASH_RE, "-")
    .replace(/^[-_]+|[-_]+$/g, "");
  if (!candidate) return null;
  candidate = candidate.slice(0, MAX_TAG_LENGTH - 1).replace(/[-_]+$/g, "");
  if (!candidate) return null;
  return `#${candidate}`;
};

export const normalizeTags = (rawTags?: string[] | null): string[] => {
  if (!rawTags || !Array.isArray(rawTags)) return [];
  const result: string[] = [];
  const seen = new Set<string>();
  for (const item of rawTags) {
    const parts = String(item || "").split(/[,;]+/);
    for (const part of parts) {
      const norm = normalizeSingleTag(part);
      if (norm && !seen.has(norm)) {
        seen.add(norm);
        result.push(norm);
        if (result.length >= MAX_TAGS_PER_TX) return result;
      }
    }
  }
  return result;
};

export const extractHashtagsFromDescription = (
  description: string,
  explicitTags?: string[] | null
): { cleanDescription: string; tags: string[] } => {
  const rawDesc = String(description || "").trim();
  const inlineFound: string[] = [];
  if (rawDesc) {
    let match: RegExpExecArray | null;
    INLINE_HASHTAG_RE.lastIndex = 0;
    while ((match = INLINE_HASHTAG_RE.exec(rawDesc)) !== null) {
      if (match[1]) inlineFound.push(match[1]);
    }
  }

  const combined = normalizeTags([...(explicitTags || []), ...inlineFound]);
  if (inlineFound.length === 0) {
    return { cleanDescription: rawDesc, tags: combined };
  }

  let cleaned = rawDesc
    .replace(/(^|\s)#[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ_-]+/g, "$1")
    .replace(/\s{2,}/g, " ")
    .replace(/^[\s\-–—·,;]+|[\s\-–—·,;]+$/g, "");

  if (!cleaned) {
    cleaned = rawDesc;
  }
  return { cleanDescription: cleaned, tags: combined };
};
