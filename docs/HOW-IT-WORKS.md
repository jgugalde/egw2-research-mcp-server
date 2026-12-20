# How it works

`build_index.py` reads the White Estate's EPUB books in `data/`, and the
Adventist Pioneer EPUBs that `apl2epub.py` makes from the CD-ROM index and
`aplsite2epub.py` refreshes from the site's text, and writes one SQLite
full-text index, `egw2.sqlite`. `server.py` serves that index to Claude
over the Model Context Protocol. Both use only the Python standard library.

```
data/en_CODE.epub ──┐
works.json ─────────┤
data/en_CODE.pdf ───┼─> build_index.py ──> egw2.sqlite ──> server.py ──> Claude Desktop
  (via pdf2epub.py) │                                       (stdio)
data/apl_CODE.epub ─┘
  (via apl2epub.py from egw-research's egw.sqlite,
   then aplsite2epub.py from the site's Pioneer Library)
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
| `rebuilt_from` | For EPUBs rebuilt from a PDF, the PDF's name; for the Pioneers, the CD-ROM export or, where `aplsite2epub.py` rebuilt them, the site's package; for the Letters and Manuscripts and the other site titles, the site's content package |
| `headings` | `section+chapter` where chapters restart in every section, as in the *SDA Bible Commentary*: headings read "Genesis, Chapter 3" and comments are indexed by verse (section 6) |
| `refs` | `embedded` for the Pioneers, the Letters and Manuscripts and the other titles made from the site's text: each paragraph carries its reference (sections 8b–8e) |
| `notes` | `sources` for the titles made by `site2epub.py`: their notes are the paragraphs' sources (section 8d); `inline` for the Pioneers made by `aplsite2epub.py`: each note is added to the end of its paragraph's text (section 8e) |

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
28,000 paragraphs, beside the 15,764 with notes. The Bible Commentary's Ellen
G. White comments and *Lift Him Up* put it in parentheses at the end instead
("...would not longer restrain Himself (MS 15, 1906)."); outside the
periodicals and the letters and manuscripts, what is inside such closing
parentheses is put through the same tests, for 2,504 more. `egw2_from_source` searches
the column: first for the citation as written (punctuation and a leading
"The" ignored; a book code with a page, "7T 14" or "MH 349", is read as its
title), then, if nothing matches, for notes with all the words and every
number whole, colon kept, so "7:14" never matches "5:146". For a letter or
manuscript it first names the document itself in the Letters and Manuscripts
volumes, with the editors' note on where it was published, then lists the
notes that give it as "Manuscript", "Ms" or "MS" ("Letter", "Lt" or "Ltr")
with that number and year, and no looser match.

## 6. Bible citations and Webster

Bible references written as book chapter:verse ("John 3:16", "Isaiah 58:13,
14", "Rev. 14:6-12") are detected in every paragraph by the same code as in
egw-research and stored in the `scripture` table: 199,955 citations, 90,461
of them in the Pioneers (whose refreshed books spell Bible books out, as in
"Revelation 5:1", where the CD-ROM often had "Rev. 5:1" or no book at all).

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

Three misprints in the Pioneer periodicals are corrected by hand in
`SCRIPTURE_FIXES`, with the evidence for each: `Joel 3:0=16` (ARSH 824.2) is
Joel 3:9-16, `Rom. 13:0` (AMS 27.10) is Romans 13:9 as Jones printed the same
sentence in *The Two Laws* (TTL 1.13), and `Heb. 9:0` (SITI 441.17) is Hebrews
9:9. Only the citation index uses a correction: the text stays as printed. (A
fourth, `Rev. 0:1` in SSP 101.2, already reads "Revelation 5:1" in the site's
text.) 232 citations name a chapter or a first verse that does not exist ("Jer. 16:48" for Ezekiel, "Ps. 36:16" for Psalm 37:16); they are the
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

A build takes about 90 seconds and writes `egw2.sqlite.new` first, then
renames it. With everything the index is about 1.3 GB: 1,162 works and
1,231,104 paragraphs, 1,141,961 of them with references, and 199,955 Bible
citations.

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

Most of these EPUBs are then rebuilt from the site's text, with the same
references (section 8e).

## 8c. Letters and Manuscripts

The White Estate's 25 bound volumes of Ellen White's letters and manuscripts
(`1LtMs` … `25LtMs`, 1844–1915) can be read on egwwritings.org but have no
EPUB. The site's reader downloads each volume as a ZIP of JSON files (one per
chapter, every paragraph with its type, class and reference), from the link
the catalogue gives as `download` (`/content/books/13961/download`, which
redirects to a file named with its MD5 hash). `ltms2epub.py --download`
fetches the 25 packages into `data/ltms_json/` and checks each against that
hash; then it follows each volume's chain of paragraphs (`id_next`) and
writes `data/en_NLtMs.epub`.

A volume is laid out by year (`h2`), then Letters and Manuscripts (`h3`), then
document (`h4`, "Lt 70, 1891"). Each document opens with unnumbered lines
(addressee or title, place, date, and a note on where it was copied from or
published), then her numbered paragraphs. The site's reference is per
document, `7LtMs, Lt 70, 1891, par. 1`, so it is carried as attributes, as for
the Pioneers:

```html
<p class="standard-indented" data-ref="7LtMs, Lt 70, 1891, par. 1" data-code="7LtMs"
   data-para="1" data-doc="Lt 70, 1891" data-date="1891-05"
   data-heading="Lt 70, 1891 — White, W. C. — Petoskey, Michigan — May 1891"
   data-main="1">[First four pages missing.] Today I am not feeling very well ...</p>
```

| From the package | In the EPUB and the index |
|---|---|
| Numbered paragraph (`refcode_short` ends in `par. N`) | `data-ref`, `data-para`; her text (`main` = 1) |
| Addressee, title, place, date, "Copied from" line, `*****` | Unnumbered, editorial (`main` = 0), searched with `include_editorial` |
| Section heading inside a document (`h5`, `h6`) | The subheading of the paragraphs under it; it shares its paragraph number with the paragraph after it, so it is not numbered itself |
| The document's date (`start` of its date line) | `data-date` as ISO (`1891-05`, `1891-05-27`): year filters and date order use it. Undated documents ("ND") take the year they are filed under |
| Notes (`<sup class="footnote">`) | EPUB footnotes, not indexed as paragraphs |
| Links to books and the Bible | Kept as spans with their title; the site's internal ids are dropped |
| Words written in between the lines, in angle brackets | Kept as printed: “The Lord &lt;has instructed&gt; me” |

`tests/check_ltms.py` reads every EPUB with the indexer's own reader and
compares it with the packages: all 200,768 paragraphs in order with the same
text, all 150,059 references, all 2,003 notes and all 9,373 document headings.
A sample of paragraphs was also compared with the live site.

`server.py` reads `Lt 70, 1891, par. 1`, `Ms 75, 1897, pars. 2-4`,
`Letter 86, 1906` (the whole document) and `7LtMs, Lt 70, 1891, par. 1`; the
year names the volume. Compilations cite these documents by the pages of the
original ("Letter 86, 1906, 3"), which the volumes do not number, so that form
returns the whole document with a note saying so.

## 8d. Other titles from the site's text

`site2epub.py` does the same for the rest of the site's English titles that
have no EPUB. It reads the site's catalogue (`/content/books?lang=en`, 1,505
titles, and the folder tree), keeps the titles of the EGW Writings and
Reference collections that anyone may download (80), and writes each as
`data/en_CODE.epub`, with every paragraph's reference as attributes, as in
section 8c. The packages have the same layout as the letters', so the same
cleaner reads them.

| From the package | In the EPUB and the index |
|---|---|
| `refcode_short` `CR 5.2`, `FJAJ i.3` | `data-ref`, page and paragraph |
| `EGWD abstemious.2` (a dictionary entry) | `data-ref`, the headword as the page label |
| A heading's reference (`CR 5`), `PH077 .0`, `LtsIdx` | No reference: the site numbers no paragraph there |
| `LifeBoat September 1,  1909.0` | No reference: every paragraph of *The Life Boat* is paragraph 0 on the site |
| `h2`–`h3` · `h4`–`h6` | The paragraph's heading · subheading |
| Under a Preface, Foreword, Introduction ...; wholly in `non-egw-*` spans | Editorial (`main` = 0), as in section 5 |
| `<sup class="footnote">`, `"chapterendnote"` | EPUB footnotes and endnotes; the index keeps them as the paragraph's source (`"notes": "sources"` in `works.json`), and finds a source printed in Ellen White's text as in section 5 |
| Lists (`ul`, `ol`) | One block per item, the list's reference on its first |

`works.json` gets each title in its library and collection (`PLACE` in the
script) and labels the adaptations as their forewords do: *The Conflict*
series (2024) adapts *Patriarchs and Prophets*, *Prophets and Kings*, *The
Desire of Ages*, *The Acts of the Apostles* and *The Great Controversy* "in
today's language". *Christ Our Saviour* gets no EPUB: its only text is "Please
see Story of Jesus". The Topical Index is written as an EPUB (301,539 lines)
but skipped by the index, like the Scripture Index: it is an index, not text.

`tests/check_site.py` reads every EPUB with the indexer's reader and compares
it with its package: all 365,579 paragraphs, 353,983 references and 8,753
notes. Ten paragraphs from different titles were also compared with the live
site.

## 8e. The Pioneers from the site's text

egwwritings.org has the Adventist Pioneer Library too (676 titles), as
packages like the letters', from the same 2008 work: the same pages and
paragraph numbers, in a newer, edited form. Typographic quotes and dashes
replace `"` and `--`, abbreviated Bible books are spelled out ("Ex. 24:4,7"
becomes "Exodus 24:4, 7"), footnotes are notes instead of text run into the
paragraph ("... seek for it." 35) Ibid., p. 88."), and there are small
corrections ("the Nestorians" for the CD-ROM's "the Nestorius"). Of the CD-ROM
paragraphs that have a reference, 91% are at the same reference on the site,
and 76% of those have identical text.

`aplsite2epub.py` rebuilds the CD-ROM's books, pamphlets, study guides,
letters and sermon from these packages, with `site2epub.py`'s writer and two
hooks:

| Step | How |
|---|---|
| References | Each numbered paragraph takes the site's page and paragraph and the CD-ROM's year and author from the CD-ROM paragraph with that page and paragraph, else from the one before: `CRBJ 5.2` becomes `1865 JNA, CRBJ 5.2`. Page labels such as `76A` and `III` are kept. |
| Date, author | From the same CD-ROM paragraph, so year filters and authors stay as before |
| What the site lacks | A CD-ROM paragraph is found by its reference, or its text anywhere in the site's (notes included), or the same text edited in a site paragraph nearby (75% alike). The rest, 552 in all (book indexes, the CD-ROM's author biographies, a few paragraphs), are kept after the site paragraph they followed, as the CD-ROM had them. |
| Notes | EPUB footnotes. `build_index.py` adds each to the end of its paragraph's text, `[Note: ...]` (`"notes": "inline"` in `works.json`), so they are searched as the CD-ROM's inline notes were. |
| Editorial | Numbered paragraphs are main text, unnumbered lines editorial, as on the CD-ROM |

The CD-ROM's EPUBs it replaces go to `data/apl_cdrom/`, where it reads them on
the next run. It also adds nine titles the CD-ROM lacks (*Waggoner on Romans*,
the 1909 *Daniel and the Revelation*, *The Divine-Human Family*, *Footprints of
Faith*, Butler's *Leadership*, *Lessons on Faith*, *The Story of Our Health
Message*, *Passion, Purpose & Power*, *Communion With God*), their references
made the same way from the year and the author's CD-ROM code (`1896 EJW, WOR
4.1`).

It leaves as they are the 39 periodicals (the site splits them into volumes and
per-author extracts, pages some years differently and lacks others, such as
*The Present Truth* [UK] 1900–1904) and five titles: the site's 1897 *Daniel
and the Revelation* is another printing (11 of its paragraphs read as the
CD-ROM's at the same reference), *The Spade and the Bible* and James White's
letter to L. F. Dimmick are not on the site, and for RCAAS and MWSV2 it has
only a pointer and one paragraph. The rest of the site's titles are the
CD-ROM's under other codes, volumes and extracts of the periodicals, or notes
pointing to another work.

`tests/check_aplsite.py` reads every EPUB with the indexer's reader and checks
it against its package and the CD-ROM edition: all 162,905 paragraphs and
25,983 notes in order as the site has them, every reference with the CD-ROM's
year and author, no reference used twice (save 23 the site itself repeats), and
every one of the CD-ROM edition's 149,893 paragraphs accounted for: 146,848 at
the same reference, the rest elsewhere in the site's text or kept.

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
  the 44 works still taken from the CD-ROM paragraph by paragraph, in order:
  reference, text, date, page, paragraph number, author, headings and
  editorial flag. All 392,563 match; the only change is one stray form feed in
  *American Sentinel*, which becomes a space. The 364 refreshed and new works
  are checked by `tests/check_aplsite.py` (section 8e).
- **The EPUBs made from the site's text against the site.** `tests/check_ltms.py`
  and `tests/check_site.py` read every EPUB with the indexer's reader and
  compare it with the site's packages: all 566,347 paragraphs, 504,042
  references and 10,756 notes match. The packages match the site's hashes,
  and 15 paragraphs sampled from them match the live site.
- **The test suites** in `tests/`: integrity of the index, 201 checks of
  every tool over stdio, and worst-case timings (every call under 3 seconds,
most well under 1).
