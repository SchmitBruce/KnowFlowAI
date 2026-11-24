import React, { useMemo } from 'react';
import DOMPurify from 'dompurify';
import { marked } from 'marked';

marked.setOptions({ gfm: true, breaks: false });

const SANITIZE_OPTIONS = {
  USE_PROFILES: { html: true },
  FORBID_TAGS: ['img', 'iframe', 'form', 'input', 'style', 'link', 'meta', 'object', 'embed'],
  FORBID_ATTR: ['style', 'srcset'],
};

/**
 * Convert model output to HTML that is safe to inject.
 *
 * Document text reaches this component, so AUTH-002 requires sanitising rather
 * than trusting the source: DOMPurify removes scripts, event handlers, inline
 * styles and remote images that could phone home or run code.
 */
export function renderMarkdown(source) {
  const raw = marked.parse(source || '', { async: false });
  return DOMPurify.sanitize(raw, SANITIZE_OPTIONS);
}

function Markdown({ children }) {
  const html = useMemo(() => renderMarkdown(children), [children]);

  return <div className="markdown" dangerouslySetInnerHTML={{ __html: html }} />;
}

export default Markdown;
