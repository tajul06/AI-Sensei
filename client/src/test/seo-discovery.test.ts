// @ts-nocheck
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const clientRoot = resolve(__dirname, '../..');

describe('SEO and Agentic Discovery assets', () => {
  it('provides a valid robots.txt', () => {
    const content = readFileSync(resolve(clientRoot, 'public/robots.txt'), 'utf-8');
    expect(content).toContain('User-agent:');
    expect(content).toContain('Allow:');
  });

  it('provides a valid llms.txt with an H1 header and links', () => {
    const content = readFileSync(resolve(clientRoot, 'public/llms.txt'), 'utf-8');
    expect(content).toMatch(/^#\s+.+/m);
    expect(content).toMatch(/\[.+?\]\(.+?\)/);
  });

  it('provides a valid .well-known/ard.json manifest', () => {
    const raw = readFileSync(resolve(clientRoot, 'public/.well-known/ard.json'), 'utf-8');
    const parsed = JSON.parse(raw);
    expect(parsed).toHaveProperty('name');
    expect(Array.isArray(parsed.resources)).toBe(true);
  });

  it('includes canonical link and non-blocking Google Fonts in index.html', () => {
    const html = readFileSync(resolve(clientRoot, 'index.html'), 'utf-8');
    expect(html).toContain('rel="canonical"');
    expect(html).toContain('media="print"');
  });
});
