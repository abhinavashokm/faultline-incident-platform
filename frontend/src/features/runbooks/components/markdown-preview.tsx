"use client";

import ReactMarkdown from "react-markdown";

import { cn } from "@/lib/utils";

export function MarkdownPreview({ content, className }: { content: string; className?: string }) {
  return (
    <div className={cn("space-y-3 text-body-sm leading-relaxed text-foreground", className)}>
      <ReactMarkdown
        components={{
          h1: ({ children }) => (
            <h1 className="border-b border-border pb-1.5 text-headline-sm font-semibold text-text-primary">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="pt-2 text-title-md font-semibold text-text-primary">{children}</h2>
          ),
          h3: ({ children }) => (
            <h3 className="pt-1 text-body-md font-semibold text-text-primary">{children}</h3>
          ),
          p: ({ children }) => <p className="text-body-sm text-foreground">{children}</p>,
          ul: ({ children }) => (
            <ul className="list-disc space-y-1 pl-5 text-body-sm text-foreground">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal space-y-1 pl-5 text-body-sm text-foreground">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => (
            <strong className="font-semibold text-text-primary">{children}</strong>
          ),
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-primary/50 pl-3 text-text-secondary italic">
              {children}
            </blockquote>
          ),
          hr: () => <hr className="border-border" />,
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary underline underline-offset-2 hover:text-primary-hover"
            >
              {children}
            </a>
          ),
          pre: ({ children }) => (
            <pre className="overflow-x-auto rounded-md border border-border bg-muted/60 p-3 font-mono text-xs leading-relaxed text-foreground">
              {children}
            </pre>
          ),
          code: ({ className: codeClassName, children }) => {
            const isBlock = Boolean(codeClassName);
            if (isBlock) {
              return <code className={cn("font-mono text-xs", codeClassName)}>{children}</code>;
            }
            return (
              <code className="rounded bg-muted px-1 py-0.5 font-mono text-[12px] text-text-primary">
                {children}
              </code>
            );
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
