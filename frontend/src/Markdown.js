import React, { useMemo } from 'react';
import DOMPurify from 'dompurify';
import { marked } from 'marked';

marked.setOptions({ gfm: true, breaks: false });

const SANITIZE_OPTIONS = {
  USE_PROFILES: { html: true },
  FORBID_TAGS: ['img', 'iframe', 'form', 'input', 'style', 'link', 'meta', 'object', 'embed'],
  FORBID_ATTR: ['style', 'srcset'],
};

const CITATION_PATTERN = /\[(\d{1,3})\]/g;
const SHOW_TEXT = 4;
const FILTER_ACCEPT = 1;
const FILTER_REJECT = 2;

/**
 * Turn valid `[n]` markers in text nodes into clickable citation buttons.
 *
 * Runs on the sanitized HTML tree so markers inside attributes, links or code
 * blocks are left alone. Out-of-range indexes stay plain text.
 */
function annotateCitations(html, sourceCount) {
  if (!sourceCount) return html;

  const template = document.createElement('template');
  template.innerHTML = html;

  const walker = document.createTreeWalker(template.content, SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent) return FILTER_REJECT;
      if (parent.closest('code, pre, a')) return FILTER_REJECT;
      return FILTER_ACCEPT;
    },
  });

  const textNodes = [];
  while (walker.nextNode()) textNodes.push(walker.currentNode);

  textNodes.forEach((node) => {
    const text = node.nodeValue || '';
    CITATION_PATTERN.lastIndex = 0;
    if (!CITATION_PATTERN.test(text)) return;

    const fragment = document.createDocumentFragment();
    let lastIndex = 0;
    let matched = false;
    CITATION_PATTERN.lastIndex = 0;

    let match = CITATION_PATTERN.exec(text);
    while (match) {
      const index = Number(match[1]);
      if (index >= 1 && index <= sourceCount) {
        if (match.index > lastIndex) {
          fragment.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
        }
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'citation-mark';
        button.dataset.citationIndex = String(index);
        button.textContent = String(index);
        fragment.appendChild(button);
        lastIndex = match.index + match[0].length;
        matched = true;
      }
      match = CITATION_PATTERN.exec(text);
    }

    if (!matched) return;
    fragment.appendChild(document.createTextNode(text.slice(lastIndex)));
    node.parentNode.replaceChild(fragment, node);
  });

  return template.innerHTML;
}

/**
 * Convert model output to HTML that is safe to inject.
 *
 * Document text reaches this component, so AUTH-002 requires sanitising rather
 * than trusting the source: DOMPurify removes scripts, event handlers, inline
 * styles and remote images that could phone home or run code.
 */
export function renderMarkdown(source, { citationCount = 0 } = {}) {
  const raw = marked.parse(source || '', { async: false });
  const clean = DOMPurify.sanitize(raw, SANITIZE_OPTIONS);
  return annotateCitations(clean, citationCount);
}

function Markdown({ children, sources = [], onCitationClick }) {
  const citationCount = onCitationClick ? sources.length : 0;
  const html = useMemo(
    () => renderMarkdown(children, { citationCount }),
    [children, citationCount]
  );

  const handleClick = (event) => {
    const target = event.target.closest ? event.target.closest('[data-citation-index]') : null;
    if (!target) return;
    const index = Number(target.getAttribute('data-citation-index'));
    const source = sources[index - 1];
    if (source) onCitationClick(source, index);
  };

  return (
    <div
      className="markdown"
      onClick={onCitationClick ? handleClick : undefined}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

export default Markdown;
