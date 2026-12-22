#!/usr/bin/env python3
"""
Pipeline d'ingestion FinRAG-Insight (Séance 2).

PDF (data/raw/) -> extraction page par page (PyMuPDF) -> normalisation
-> chunking (texte : paragraphes + chevauchement ; tableaux : 1 tableau = 1 chunk)
-> embeddings (BAAI/bge-m3) -> collection Qdrant (HNSW, Cosine) par lots.

Règles de conception :
- un chunk ne traverse JAMAIS une frontière de page (citation de page exacte) ;
- les tableaux sont extraits en Markdown, avec leur titre, et jamais coupés
  (sauf s'ils dépassent --table-max-tokens : découpe par lignes, en-tête répété) ;
- identifiants déterministes (uuid5) : relancer le script met à jour, ne duplique pas.

Exemples :
  python scripts/ingest.py --dry-run                       # chunking seul, sans modèle ni Qdrant
  python scripts/ingest.py --input data/raw/echantillon_lvmh_2024_p100-130.pdf --collection finrag_test --recreate
  python scripts/ingest.py --recreate                      # tout le corpus
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import time
import uuid
from pathlib import Path
from statistics import mean

import pymupdf as fitz  # PyMuPDF
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingest")

NAMESPACE = uuid.UUID("6f1c2d3e-4a5b-4c6d-8e7f-0a1b2c3d4e5f")
FILENAME_RE = re.compile(r"^(?:echantillon_)?([a-z0-9]+)_(\d{4})", re.IGNORECASE)


# ----------------------------------------------------------------------------
# Normalisation et comptage de tokens
# ----------------------------------------------------------------------------
def normalize(text: str) -> str:
    """Espaces insécables -> espace, césures recollées, retours à la ligne aplatis."""
    text = text.replace("\xa0", " ").replace("\u202f", " ").replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"-\n(?=[a-zà-ÿ])", "", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def make_counter(tokenizer):
    """Compteur de tokens avec cache, basé sur le tokenizer du modèle d'embeddings."""
    cache: dict[str, int] = {}

    def count(text: str) -> int:
        n = cache.get(text)
        if n is None:
            n = len(tokenizer(text, add_special_tokens=False)["input_ids"])
            if len(cache) < 200_000:
                cache[text] = n
        return n

    return count


# ----------------------------------------------------------------------------
# Chunking
# ----------------------------------------------------------------------------
def split_oversized(text: str, count, max_tokens: int) -> list[str]:
    """Découpe un paragraphe trop long : phrases d'abord, puis groupes de mots."""
    out: list[str] = []
    for sent in re.split(r"(?<=[.!?;])\s+", text):
        if count(sent) <= max_tokens:
            out.append(sent)
            continue
        words = sent.split()
        step = max(1, int(max_tokens * 0.6))
        out.extend(" ".join(words[i : i + step]) for i in range(0, len(words), step))
    return out


def pack_units(units: list[str], count, size: int, overlap: int) -> list[str]:
    """Assemble des paragraphes en chunks <= size tokens, avec chevauchement."""
    flat: list[str] = []
    for u in units:
        flat.extend(split_oversized(u, count, size) if count(u) > size else [u])

    chunks: list[str] = []
    cur: list[str] = []
    cur_t = 0
    for u in flat:
        t = count(u)
        if cur and cur_t + t > size:
            chunks.append("\n".join(cur))
            tail: list[str] = []
            tail_t = 0
            for prev in reversed(cur):
                pt = count(prev)
                if tail_t + pt > overlap:
                    break
                tail.insert(0, prev)
                tail_t += pt
            if tail_t + t > size:
                tail, tail_t = [], 0
            cur, cur_t = tail, tail_t
        cur.append(u)
        cur_t += t
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def split_table(markdown: str, count, max_tokens: int) -> list[str]:
    """Un tableau reste entier ; s'il est trop grand, découpe par lignes, en-tête répété."""
    if count(markdown) <= max_tokens:
        return [markdown]
    lines = markdown.split("\n")
    header, rows = lines[:2], lines[2:]
    parts: list[str] = []
    cur: list[str] = []
    for row in rows:
        candidate = "\n".join(header + cur + [row])
        if cur and count(candidate) > max_tokens:
            parts.append("\n".join(header + cur))
            cur = []
        cur.append(row)
    if cur:
        parts.append("\n".join(header + cur))
    return parts


# ----------------------------------------------------------------------------
# Extraction d'une page
# ----------------------------------------------------------------------------
def table_to_markdown(page, t, col_gap: float = 9.0) -> str:
    """Reconstruit le tableau ligne par ligne à partir des mots de la zone détectée.

    Plus robuste que t.extract() quand les cellules sont fusionnées (tableaux sans
    bordures verticales) : chaque ligne visuelle devient une ligne Markdown, et un
    espace horizontal > col_gap points sépare deux colonnes.
    """
    x0, y0, x1, y1 = t.bbox
    words = [
        w
        for w in page.get_text("words")
        if x0 - 1 <= (w[0] + w[2]) / 2 <= x1 + 1 and y0 - 1 <= (w[1] + w[3]) / 2 <= y1 + 1
    ]
    if not words:
        return ""
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))

    lines: list[list] = []  # [y_centre, [mots]]
    for w in words:
        yc = (w[1] + w[3]) / 2
        if lines and abs(yc - lines[-1][0]) <= 0.5 * (w[3] - w[1]):
            lines[-1][1].append(w)
        else:
            lines.append([yc, [w]])

    rows: list[list[str]] = []
    for _, ws in lines:
        ws.sort(key=lambda w: w[0])
        cells: list[str] = []
        prev_x1 = None
        for w in ws:
            word = normalize(w[4]).replace("|", "/")
            if not word:
                continue
            if prev_x1 is not None and w[0] - prev_x1 <= col_gap and cells:
                cells[-1] += " " + word
            else:
                cells.append(word)
            prev_x1 = w[2]
        if cells:
            rows.append(cells)
    if len(rows) < 2:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def extract_page(page, with_tables: bool, strategy: str = "lines"):
    """Retourne (blocs_texte, tableaux). Les blocs situés dans un tableau sont exclus du texte."""
    tables = []
    if with_tables:
        try:
            tables = [t for t in page.find_tables(strategy=strategy).tables if t.row_count >= 2 and t.col_count >= 2]
        except Exception as exc:  # détection de tableaux : jamais bloquant
            logger.debug("find_tables a échoué sur la page %s : %s", page.number + 1, exc)

    bboxes = [fitz.Rect(t.bbox) for t in tables]
    blocks = []  # (y0, y1, texte)
    for b in page.get_text("blocks"):
        x0, y0, x1, y1, text, _, btype = b[:7]
        if btype != 0:
            continue
        centre = fitz.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if any(bb.contains(centre) for bb in bboxes):
            continue
        txt = normalize(text)
        if len(txt) >= 4:
            blocks.append((y0, y1, txt))

    table_items = []  # (markdown, titre)
    for t in tables:
        try:
            md = table_to_markdown(page, t)
        except Exception as exc:
            logger.debug("table_to_markdown a échoué : %s", exc)
            continue
        if len(md) < 20:
            continue
        top = t.bbox[1]
        above = [(y1, txt) for y0, y1, txt in blocks if y1 <= top + 2 and top - y1 < 60 and len(txt) <= 200]
        title = max(above)[1] if above else ""
        table_items.append((md, title))
    return blocks, table_items


# ----------------------------------------------------------------------------
# Construction des chunks d'un document
# ----------------------------------------------------------------------------
def parse_filename(stem: str) -> tuple[str, int | None]:
    m = FILENAME_RE.match(stem)
    return (m.group(1).lower(), int(m.group(2))) if m else (stem.lower(), None)


def build_chunks(pdf_path: Path, count, args) -> list[dict]:
    doc_id = pdf_path.stem
    societe, exercice = parse_filename(doc_id)
    chunks: list[dict] = []
    idx = 0
    with fitz.open(pdf_path) as pdf:
        total = len(pdf)
        last = min(total, args.limit_pages) if args.limit_pages else total
        for pno in range(last):
            page = pdf[pno]
            blocks, tables = extract_page(page, with_tables=not args.no_tables, strategy=args.table_strategy)
            page_no = pno + 1  # numéro de page du fichier PDF (convention du projet)

            pieces: list[tuple[str, str]] = []
            for text in pack_units([b[2] for b in blocks], count, args.chunk_size, args.overlap):
                pieces.append((text, "text"))
            for md, title in tables:
                body = f"{title}\n{md}" if title else md
                for part in split_table(body, count, args.table_max_tokens):
                    pieces.append((part, "table"))

            for content, ctype in pieces:
                chunks.append(
                    {
                        "point_id": str(uuid.uuid5(NAMESPACE, f"{doc_id}:{page_no}:{idx}")),
                        "doc_id": doc_id,
                        "source": pdf_path.name,
                        "societe": societe,
                        "exercice": exercice,
                        "page": page_no,
                        "chunk_id": f"{doc_id}_p{page_no}_c{idx}",
                        "chunk_index": idx,
                        "category": "finance",
                        "content_type": ctype,
                        "content": content,
                        "token_count": count(content),
                    }
                )
                idx += 1
            if page_no % 50 == 0:
                logger.info("  %s : %d/%d pages traitées (%d chunks)", pdf_path.name, page_no, last, len(chunks))
    return chunks


# ----------------------------------------------------------------------------
# Qdrant
# ----------------------------------------------------------------------------
def ensure_collection(client, name: str, dim: int, recreate: bool):
    from qdrant_client.http import models as qm

    exists = any(c.name == name for c in client.get_collections().collections)
    if exists and recreate:
        logger.info("Suppression de la collection '%s' (--recreate).", name)
        client.delete_collection(name)
        exists = False
    if exists:
        size = client.get_collection(name).config.params.vectors.size
        if size != dim:
            sys.exit(
                f"Collection '{name}' existante en dimension {size}, modèle en dimension {dim}. Utilisez --recreate."
            )
        logger.info("Collection '%s' existante (dim=%d) : mise à jour des points.", name, dim)
        return
    logger.info("Création de la collection '%s' (dim=%d, Cosine, HNSW m=16, ef_construct=100).", name, dim)
    client.create_collection(
        collection_name=name,
        vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
        hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=100),
    )
    for field, schema in [
        ("societe", qm.PayloadSchemaType.KEYWORD),
        ("exercice", qm.PayloadSchemaType.INTEGER),
        ("page", qm.PayloadSchemaType.INTEGER),
        ("category", qm.PayloadSchemaType.KEYWORD),
        ("content_type", qm.PayloadSchemaType.KEYWORD),
    ]:
        client.create_payload_index(collection_name=name, field_name=field, field_schema=schema)


def index_chunks(
    client, embedder, name: str, chunks: list[dict], batch_size: int, encode_batch: int, resume: bool = False
):
    from qdrant_client.http import models as qm

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        if resume:
            found = client.retrieve(
                collection_name=name, ids=[c["point_id"] for c in batch], with_payload=False, with_vectors=False
            )
            done = {str(r.id) for r in found}
            batch = [c for c in batch if c["point_id"] not in done]
            if not batch:
                logger.info("  %d/%d chunks déjà indexés (reprise)", min(i + batch_size, len(chunks)), len(chunks))
                continue
        vectors = embedder.encode(
            [c["content"] for c in batch], batch_size=encode_batch, normalize_embeddings=True, show_progress_bar=False
        )
        points = [
            qm.PointStruct(
                id=c["point_id"], vector=vec.tolist(), payload={k: v for k, v in c.items() if k != "point_id"}
            )
            for c, vec in zip(batch, vectors, strict=False)
        ]
        client.upsert(collection_name=name, points=points, wait=True)
        logger.info("  %d/%d chunks indexés", min(i + batch_size, len(chunks)), len(chunks))


# ----------------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------------
def list_pdfs(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(p for p in path.glob("*.pdf") if not p.name.lower().startswith("echantillon_"))


def report(name: str, chunks: list[dict]):
    if not chunks:
        logger.warning("%s : aucun chunk produit.", name)
        return
    toks = [c["token_count"] for c in chunks]
    n_tab = sum(c["content_type"] == "table" for c in chunks)
    logger.info(
        "%s : %d chunks (%d texte, %d tableaux) | tokens min/moy/max = %d/%d/%d",
        name,
        len(chunks),
        len(chunks) - n_tab,
        n_tab,
        min(toks),
        int(mean(toks)),
        max(toks),
    )


def main():
    ap = argparse.ArgumentParser(description="Ingestion PDF -> Qdrant")
    ap.add_argument("--input", default="data/raw", help="PDF ou dossier de PDF")
    ap.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION_NAME", "finrag_docs"))
    ap.add_argument("--model", default=os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-m3"))
    ap.add_argument("--chunk-size", type=int, default=512, help="tokens par chunk de texte")
    ap.add_argument("--overlap", type=int, default=64, help="tokens de chevauchement")
    ap.add_argument("--table-max-tokens", type=int, default=1024)
    ap.add_argument("--batch-size", type=int, default=64, help="points par appel upsert")
    ap.add_argument("--encode-batch-size", type=int, default=4, help="textes par passe du modèle")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 4, help="threads PyTorch (défaut : tous les CPU)")
    ap.add_argument("--resume", action="store_true", help="saute les chunks déjà présents dans Qdrant")
    ap.add_argument("--limit-pages", type=int, default=0, help="n'ingère que les N premières pages (test)")
    ap.add_argument(
        "--table-strategy",
        choices=["lines", "text"],
        default="lines",
        help="détection des tableaux : lines (bordures) ou text (alignement)",
    )
    ap.add_argument("--no-tables", action="store_true", help="désactive la détection de tableaux")
    ap.add_argument("--recreate", action="store_true", help="supprime puis recrée la collection")
    ap.add_argument("--dry-run", action="store_true", help="chunking seul : ni modèle, ni Qdrant")
    args = ap.parse_args()

    pdfs = list_pdfs(Path(args.input))
    if not pdfs:
        sys.exit(f"Aucun PDF trouvé dans '{args.input}'.")
    logger.info("%d PDF à traiter : %s", len(pdfs), ", ".join(p.name for p in pdfs))

    t0 = time.time()
    if args.dry_run:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(args.model)
        tokenizer.model_max_length = 10**7
        count = make_counter(tokenizer)
        for pdf in pdfs:
            chunks = build_chunks(pdf, count, args)
            report(pdf.name, chunks)
            for ctype in ("text", "table"):
                sample = next((c for c in chunks if c["content_type"] == ctype), None)
                if sample:
                    print(f"\n--- exemple {ctype} (page {sample['page']}, {sample['token_count']} tokens) ---")
                    print(sample["content"][:600])
        logger.info("Dry-run terminé en %.1f s.", time.time() - t0)
        return

    import torch
    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(args.threads)
    logger.info("Threads PyTorch : %d", torch.get_num_threads())
    logger.info("Chargement du modèle d'embeddings : %s (1re exécution : téléchargement)...", args.model)
    embedder = SentenceTransformer(args.model)
    embedder.max_seq_length = max(args.chunk_size, args.table_max_tokens) + 16
    count = make_counter(embedder.tokenizer)
    dim = embedder.get_sentence_embedding_dimension()

    host = os.getenv("QDRANT_HOST", "localhost")
    port = int(os.getenv("QDRANT_REST_PORT", 6333))
    client = QdrantClient(host=host, port=port, timeout=120)
    ensure_collection(client, args.collection, dim, args.recreate)

    total = 0
    for pdf in pdfs:
        try:
            chunks = build_chunks(pdf, count, args)
        except Exception as exc:
            logger.error("Lecture de '%s' impossible : %s", pdf.name, exc)
            continue
        report(pdf.name, chunks)
        index_chunks(client, embedder, args.collection, chunks, args.batch_size, args.encode_batch_size, args.resume)
        total += len(chunks)

    n = client.count(args.collection, exact=True).count
    logger.info(
        "Terminé en %.1f s : %d chunks traités, %d points dans '%s'.", time.time() - t0, total, n, args.collection
    )


if __name__ == "__main__":
    main()
