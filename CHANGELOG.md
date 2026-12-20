# Changelog

## 2.6.0 — 2026-12-20

`egw2_from_source` finds a letter or manuscript itself, and the sources the
Bible Commentary prints in parentheses.

- **The original first.** For a letter or manuscript (`Manuscript 15, 1906`,
  `Letter 86, 1906, 3`) `egw2_from_source` now names the document in the
  Letters and Manuscripts volumes before the compilations that cite it: its
  reference, title or addressee, place, date and length, how to read it, and
  the editors' note on where it was published ("Portions of this manuscript are
  published in 3BC 1153"). A document the volumes lack is said to be missing.
- **Manuscript, Ms and MS are one** (Letter, Lt and Ltr too), and the number
  must stand next to the word: "Manuscript 15, 1906" no longer matches a note
  that mentions Romans 15 and 1906.
- **Sources in parentheses.** The Ellen G. White comments in the *SDA Bible
  Commentary*, *Lift Him Up* and a few other books end a passage with its
  source in parentheses, not after a dash: "...would not longer restrain
  Himself (MS 15, 1906)." `build_index.py` now takes these as the paragraph's
  source, with the same tests (so "(Psalm 119:126)." is still not one): 2,504
  more paragraphs, mostly in the seven Bible Commentary volumes and LHU.
- `tests/test_tools.py`: 201 checks, 0 failures.

## 2.5.0 — 2026-12-20

The Words of the Adventist Pioneers refreshed from egwwritings.org's Adventist
Pioneer Library, with the CD-ROM's references kept, and nine titles the CD-ROM
lacks.

- **`aplsite2epub.py`** reads the site's Adventist Pioneer Library (676
  titles, `--catalogue`), fetches the packages it needs into `data/apl_json/`
  (each checked against the site's hash) and rebuilds 355 of the CD-ROM's 360
  books, pamphlets, study guides, letters and sermons from the site's newer,
  edited text: typographic quotes and dashes, Bible books spelled out, footnotes
  as notes, small corrections. Each reference keeps the CD-ROM's form
  (`1865 JNA, CRBJ 5.2`), its year and author taken from the CD-ROM paragraph
  with the same page and paragraph. The 552 paragraphs of the CD-ROM edition the
  site lacks (book indexes, author biographies, a few paragraphs) are kept where
  they were. The CD-ROM EPUBs it replaces move to `data/apl_cdrom/`.
- **Nine new titles**: *Waggoner on Romans* (WOR), *Daniel and the Revelation*
  (1909, DAR1909), *The Divine-Human Family* (DHF), *Footprints of Faith* (FF),
  Butler's *Leadership* (Ldrshp), *Lessons on Faith* (LOF_ATJ), *The Story of
  Our Health Message* (SHM), *Passion, Purpose & Power* (PPP) and *Communion
  With God* (CWG).
- **Kept as the CD-ROM has them**: the 39 periodicals (the site splits them
  into volumes and lacks some years, such as *The Present Truth* [UK]
  1900–1904), the 1897 *Daniel and the Revelation* (the site's is another
  printing), *The Spade and the Bible* and James White's letter to L. F.
  Dimmick (not on the site), and RCAAS and MWSV2 (a pointer and one paragraph
  on the site).
- **Index.** Works marked `"notes": "inline"` keep each footnote at the end of
  its paragraph, `[Note: …]`, so the notes are still searched as the CD-ROM's
  inline notes were (18,765 paragraphs). Spelled-out Bible books add citations:
  199,955 in all (was 172,093). The CD-ROM's misprint "Rev. 0:1" (SSP 101.2) is
  corrected in the site's text, so its fix is dropped.
- `site2epub.write_epub` takes `fix` and `extra` hooks, which
  `aplsite2epub.py` uses for the references and the kept paragraphs.
- `apl2epub.py --update-works` leaves the refreshed titles' entries alone.
- `tests/check_aplsite.py` checks the 364 EPUBs: every paragraph, list item and
  note of the site in order, every reference with the CD-ROM's year and author,
  and every one of the CD-ROM edition's 149,893 paragraphs accounted for
  (146,848 at the same reference). `tests/compare_apl.py` now compares the 44
  works still taken from the CD-ROM. `tests/test_tools.py` adds 10 checks (194).
- The index: 1,162 works, 1,231,104 paragraphs (555,465 Pioneer), 199,955 Bible
  citations.

## 2.4.0 — 2026-12-20

Ellen White's *Letters and Manuscripts*, the White Estate's 25 bound volumes
(1844–1915), and 79 other titles that egwwritings.org shows but offers no EPUB
of.

- **`ltms2epub.py`** fetches the site's own content packages for the 25 volumes
  (`--download`, into `data/ltms_json/`, each checked against the site's hash)
  and writes `data/en_1LtMs.epub` … `en_25LtMs.epub`: 9,373 documents, 200,768
  paragraphs, 150,059 of them numbered with the site's reference
  (`7LtMs, Lt 70, 1891, par. 1`), and 2,003 notes as EPUB footnotes.
  `--update-works` adds them to `works.json` (library `EGW`, section
  `LETTERS AND MANUSCRIPTS`). `tests/check_ltms.py` checks every paragraph,
  reference, note and document heading against the packages.
- **Index.** The volumes use embedded references, like the Pioneers. Each
  paragraph carries its document's heading (number, addressee or title, place,
  date) and its date, so year filters and date order use the date of the
  letter, not of the volume. The addressee, place, date and "Copied from" lines
  are editorial. Footnotes of embedded works are no longer indexed as
  paragraphs. 34,549 Bible citations in the letters.
- **`egw2_get`** reads `Lt 70, 1891, par. 1`, `Ms 75, 1897, pars. 2-4`,
  `Letter 86, 1906` (the whole document) and the site's `7LtMs, Lt 70, 1891,
  par. 1`; the year names the volume. A compilation's page citation
  ("Letter 86, 1906, 3") returns the whole document with a note. A year outside
  1844–1915 says so.
- `tests/check_index.py` accepts the letters' interlineations in angle brackets
  ("The Lord &lt;has instructed&gt; me"), which are the text, not leftover tags.
- **`site2epub.py`**, for the site's other English titles without an EPUB. It
  reads the site's catalogue (1,505 English titles, 837 without an EPUB), keeps
  those of the EGW Writings and Reference collections that anyone can download
  (80), fetches their packages into `data/site_json/` (each checked against
  the site's hash) and writes 79 EPUBs (*Christ Our Saviour* only points to
  *The Story of Jesus*). `--update-works` adds them to `works.json`:
  - `EGW`: *Christian Service* vol. 2, *Principles for Christian Leaders*,
    *The Three Angels' Messages*, *Jesus, Name Above All Names*, *Story of
    Hope*, *Story of Redemption* (Easy English), *The Conflict* series (1TC–5TC,
    labelled as adaptations), T21, T25, PH077, *The Life Boat*, and the
    annotated *Ellen G. White Letters and Manuscripts*, vol. 1;
  - `REF`: *Counsels for Youth* (11), *My Journey to Life* and *28 Fundamental
    Beliefs* (new collections `COUNSELS FOR YOUTH` and `ADVENTIST BELIEFS`),
    *The Pocket Ellen G. White Dictionary*, two *The Gift of Prophecy* titles,
    and the Letters and Manuscript File Indexes;
  - `DOC`: 12 research documents; `HIST`: Josephus (2) and *The Pilgrim's
    Progress*.
  The Topical Index is made but not indexed (an index, not text). Notes and
  chapter endnotes become the paragraph's source, as in the other books: 7,971
  paragraphs. `tests/check_site.py` checks every paragraph, reference and note.
- The index: 1,153 works, 1,218,095 paragraphs, 172,093 Bible citations.
- Tests: `tests/test_tools.py` 184 checks.

## 2.3.0 — 2026-12-20

Fixes for the differences found comparing this index with egw-research.

- **Webster's 1828, A to Z.** `webster_from_cdrom.py` copies the CD-ROM's whole
  dictionary (70,568 entries) from the egw-research index to
  `data/webster1828.jsonl.gz`; `build_index.py` loads it in place of the
  EPUB, which ends at EXISTENCE (22,927 entries). Without it the index is as
  before, and `egw2_define` says when a word after E is missing for that reason.
- **Sources printed in the text.** A citation after a dash at the end of a
  paragraph ("...—Testimonies for the Church 7:14 (1902).") is now the
  paragraph's source when it starts with an Ellen White title or code, a
  letter or manuscript number or a periodical, and is not a Bible reference:
  28,000 more paragraphs in 140 works (Evangelism, Last Day Events, Mind,
  Character, and Personality, the Manuscript Releases ...), beside the
  15,764 with source notes.
- **`egw2_from_source`.** The fallback keeps numbers whole, colon and all:
  "7:14" finds "7:14 (1902)" and "7:14, 15" but no longer "5:146, 147" or
  "Dec. 7, 14". A book code with a page is read as its title ("7T 14" ->
  "Testimonies for the Church 7:14", "MH 349" -> "The Ministry of Healing,
  349"). Typographic and plain apostrophes match each other.
- **`works.json`.** Publication years for the 31 Ellen White books that had
  none (from the White Estate's title pages and the books' forewords), so
  year filters and chronological order include them. Modern adaptations
  (Humble Hero, Love Under Fire, Steps to Jesus, True Education ...),
  condensations (From Eternity Past, From Here to Forever ...) and the
  devotionals with inclusive wording (Homeward Bound, From the Heart) say so
  in brackets after their title, as their forewords do. *A Call to Stand
  Apart* is two works: `AC` is the paraphrase in today's language and `CSA`
  Ellen White's original wording; their titles now say which is which.
- Tests: `tests/test_tools.py` 154 checks.

## 2.2.0 — 2026-12-20

Nine more Ellen White books, found missing by comparing `data/` with the
White Estate's collection page (all 1,505 English titles, 658 of them EPUBs):

- *Ellen G. White Comments, SDA Bible Commentary*, vols. 1–7 and 7A (`1BC`
  … `7BC`, `7ABC`), from the Bible › Commentaries collection, and *Christian
  Service* (`ChS`; listed on the site as `1ChS`, whose download link fails, so
  the file is `en_ChS.epub`). 5,086 numbered paragraphs; 98.6% of the CD-ROM's
  references to them point to the same paragraph.
- `works.json` `"headings": "section+chapter"`: the commentary's headings read
  "Genesis, Chapter 3" instead of a bare "Chapter 3", and each comment is
  indexed under the verse it comments on (6,636 citations), so
  `egw2_scripture` finds it.
- Index: 1,050 works, 953,309 paragraphs, 930,959 with references; 120,882
  Bible citations. The other works are unchanged.
- Tests: `tests/test_tools.py` 145 checks. `data/README.md` says where these
  books are on the site.

## 2.1.1 — 2026-12-19

Bible citations (`build_index.py`):
- The four misprinted citations in the Pioneers that 2.1.0 dropped are now
  indexed as meant (`SCRIPTURE_FIXES`): Revelation 5:1 (SSP 101.2), Joel 3:9-16
  (ARSH 824.2), Romans 13:9 (AMS 27.10) and Hebrews 9:9 (SITI 441.17).
- Citations are checked against the verses in each chapter. A verse list no
  longer takes a following page or note number as a verse ("Ex. 20:18, 241"),
  a range drops a stuck-on footnote digit or ends with its chapter, a range
  into the next chapter with its colon lost is split ("2 Kings 6:24-720" =
  6:24-7:20), and a footnote number run into a verse is removed ("John
  19:3414"). Before, 412 citations ran past their chapter's last verse and
  showed up for verses they never cited; now none do, and 480 citations that
  pointed at no verse now point at the right one.
- 114,246 citations in all, 62,599 in the Pioneers (the CD-ROM index has
  62,598). 316 authors' slips that name no real verse are kept as printed.

EPUBs (`apl2epub.py`): characters XML forbids are written as spaces, so every
Pioneer EPUB is valid XML (`apl_AMS.epub` had one form feed).

Tests: `tests/check_index.py` checks citation ranges and the four corrections;
`tests/test_tools.py` 140 checks; `tests/compare_with_cdrom.py` leaves the
Pioneers to `tests/compare_apl.py`.

## 2.1.0 — 2026-12-19

The Words of the Adventist Pioneers are now in the index.

- `apl2epub.py` writes the 399 Pioneer works (243 books, 106 pamphlets, 39
  periodicals, 6 letter collections, a sermon and 4 study guides) as EPUBs,
  `data/apl_CODE.epub`, from the egw-research index of the EGW Research 2008
  CD-ROM. Each paragraph keeps the CD-ROM's reference, date, author, headings
  and editorial flag as data attributes.
- `build_index.py` reads those attributes for works marked `"refs":
  "embedded"` in `works.json`, so all 542,456 Pioneer paragraphs and their
  536,602 references match the CD-ROM exactly (`tests/compare_apl.py`). One
  stray form feed in *American Sentinel* becomes a space. Missing Pioneer
  EPUBs are reported in one line, and the index builds without them.
- Bible citations with chapter or verse 0 (misprints such as "Rev. 0:1") are
  dropped. 114,227 citations in all, 62,594 of them in the Pioneers (see 2.1.1).
- `server.py` 2.1.0: library `APL` (also "pioneers") in every tool;
  `egw2_get` and `egw2_context` read the CD-ROM's references
  (`1846 ORLC, LOM 36.1`, `November 6, 1856 UrSe, ARSH 4.1-3`,
  `ND JNA, DSD 4.1`, `April 1896 , GCB 730.4`) as well as `LOM 36.1`; the
  Pioneer Library's dedications and author notes show as `[no reference]`.
  Searches still cover Ellen White's writings unless a library is named.
- Index: 1,041 works, 948,221 paragraphs, 925,873 with references; about 1 GB,
  built in about 80 seconds.
- Tests: `tests/compare_apl.py`; `tests/test_tools.py` now 137 checks;
  `tests/check_index.py` allows the 4,818 references the CD-ROM itself repeats
  and the six codes shared by an Ellen White work and a Pioneer work.

## 2.0.0 — 2026-12-19

First release of the EPUB edition, a companion to egw-research-mcp-server
1.3.0 (the EGW Research 2008 CD-ROM edition). Index schema `5-epub`.

Index (`build_index.py`):
- Builds `egw2.sqlite` from the White Estate's EPUBs on egwwritings.org: 642
  works in seven libraries (`EGW`, `BIO`, `REF`, `DOC`, `STOR`, `SG`, `HIST`),
  405,765 paragraphs and lines, 389,271 with references.
- Rebuilds printed references from the EPUBs' page breaks (both the XHTML and
  the older HTML styles, and `page-map.xml`): `{AH 21.3}`, roman front pages
  `{ApM iii.2}`, periodicals `{RH, November 21, 1907 par. 3}`, and `{IRI ¶1}`
  for works without pages.
- Rules for which lines get a paragraph number, measured against the CD-ROM
  index and checked on egwwritings.org: letter headings, signatures, centred
  editorial lines, poem sources and devotional passage lines are kept but
  unnumbered; text continued after a page break, quoted poem lines and lone
  source lines are joined to the paragraph before.
- Keeps each compilation paragraph's printed source (15,764 paragraphs).
- 51,633 Bible citations; Webster's 1828 Dictionary, A to E (22,927 entries).
- `works.json`: an editable catalogue of every EPUB's library, collection,
  year and author, with `skip` for files to leave out.

New tools and changes from egw-research:
- Tools renamed `egw2_*` so both servers can run together.
- `egw2_from_source`: find the compilation paragraphs drawn from an original
  (exact citation first, then all the words).
- Every result shows its source line where the book prints one, and
  unnumbered lines with their page.
- Study guides library `SG`; asking for the Pioneers library (`APL`) explains
  where to find it.
- `egw_topic` and `egw_bibliography` are not included (no such data in the
  EPUBs).

PDF rebuild (`pdf2epub.py`):
- Rebuilds an EPUB from a White Estate PDF when the EPUB is empty; used for
  PH045, PH083, PH088, PH141 and PH153 (138 of 139 references match the
  CD-ROM).

Tests:
- `tests/check_index.py`, `tests/test_tools.py` (122 checks),
  `tests/test_quick.py`, `tests/test_performance.py` and
  `tests/compare_with_cdrom.py` (94.9% of the CD-ROM's references match).
