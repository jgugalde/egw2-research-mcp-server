# How it works

`build_index.py` reads the White Estate's EPUB books in `data/`, and the
Adventist Pioneer EPUBs that `apl2epub.py` makes from the CD-ROM index, and
writes one SQLite full-text index, `egw2.sqlite`. `server.py` serves that index to Claude
over the Model Context Protocol. Both use only the Python standard library.

```
data/en_CODE.epub ──┐
works.json ─────────┤
data/en_CODE.pdf ───┼─> build_index.py ──> egw2.sqlite ──> server.py ──> Claude Desktop
  (via pdf2epub.py) │                                       (stdio)
data/apl_CODE.epub ─┘
  (via apl2epub.py from egw-research's egw.sqlite)
```

## 1. The catalogue: `works.json`

Every EPUB has one entry:

```json
{"file": "en_AH.epub", "code": "AH", "title": "The Adventist Home (1952)",
 "library": "EGW", "section": "BOOKS", "year": 1952, "author": "Ellen G. White",
 "old_code": "AH", "skip": null}
```

| Field | Meaning |
|---|---|
| `file`, `code` | The file in `data/` and its White Estate code, taken from the name `en_CODE.epub` |
| `title`, `year`, `author` | Shown with every result |
| `library`, `section` | `EGW`, `BIO`, `REF`, `DOC`, `STOR`, `SG`, `HIST` or `APL`, and the collection within it |
| `old_code` | The same work's code in the CD-ROM index, where the two agree (used only by the comparison test) |
| `skip` | A reason to leave the file out (an empty EPUB, an index rather than text) |
| `rebuilt_from` | For EPUBs rebuilt from a PDF, the PDF's name; for the Pioneers, the CD-ROM export |
| `headings` | `section+chapter` where chapters restart in every section, as in the *SDA Bible Commentary*: headings read "Genesis, Chapter 3" and comments are indexed by verse (section 6) |
| `refs` | `embedded` for the Pioneers: each paragraph carries its reference (section 8b) |

The EPUBs' own metadata can't be trusted for this: research papers and even
Edersheim are credited to "Ellen G. White", and some have no author at all.
The catalogue was therefore made once by matching each code, then each title,
against the EGW Research 2008 CD-ROM index, and by rule for the rest
(historical works, the original Testimony pamphlets, periodicals, study
guides). A code is only taken over when the titles agree: `FBM` is *The First
Battle of Manassas* here but *Fox's Book of Martyrs* on the CD-ROM.

Only files listed in `works.json` are indexed. Edit it to correct a
classification or to add a book.

## 2. Reading an EPUB

1. `META-INF/container.xml` names the package file; its spine gives the
   reading order. The cover, title page, contents and "Information about this
   Book" are skipped.
2. Each chapter file is parsed with `html.parser` into blocks: headings,
   paragraphs, tables, and page breaks.
3. Page breaks come in two styles, both handled:
   - `<span epub:type="pagebreak" id="p22" title="22">[22]</span>` (newer XHTML files)
   - `<span class="pagebreak">[22]</span>` (older HTML files)

   Anchors listed in `page-map.xml` count as page breaks too. The `[22]` text
   is removed from the paragraph.
4. Note markers (`<sup class="chapterendnote">`, `bookendnote`, `footnote`)
   are removed from the text, and the note they point to is kept.

## 3. Paragraphs and their references

A paragraph takes the page it **begins** on, and paragraphs are numbered
within each page, so a paragraph that runs from page 21 onto page 22 is still
21.n. Text before the first page marker belongs to the page before it: front
matter ahead of `[iv]` is page `iii`.

| Kind of work | Reference |
|---|---|
| Works with page markers | `CODE page.paragraph`: `{AH 21.3}`, `{ApM iii.2}` |
| Periodicals | `CODE, Month D, YYYY par. n`, numbered within each issue |
| Works without page markers (3 of them) | `CODE ¶n` |

Not every line in an EPUB is a numbered paragraph. Which classes get a number
was measured against the CD-ROM index: for each class, the share of its lines
that the CD-ROM numbers, across the 377 works in both collections. The share
was then checked against the references printed on egwwritings.org.

| Treatment | Classes | Numbered on the CD-ROM |
|---|---|---|
| Numbered paragraph | `standard-indented`, `blockquote-indented`, `devotionaltext` and others | 95–97% |
| Kept and searchable, **no number** | `center`, `right`, `bibletext`, `poem-source`, `signaturesource`, `introquote`, tables; letter lines `date`, `place`, `addressee`, `signatureline`, `egwsignatureline`, `signaturedate`, `signatureplace`; a devotional's passage line ("Genesis 1:26-31") | 0–30% |
| **Joined** to the paragraph before | `standard-noindent`, `poem-noindent`, `poem-indented`, `blockquote-noindent`; a lone source line such as "Letter 18, 1907. (To ...)" | 8–28% |
| Joined to the **next** paragraph | `salutation` ("Dear Brother:") | |
| Not text | `chapterendnote`, `bookendnote`, `footnote` (kept as sources), `thoughtbreak`, `picture`, periodical author lines | |

Two cases matter most:

- **Paragraphs split by a page.** Where a paragraph runs over a page break,
  the EPUB ends it at the bottom of the page ("... But, in"), inserts the
  footnotes and the marker, and continues it in a `standard-noindent`
  paragraph ("order to do this ..."). The two halves are joined, and the
  paragraph keeps its first page's reference. In the biography,
  `standard-noindent` paragraphs are real paragraphs and are not joined.
- **Centred lines in periodicals.** "(Concluded.)", "(Continued.)" and
  "[Reported for the Review.]" have no number on egwwritings.org: RH,
  February 27, 1866 par. 1 is the first paragraph of the article, after
  "(Concluded.)".

Unnumbered lines are stored with an empty reference and their page, and show
as `(unnumbered line, DA p. 282)`.

## 4. Periodicals

A periodical's EPUB has one `<h1>` per issue date, then each article's title
(`h2`–`h4`) and subheading (`h5`–`h6`). The date heading starts a new issue
and restarts the paragraph count; every paragraph carries the ISO date
(`1907-11-21`) for date filters and chronological sorting. Paragraphs before
the first issue, such as the White Estate's foreword to *The Signs of the
Times*, are editorial.

## 5. Editorial text and sources

A paragraph is marked editorial (`main = 0`) when it stands under a
Foreword, Preface, Introduction or similar heading, or when the White Estate
marked all of its text as `non-egw-comment`. Editorial paragraphs are left out
of searches unless `include_editorial` is set.

Chapter and book endnotes are the sources of compilation paragraphs. Each is
matched to the paragraph whose note marker points to it, by its `id`, and
kept in the `source` column. Many compilations print the source inside the
paragraph instead, after a dash at its end ("...—Testimonies for the Church
7:14 (1902)."). `build_index.py` takes such a trailing citation as the
source when it starts with an Ellen White title or code, a letter or
manuscript number or a periodical, and is not a Bible reference: about
28,000 paragraphs, beside the 15,764 with notes. `egw2_from_source` searches
the column: first for the citation as written (punctuation and a leading
"The" ignored; a book code with a page, "7T 14" or "MH 349", is read as its
title), then, if nothing matches, for notes with all the words and every
number whole, colon kept, so "7:14" never matches "5:146".

## 6. Bible citations and Webster

Bible references written as book chapter:verse ("John 3:16", "Isaiah 58:13,
14", "Rev. 14:6-12") are detected in every paragraph by the same code as in
egw-research and stored in the `scripture` table: 120,882 citations, 62,599
of them in the Pioneers.

Ellen White's comments in the *SDA Bible Commentary* rarely print the passage
they are on: the heading names the book and chapter ("Genesis, Chapter 3") and
each comment opens with the verse numbers ("15 (Romans 16:20). The Seed of the
Woman"). For works marked `"headings": "section+chapter"` in `works.json`, every
comment is also indexed under those verses, and so are the paragraphs that
continue it until the next verse number: 6,636 citations in the nine volumes.

Each citation is checked against the number of verses in its chapter (KJV
versification, built into `build_index.py`), which settles how the printed
digits are read:

| As printed | Indexed as | Why |
|---|---|---|
| `Ex. 20:18, 241` | Exodus 20:18 | a verse list stops at the chapter's last verse; 241 is a page or note number |
| `Ex. 20:18-241` | Exodus 20:18-24 | a footnote digit stuck to the end of a range |
| `2 Kings 6:24-720` | 2 Kings 6:24-33 and 7:1-20 | a range into the next chapter whose colon was lost |
| `John 19:3414` | John 19:34 | footnote 14 run into the verse (three or more digits) |
| `Matthew 28:99` | Matthew 28:9 | the same with two digits, only in *The Cross and its Shadow* (CIS), which prints its notes that way |

Four misprints in the Pioneers are corrected by hand in `SCRIPTURE_FIXES`, with
the evidence for each: `Rev. 0:1` (SSP 101.2) is Revelation 5:1, `Joel 3:0=16`
(ARSH 824.2) is Joel 3:9-16, `Rom. 13:0` (AMS 27.10) is Romans 13:9 as Jones
printed the same sentence in *The Two Laws* (TTL 1.13), and `Heb. 9:0` (SITI
441.17) is Hebrews 9:9. Only the citation index uses a correction: the text
stays as printed. 316 citations name a chapter or a first verse that does not
exist ("Jer. 16:48" for Ezekiel, "Ps. 36:16" for Psalm 37:16); they are the
authors' own slips, kept as printed, and match no search.

Webster's 1828 Dictionary comes from `data/webster1828.jsonl.gz` when it is
there: the CD-ROM's whole dictionary, 70,568 entries, written by
`webster_from_cdrom.py` from the egw-research index. Otherwise it comes from
`en_NWAD.epub`, one entry per heading with the headword split from its
definition; that EPUB ends at EXISTENCE, so it covers A to E: 22,927 entries.

## 7. The database

`egw2.sqlite` uses the egw-research schema, so the two servers share most of
their code.

| Table | Holds |
|---|---|
| `works` | One row per work: code, title, year, section, library, author, number of paragraphs, file, `cited_by` (`page`, `date`, `paragraph`, or `embedded` for the Pioneers) |
| `paras` | One row per paragraph or unnumbered line: reference, code, page, page label, paragraph number, date, heading, subheading, `main` (0 = editorial), text, `source` |
| `paras_fts` | FTS5 full-text index of `paras.text` (`unicode61`, diacritics removed) |
| `scripture` | Bible citations: paragraph, book, chapter, first and last verse |
| `webster`, `webster_fts` | Webster's 1828 entries and their full-text index |
| `meta` | Build date, source and schema (`5-epub`) |
| `topics`, `topic_lines`, `sindex`, `biblio` | Present for compatibility with the egw-research schema; empty |

A build takes about 80 seconds (40 without the Pioneers) and writes
`egw2.sqlite.new` first, then renames it. With the Pioneers the index is about
1 GB: 1,050 works and 953,309 paragraphs, 930,959 of them with references.

## 8. Books rebuilt from PDFs

Five pamphlets (PH045, PH083, PH088, PH141, PH153) came from egwwritings.org
as EPUBs with no text. `pdf2epub.py` rebuilds them from the White Estate's
PDFs, which carry the printed page numbers as margin markers:

1. `pdftotext -layout` gives each page with its indents.
2. The title page, "Information about this Book", the contents, running heads
   (page number and title, which wrap onto two lines for long titles) and
   footers are dropped.
3. A first-line indent starts a paragraph; a centred line is a heading,
   byline or signature.
4. A line-end hyphen is joined when the vocabulary of the existing index
   knows the joined word better than the hyphenated one ("unques-tioning" →
   "unquestioning"; "self-denial" stays).
5. The result is written as an EPUB in the White Estate's own layout, so
   `build_index.py` reads it like the others.

A marker on a paragraph's first line is ambiguous: the page turned either at
the start of that line (the paragraph begins on the new page) or inside it
(it begins on the page before). The pamphlets do both. `--reference` names an
index of the same work, the CD-ROM's `egw.sqlite`, to settle each case;
without one the paragraph is taken to begin on the new page. With it, 138 of
the 139 references match the CD-ROM.

## 8b. The Adventist Pioneers

The Words of the Adventist Pioneers exist as EPUBs nowhere, so `apl2epub.py`
makes them from the index of egw-research, which parsed them from the CD-ROM's
export (`apl-wap.txt`). It writes one EPUB per work, 399 in all, as
`data/apl_CODE.epub`: the prefix keeps codes such as GCB, which also name
Ellen White works, apart from the White Estate's files.

Their references can't be rebuilt from page breaks: they are the CD-ROM's own
(`1846 ORLC, LOM 36.1`, `November 6, 1856 UrSe, ARSH 4.1`, `ND JNA, DSD
4.1`), with the year or date, the author's code and page.paragraph, and the
paragraph numbering starts again on every page of every issue. So each
paragraph carries them as attributes:

```html
<p class="standard-indented" data-ref="1846 ORLC, LOM 36.1" data-code="LOM"
   data-page="36" data-para="1" data-date="1846" data-heading="Endorsements — ..."
   data-main="1" data-author="Crosier, Owen Russell Loomis">I believe the Sanctuary ...</p>
```

`build_index.py` reads them as they are for works marked `"refs": "embedded"`
in `works.json`, instead of applying the page and class rules of section 3.
The Pioneer Library's dedications and author biographies, which had no
reference on the CD-ROM, stay unnumbered with `data-main="0"`. The files open
in any EPUB reader, each chapter or article under its heading.

`server.py` finds a Pioneer reference by its stored text, so every form the
CD-ROM uses works, including an issue known only by month (`February 1851
JWe, ARSH 41.2`) and the occasional space before the comma (`April 1896 ,
GCB 730.4`). `LOM 36.1` works too.

## 9. The server

`server.py` speaks JSON-RPC over standard input and output (protocol versions
2025-06-18, 2025-03-26 and 2024-11-05). It opens the index read-only. If
`egw2.sqlite.new` exists when it starts, it renames it to `egw2.sqlite`
first, so a rebuild can be made while Claude Desktop is running and takes
effect at the next start. Results are cut at 60,000 characters. Set
`EGW2_DB` to use an index elsewhere.

## 10. How it was verified

- **Against the CD-ROM index.** For the 391 works in both collections, 95.0%
  of the CD-ROM's 269,588 references point to the same paragraph
  (`tests/compare_with_cdrom.py`). Most of the rest are edition differences:
  the White Estate has re-edited some books since 2008, the CD-ROM files
  *Present Truth* items under RH, and a few codes name different works.
- **Against egwwritings.org.** The disputed rules (letter lines, source lines
  in Manuscript Releases, "(Concluded.)" in periodicals) were checked against
  the references the site prints.
- **The Pioneers against the CD-ROM index.** `tests/compare_apl.py` compares
  all 399 works paragraph by paragraph, in order: reference, text, date,
  page, paragraph number, author, headings and editorial flag. All 542,456
  match; the only change is one stray form feed in *American Sentinel*, which
  becomes a space.
- **The test suites** in `tests/`: integrity of the index, 145 checks of
  every tool over stdio, and worst-case timings (every call under 3 seconds,
most well under 1).
