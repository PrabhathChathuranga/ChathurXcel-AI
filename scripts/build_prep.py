import json
import re
import unicodedata
from pathlib import Path
import pdfplumber

FILES = [
    ("OL_ICT_Grade10_Textbook_Sinhala.pdf", 10, "textbook"),
    ("OL_ICT_Grade11_Textbook_Sinhala.pdf", 11, "textbook"),
    ("OL_ICT_Teachers_Guide_Grade10_Sinhala.pdf", 10, "teachers_guide"),
    ("OL_ICT_Teachers_Guide_Grade11_Sinhala.pdf", 11, "teachers_guide"),
]

V = {
    "vir": chr(0x0dca), "aa": chr(0x0dcf), "ae": chr(0x0dd0), "ae2": chr(0x0dd1),
    "i": chr(0x0dd2), "ii": chr(0x0dd3), "u": chr(0x0dd4), "uu": chr(0x0dd6),
    "ru": chr(0x0dd8), "ruu": chr(0x0df2), "e": chr(0x0dd9), "ee": chr(0x0dda),
    "ai": chr(0x0ddb), "o": chr(0x0ddc), "oo": chr(0x0ddd), "au": chr(0x0dde),
    "anu": chr(0x0d82), "vis": chr(0x0d83),
}

CONS = {
    "k": chr(0x0d9a), "K": chr(0x0d9b), "g": chr(0x0d9c), "G": chr(0x0d9d),
    chr(196): chr(0x0d9e), "c": chr(0x0da0), "C": chr(0x0da1), "j": chr(0x0da2),
    "J": chr(0x0da3), chr(218): chr(0x0da7), chr(219): chr(0x0da8),
    chr(220): chr(0x0da9), chr(221): chr(0x0daa), chr(171): chr(0x0dab),
    "t": chr(0x0dad), "T": chr(0x0dae), "d": chr(0x0daf), "D": chr(0x0db0),
    "n": chr(0x0db1), "N": chr(0x0db3), "p": chr(0x0db4), "P": chr(0x0db5),
    "b": chr(0x0db6), "B": chr(0x0db7), "m": chr(0x0db8), "y": chr(0x0dba),
    "r": chr(0x0dbb), "l": chr(0x0dbd), "v": chr(0x0dc0), "w": chr(0x0dc0),
    "S": chr(0x0dc1), chr(254): chr(0x0dc2), "s": chr(0x0dc3), "h": chr(0x0dc4),
    "L": chr(0x0dc5), "f": chr(0x0dc6),
}

MULTI = [
    ("f;dr;=re", chr(0x0dad) + V["o"] + chr(0x0dbb) + chr(0x0dad) + V["u"] + chr(0x0dbb) + V["u"]),
    ("o;a;", chr(0x0daf) + chr(0x0dad) + V["vir"] + chr(0x0dad)),
    ("iy", chr(0x0dc3) + chr(0x0dc4)),
    ("mdvu", chr(0x0db4) + V["aa"] + chr(0x0da9) + chr(0x0db8)),
    ("moaO;shla", chr(0x0db4) + chr(0x0daf) + V["vir"] + chr(0x200d) + chr(0x0db0) + chr(0x0dad) + V["i"] + chr(0x0dba) + V["aa"] + chr(0x0dbd) + V["aa"]),
    ("moaO;s", chr(0x0db4) + chr(0x0daf) + V["vir"] + chr(0x200d) + chr(0x0db0) + chr(0x0dad) + V["i"]),
    ("fld<u", chr(0x0d9a) + V["o"] + chr(0x0dc5) + chr(0x0db9)),
    (";", V["anu"]),
    (":", V["vis"]),
    (chr(190), chr(0x0dbb) + V["vir"] + chr(0x200d)),
]

VMAP = {
    "a": V["aa"], "e": V["ae"], "E": V["ae2"], "i": V["i"],
    "I": V["ii"], "u": V["u"], "U": V["uu"], ".": V["vir"],
}


def convert_legacy_sinhala(text: str) -> str:
    if not text:
        return ""
    for a, b in MULTI:
        text = text.replace(a, b)
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch in CONS:
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt in VMAP:
                out.append(CONS[ch] + VMAP[nxt])
                i += 2
            else:
                out.append(CONS[ch])
                i += 1
        else:
            out.append(ch)
            i += 1
    res = re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", "".join(out))).strip()
    for a, b in [(chr(0xb2), "• "), (chr(0xc8), chr(0x0daf)+V["e"]), (chr(0xcd), chr(0x0dad)+V["ee"]), (chr(0xd4), chr(0x0daf)+V["oo"]), (chr(0xf5), chr(0x0dc0)+V["ee"]), (chr(0xfa), chr(0x0dc0)+V["i"]), (chr(0xf7), "÷"), (chr(0xa7), "-")]: res = res.replace(a, b)
    return unicodedata.normalize("NFC", res)


def split_chunks(text: str, chunk_size: int = 700, overlap: int = 100):
    if len(text) <= chunk_size:
        return [text]
    chunks, start, step = [], 0, max(1, chunk_size - overlap)
    while start < len(text):
        part = text[start:start + chunk_size].strip()
        if part:
            chunks.append(part)
        if start + chunk_size >= len(text):
            break
        start += step
    return chunks


def main():
    src_dir, out_dir = Path("data/original_pdfs"), Path("data/processed_chunks")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "sinhala_ict_chunks.jsonl"
    total_chunks = skipped_pages = 0
    with out_path.open("w", encoding="utf-8") as out_f:
        for fname, grade, doc_type in FILES:
            pdf_path = src_dir / fname
            if not pdf_path.exists():
                print("Missing file:", pdf_path)
                continue
            with pdfplumber.open(pdf_path, unicode_norm="NFC") as pdf:
                for page_idx, page in enumerate(pdf.pages, start=1):
                    clean = convert_legacy_sinhala(page.extract_text() or "")
                    if len(re.sub(r"\s+", "", clean)) < 25:
                        skipped_pages += 1
                        continue
                    for c_idx, chunk_text in enumerate(split_chunks(clean, 700, 100), start=1):
                        total_chunks += 1
                        rec = {
                            "chunk_id": f"{Path(fname).stem}_p{page_idx}_c{c_idx}",
                            "source_file": fname,
                            "grade": grade,
                            "doc_type": doc_type,
                            "medium": "sinhala",
                            "page": page_idx,
                            "text": chunk_text,
                        }
                        out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"Done. Wrote {total_chunks} chunks to {out_path} (skipped {skipped_pages} sparse/empty pages).")


if __name__ == "__main__":
    Path("scripts/prepare_chunks.py").write_text(Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")
    main()