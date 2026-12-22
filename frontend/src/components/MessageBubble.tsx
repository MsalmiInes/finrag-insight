"use client";

import { memo, useEffect, useMemo, useState } from "react";
import type { ComponentPropsWithoutRef } from "react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import { AlertTriangle, Loader2, RotateCcw, Square } from "lucide-react";

import { linkCitations } from "@/lib/citations";
import { formatMs } from "@/lib/format";
import type { ChatMessage, Citation } from "@/lib/types";
import { CitationBadge } from "./CitationBadge";

/** Compteur de secondes écoulées : isolé ici pour que seul ce petit composant se re-rende chaque 250 ms. */
function ElapsedTimer() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = performance.now();
    const id = setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 250);
    return () => clearInterval(id);
  }, []);
  return <span className="font-mono tabular-nums">{seconds} s</span>;
}

interface MessageBubbleProps {
  message: ChatMessage;
  /** Vrai pour le message en cours de génération (affiche statut et curseur). */
  isActive: boolean;
  statusMessage: string;
  onCite: (citation: Citation) => void;
  onRetry: () => void;
}

function MessageBubbleBase({ message, isActive, statusMessage, onCite, onRetry }: MessageBubbleProps) {
  const isUser = message.role === "user";

  const markdown = useMemo(() => {
    const linked = linkCitations(message.content, message.citations);
    // Le curseur clignotant est un lien Markdown spécial pour rester « en ligne » à la fin du dernier paragraphe.
    return isActive && message.content.length > 0 ? `${linked} [▍](#cursor)` : linked;
  }, [message.content, message.citations, isActive]);

  const components = useMemo<Components>(
    () => ({
      p: ({ node: _node, ...props }) => <p className="mb-2 last:mb-0" {...props} />,
      ul: ({ node: _node, ...props }) => <ul className="mb-2 list-disc pl-5" {...props} />,
      ol: ({ node: _node, ...props }) => <ol className="mb-2 list-decimal pl-5" {...props} />,
      strong: ({ node: _node, ...props }) => <strong className="font-semibold" {...props} />,
      a: ({ href, children, node: _node, ...rest }: ComponentPropsWithoutRef<"a"> & { node?: unknown }) => {
        if (href === "#cursor") {
          return <span aria-hidden className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-blue-600 align-middle" />;
        }
        if (href?.startsWith("#cite-")) {
          const index = Number(href.slice("#cite-".length)) - 1;
          const citation = message.citations[index];
          if (!citation) return <span>{children}</span>;
          return (
            <button
              type="button"
              onClick={() => onCite(citation)}
              title={`${citation.document_id} — ouvrir la source`}
              className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-md border border-blue-300 bg-blue-100 px-1 align-baseline text-[11px] font-bold text-blue-700 transition hover:bg-blue-200 focus:outline-none focus:ring-2 focus:ring-blue-300"
            >
              [{children}]
            </button>
          );
        }
        return (
          <a href={href} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline" {...rest}>
            {children}
          </a>
        );
      },
    }),
    [message.citations, onCite],
  );

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl bg-blue-600 p-4 text-sm leading-relaxed text-white shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  const waiting = message.status === "streaming" && message.content.length === 0;
  const metrics = message.metrics;

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[85%] rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        {waiting && (
          <div className="flex items-center gap-2 text-sm text-blue-700" role="status">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
            <span>{isActive ? statusMessage : "En attente..."}</span>
            {isActive && <ElapsedTimer />}
          </div>
        )}

        {message.content.length > 0 && (
          <div className="text-sm leading-relaxed text-slate-800">
            <ReactMarkdown components={components}>{markdown}</ReactMarkdown>
          </div>
        )}

        {message.status === "stopped" && (
          <div className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-slate-100 px-2 py-1 text-xs font-medium text-slate-600">
            <Square className="h-3 w-3 fill-slate-500" />
            {message.content.length > 0 ? "Génération interrompue" : "Interrompu avant la première réponse"}
          </div>
        )}

        {message.status === "error" && (
          <div
            className="mt-3 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
            role="alert"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div className="flex-1">
              <p>{message.errorMessage ?? "Une erreur est survenue."}</p>
              <button
                type="button"
                onClick={onRetry}
                className="mt-2 inline-flex items-center gap-1.5 rounded-md bg-rose-600 px-3 py-1 text-xs font-semibold text-white hover:bg-rose-700"
              >
                <RotateCcw className="h-3 w-3" />
                Réessayer
              </button>
            </div>
          </div>
        )}

        {message.citations.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
            <span className="text-xs font-semibold text-slate-400">Sources citées :</span>
            {message.citations.map((citation, index) => (
              <CitationBadge key={citation.chunk_id} index={index} citation={citation} onSelect={onCite} />
            ))}
          </div>
        )}

        {metrics && (
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-slate-400">
            {metrics.firstFeedbackMs !== undefined && (
              <span title="Délai avant le premier événement du serveur">
                1er retour : <strong className="text-slate-600">{formatMs(metrics.firstFeedbackMs)}</strong>
              </span>
            )}
            {metrics.ttftMs !== undefined && (
              <span title="Soumission -> premier token affiché (recherche + reranking inclus)">
                TTFT : <strong className="text-slate-600">{formatMs(metrics.ttftMs)}</strong>
              </span>
            )}
            {metrics.totalLatencyMs !== undefined && (
              <span>
                Total : <strong className="text-slate-600">{formatMs(metrics.totalLatencyMs)}</strong>
              </span>
            )}
            {message.replayed && <span>· depuis l&apos;historique</span>}
          </div>
        )}
      </div>
    </div>
  );
}

/** memo : pendant le streaming, seuls les messages dont les props changent sont re-rendus. */
export const MessageBubble = memo(MessageBubbleBase);
