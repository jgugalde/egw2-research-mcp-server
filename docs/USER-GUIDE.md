# EGW2 Research connector: user guide

For version 2.6.0. Tool parameters are in [TOOLS.md](TOOLS.md), the build and reference rules in [HOW-IT-WORKS.md](HOW-IT-WORKS.md), and a one-page summary in [QUICK-REFERENCE.md](QUICK-REFERENCE.md).

## What the connector is

EGW2 Research lets Claude search, read and quote Ellen G. White’s writings as the White Estate publishes them today on egwwritings.org. It also holds her letters and manuscripts, the White Estate’s 25 bound volumes from 1844 to 1915, and the Words of the Adventist Pioneers, converted from the EGW Research 2008 CD-ROM, with their books in the newer text of egwwritings.org’s Adventist Pioneer Library. It runs on your own computer from 651 White Estate EPUB books, 103 more that the site shows without an EPUB (the 25 volumes of *Letters and Manuscripts*, *Principles for Christian Leaders*, *Counsels for Youth* and others, made into EPUBs from the site’s own text) and 408 Pioneer works, and sends nothing over the network.

It is the companion of the **egw-research** connector ([egw-research-mcp-server](https://github.com/jgugalde/egw-research-mcp-server)), which is built from the EGW Research 2008 CD-ROM. Both can run at once: the new tools are named `egw2_…`, the old ones `egw_…`.

| Library | Code | What it holds | Paragraphs |
| --- | --- | --- | --- |
| Ellen G. White writings | `EGW` | Books, her comments in the *SDA Bible Commentary*, 67 periodicals, pamphlets, the original Testimony pamphlets, Manuscript Releases, her letters and manuscripts (9,373 documents, 1844–1915), collections, modern adaptations | 535,859 |
| Biography | `BIO` | A. L. White’s six volumes, *Woman of Vision*, *EGW in Europe* | 21,772 |
| Reference works | `REF` | *Messenger of the Lord*, *Ellen G. White and Her Critics*, *The Pocket Ellen G. White Dictionary*, the letters and manuscripts file indexes, *Counsels for Youth*, *My Journey to Life* and others | 57,352 |
| Research documents | `DOC` | White Estate papers on the sanctuary, 1888, tithe, the shut door and more | 17,194 |
| Stories | `STOR` | Stories about Ellen White | 4,337 |
| Study guides | `SG` | Study guides to 29 of her books | 12,081 |
| Historical works | `HIST` | D’Aubigné, Edersheim, Foxe, Luther, Wylie, Josephus, Bunyan | 27,044 |
| Adventist Pioneers | `APL` | James White, Bates, Andrews, Uriah Smith, Loughborough, Waggoner, Jones and others: 251 books, 107 pamphlets, 39 periodicals (the *Review and Herald* 1850–1904, *The Present Truth*, the General Conference Bulletins …), letters, a sermon and study guides | 555,465 |

Searches cover the `EGW` library unless you ask for another. The index also has Webster’s 1828 Dictionary (the whole dictionary when it was built with `webster_from_cdrom.py`).

**Which connector to use**

| You want | Use |
| --- | --- |
| The current White Estate editions, books published after 2008, study guides | EGW2 (`egw2_…`) |
| Where a compilation paragraph came from, or where a passage was reprinted | EGW2 (`egw2_from_source`) |
| A letter or manuscript itself, read in full (Lt 70, 1891) | EGW2 |
| The Adventist Pioneers (James White, Bates, Andrews, Uriah Smith …) | EGW2 (`library: APL`) for the site’s newer text of the books and nine more titles; egw-research for the CD-ROM’s text. The references are the same |
| The Topical Index, the Scripture Index, the Bibliography | egw-research |

## Getting started

You don’t call the tools yourself: ask Claude in plain words, and it picks the tool. Naming the connector (“using EGW2”) makes sure Claude uses this one rather than the CD-ROM connector.

Good first questions:

- “Using EGW2, what does the index contain?” (runs `egw2_about`; a quick check that the connector is running)
- “Using EGW2, find where Ellen White uses the phrase *righteousness by faith*.”
- “Give me the exact text of AH 21.3 and where it was first published.”
- “Show RH, February 27, 1866 par. 1 with the paragraphs around it.”
- “Which compilations reprint *The Ministry of Healing*, page 349?”
- “How often does she use *health reform* in the Review and Herald, by decade?”

Tips that make answers better:

- **Ask for references.** Every paragraph comes back with its reference in braces, such as {AH 21.3}. Ask Claude to quote only text the tool returned and to give that reference.
- **Name the library when it isn’t Ellen White’s own writing:** “in the biography”, “in the research documents”, “in the historical works”, “in the pioneers”, or “in all libraries”.
- **Narrow early.** A book code (“in *Steps to Christ*”), a collection (“in the periodicals”) or a year range turns thousands of hits into a few dozen.
- **Ask for whole paragraphs** when you want to read rather than scan; searches show short snippets unless you do.

## Searching

`egw2_search` finds paragraphs by their words and returns each with its reference, its place in the book and, for compilations, its original source. Results come 20 at a time (up to 100), best match first.

**How words are matched**

| Mode | Finds | Example request | Example result |
| --- | --- | --- | --- |
| all words (default) | Paragraphs containing every word, in any order | “Waldenses Piedmont in the historical works” | 40 paragraphs, e.g. {FBOM 61.3} |
| phrase | The exact words in order | “the phrase *righteousness by faith*” | 58 paragraphs |
| any word | Paragraphs with at least one of the words | “sanctify or justify” |  |
| near | All the words within a set distance | “*faith* within 5 words of *obedience*” |  |
| prefix `*` | Every word starting with it | “*sanctif\** in Steps to Christ” | sanctify, sanctified, sanctifying: {SC 101.2}, {SC 78.2} |
| advanced | SQLite FTS5 syntax, e.g. `faith NOT works` |  |  |

Accents and capital letters don’t matter: *Aubigne* finds *D’Aubigné*. A phrase in quotation marks inside an ordinary search is kept together: `"the third angel" Sabbath`.

**Narrowing a search**

| Filter | What it does | Example |
| --- | --- | --- |
| Library | Which library: `EGW` (default), `BIO`, `REF`, `DOC`, `STOR`, `SG`, `HIST`, `APL`, or `all`; several with commas | “in the biography”, “in the pioneers”, `library=EGW,APL` |
| Works | Only these book codes | “in DA and GC” |
| Collection | `BOOKS`, `PERIODICALS`, `PAMPHLETS`, `MANUSCRIPT RELEASES`, `LETTERS AND MANUSCRIPTS`, `MISCELLANEOUS COLLECTIONS` and the other libraries’ collections | “only in the periodicals” |
| Years | Issue year for periodicals, the date of a letter or manuscript, otherwise the book’s publication year | “from 1888 to 1890” |
| Editorial text | Forewords, prefaces and compilers’ notes are left out unless you ask | “include editorial text” |

**Order and paging**

- *relevance* (default): the best matches first.
- *chronological*: oldest first, by issue date or publication year. “*health reform* in the Review, oldest first” starts at {RH, February 20, 1866 par. 20}.
- *canonical*: in book order, as the paragraphs stand in each work.
- Ask for “the next 20” (or “results 41 to 60”) to page on; the result says when there are more.

One thing to know about years: compilations carry their compilation year, not the year she wrote each passage. *The Adventist Home* counts as 1952 even where a paragraph comes from 1875.

Another, about wording: some books are not her exact words, and say so in brackets after their title in every result. Adaptations in today’s language (*Humble Hero*, *Love Under Fire*, *Steps to Jesus*, *The Conflict* series …) are marked “not her exact words”, condensations (*From Eternity Past*, *From Here to Forever* …) “her words, abridged”, and devotionals with inclusive wording (*Homeward Bound*, *From the Heart* …) “Gender Neutral - See FOREWORD”. *A Call to Stand Apart* comes twice: `AC` is the paraphrase, `CSA` her original wording. Quote from the original book.

## Looking up references

`egw2_get` returns the exact text for a reference, which makes it the tool for checking a quotation before you use it. Write references the way they are printed; braces, capital letters and dashes don’t matter.

| You write | You get |
| --- | --- |
| `AH 21.3` | One paragraph: page 21, paragraph 3 |
| `{AH 21.3}` | The same; braces copied from a citation are fine |
| `AH 21.2-4` | Paragraphs 2 to 4 of page 21 |
| `AH 21` | The whole page |
| `SC 57-58` | Pages 57 and 58 |
| `SC 57.2-58.1` | From one paragraph to another, across pages |
| `DA 281-3` | Index shorthand for pages 281 to 283 |
| `DA 123:2`, `da 123.2` | A colon or lower case works too |
| `ApM iii.2` | Roman-numbered front pages (marked editorial when not her text) |
| `1MR 45.1`, `3T 296.1`, `1BIO 52.3` | Volume numbers are part of the code |
| `RH, November 21, 1907 par. 3` | A periodical paragraph, as printed |
| `RH Nov. 21, 1907 par. 3` | The same with a short month; “par” with or without the dot |
| `RH Nov 21 1907` | The whole issue |
| `RH, November 21, 1907 par. 2-3` | A range within an issue |
| `ST 1893-01-02 par 1` | A periodical by ISO date |
| `IRI ¶1` | The few works without printed pages are numbered by paragraph |
| `Lt 70, 1891, par. 1` · `Ms 75, 1897, pars. 2-4` | A letter or manuscript paragraph; “Letter” and “Manuscript” work too, and `7LtMs, Lt 70, 1891, par. 1` as the site cites it (see [Letters and Manuscripts](#letters-and-manuscripts) below) |
| `Letter 86, 1906` | The whole letter |
| `PP 317, 320-1; 3T 296` | A Topical-Index style list: several pages and works at once |
| `1846 ORLC, LOM 36.1` · `LOM 36.1` | An Adventist Pioneer paragraph, as the CD-ROM cites it or briefly (see [The Adventist Pioneers](#the-adventist-pioneers) below) |

Separate several references with semicolons. A reference that doesn’t exist comes back as “not found”, so a wrong or misremembered citation shows up at once.

**What a result shows**

```
{AH 21.3} — The Adventist Home (1952) · Chapter 2—Fundamentals of True Homemaking
Clean, Neat, Orderly—Cleanliness, neatness, and order are indispensable ...
   Source: The Signs of the Times, August 5, 1875.
```

- the reference, in braces
- the work, its year and the chapter (for periodicals, the issue date and article title)
- the author, for works not by Ellen White (“White, Arthur L.”, “Foxe, John”)
- the source line, when a compilation names where the paragraph first appeared
- *\[editorial / not EGW text\]* on prefaces, forewords and compilers’ notes

A very long answer stops at about 60,000 characters with a note; ask for a smaller range to continue.

## Reading in context and whole works

Four tools help you read rather than search. Claude chooses among them when you ask in plain words.

| Tool | Ask for | Example |
| --- | --- | --- |
| `egw2_context` | The paragraphs before and after a reference, to read a quotation in its setting. The paragraph asked for is marked ▶. Default 3 each side, up to 40. | “Show SC 57.2 with two paragraphs either side.” |
| `egw2_read` | A work read in order: from a chapter or article heading, from a reference, or from the start. 25 paragraphs at a time, up to 80; each answer ends with how to continue. | “Read the chapter *Faith and Acceptance* in Steps to Christ.” |
| `egw2_outline` | A book’s chapters, or a periodical’s articles, each with the reference it starts at. Filter by year (periodicals) or by words in the heading. | “Which chapter of DA is about Gethsemane?” → Chapter 74, starting {DA 685.1} |
| `egw2_list_works` | Works and their codes, grouped by library and collection; search by title, code or author. | “List the works with *Testimonies* in the title.” → 45 works, from 1T to SpTB16 |

Useful combinations:

- **Find, then read around it:** search for a phrase, then ask for the context of the best hit.
- **Browse a periodical year:** “Outline the Review and Herald for 1888” lists its 49 articles with their first references; then read any one by its title.
- **Find a book’s code:** ask for the list of works matching a title or author (“works by Wylie” lists HOPV1 to HOPV3 and HOW). Codes are the White Estate’s own, as on egwwritings.org.

The original *Testimony for the Church* pamphlets (T01 to T33) are listed under Pamphlets with the title “Testimony for the Church — No. 1” and so on.

## Sources and reprints

Compilations such as *The Adventist Home* and *Child Guidance* end each passage with the place it was first published. The connector keeps that note with the paragraph, so every result from those books shows its source: 15,764 paragraphs carry one.

`egw2_from_source` works the other way round: give it an original and it lists every compilation paragraph drawn from it.

| Ask | Finds |
| --- | --- |
| “Which paragraphs come from *The Ministry of Healing*, page 349?” | {AH 15.1} and {MOL 367.7} |
| “What was reprinted from the Review and Herald of July 9, 1901?” | 8 paragraphs: 3 in AH, 5 in CG |
| “What comes from Signs of the Times, August 5, 1875?” | {AH 21.3}, {CG 171.2}, {CG 563.3} |
| “…only in Child Guidance” | the same search limited to CG |

How it matches:

- **The citation as written comes first.** Punctuation and a leading “The” don’t matter, so “Ministry of Healing 349” finds “The Ministry of Healing, 349.”. August 5, 1875 does not match August 19, 1875.
- **If no source has that exact citation,** it falls back to any source note containing all your words, and says so at the top of the result. That catches citations written differently (“Review Herald 1901 July”), at the cost of some loose matches.

- **Numbers stay whole in the fallback.** “7:14” is volume 7, page 14: it never matches “5:146” or “7:140”.
- **Book codes work.** “7T 14”, “1SM 67” or “MH 349” are read as “Testimonies for the Church 7:14”, “Selected Messages 1:67” and “The Ministry of Healing, 349”.

Sources printed inside the text count too: where a compilation ends a paragraph with its source (“…—Testimonies for the Church 7:14 (1902).”, or “…—Letter 86, 1906, pp. 1, 2, 4” in the Manuscript Releases), that citation is the paragraph’s source.

One limit:
- Reference works and research papers use the same notes for their own footnotes, so their “sources” may be secondary works rather than Ellen White originals.

## Bible passages, word counts and Webster 1828

**Bible passages: `egw2_scripture`**

Finds every paragraph that cites a passage by chapter and verse, such as “Daniel 8:14” (82 paragraphs, starting in *Testimonies* vol. 1). It accepts:

- a verse or range: `John 3:16`, `Rev 14:6-12`
- a whole chapter: `Daniel 8`
- short and Roman forms: `Jn 3:16`, `I John 4:8`

Ask for “oldest first” to see the passage through her life, for “just the references” to get a compact list, or name another library (“in the research documents”). It finds only paragraphs that print the reference; a paragraph that discusses the verse without citing it won’t appear. Her comments in the *SDA Bible Commentary* are the exception: each is found under the verse it comments on (“Genesis 3:15 in the Bible Commentary”). For every page where she comments on a passage, cited or not, use the CD-ROM connector’s Scripture Index (`egw_scripture`).

Citations are indexed the way their author meant them: a page or footnote number printed after a verse doesn’t count as a verse, and a few misprints whose meaning is clear are indexed as meant (Jones’s “Rom. 13:0” is Romans 13:9). The paragraph’s text always stays as printed. [HOW-IT-WORKS.md](HOW-IT-WORKS.md#6-bible-citations-and-webster) lists the rules.

**Word counts: `egw2_count`**

Shows how often a word or phrase occurs, by work and by collection, and by decade on request. *Health reform* as a phrase: 2,087 paragraphs in 182 works, led by *Testimony Studies on Diet and Foods* (276) and *Counsels on Diet and Foods* (237).

Read the decades with care. Periodicals count by issue date, but a compilation counts by its compilation year: most of the 393 hits for the 1920s are compilations of earlier writing. For when she actually wrote about something, limit the count to the periodicals, to the letters and manuscripts (each dated), or to the books published in her lifetime.

**Webster 1828: `egw2_define`**

Gives Noah Webster’s 1828 definition: the sense a word had in her day. *Conversation*, for instance, is first “general course of manners; behavior; deportment”, the sense of Philippians 1:27. You can also search inside definitions (“words defined as *deportment*”).

The White Estate’s EPUB of the dictionary stops at *EXISTENCE*. Built with `webster_from_cdrom.py`, the index has the CD-ROM’s whole dictionary instead; otherwise use the CD-ROM connector’s `egw_define` for words after E.

## Letters and Manuscripts

The `EGW` library includes the White Estate’s 25 bound volumes of *Letters and Manuscripts*: 9,373 letters and manuscripts from 1844 to 1915. egwwritings.org has no EPUB of them, so `ltms2epub.py` makes the EPUBs from the text and references the site itself shows. They are searched with her other writings unless you name a collection.

Each paragraph is cited the way the site cites it, numbered within its document:

| Reference | What it is |
| --- | --- |
| {7LtMs, Lt 70, 1891, par. 1} | Volume 7, Letter 70 of 1891, paragraph 1 |
| {12LtMs, Ms 75, 1897, par. 2} | Volume 12, Manuscript 75 of 1897, paragraph 2 |

You can leave out the volume (“Lt 70, 1891, par. 1”): the year names it. Ask for a whole document with “Letter 86, 1906”. Each result names the document with its addressee or title, place and date (“Lt 70, 1891 — White, W. C. — Petoskey, Michigan — May 1891”). The addressee, place, date and “Copied from …” lines at the head of each document stay in the text without a number, marked editorial, as on the site.

Compilations cite these documents by the pages of the original: “Letter 86, 1906, pp. 1, 2, 4”. The bound volumes number paragraphs instead, so for such a citation `egw2_get` returns the whole document and says why. `egw2_from_source` and `egw2_get` work together here: find where a compilation got a passage, then read the letter it came from. Ask `egw2_from_source` for the document itself (“Manuscript 15, 1906”) and it names the original first, with the editors’ note on where it was published, then the compilation paragraphs that cite it as Manuscript, Ms or MS.

Words she wrote in between the lines are printed in angle brackets, as on the site: “The Lord &lt;has instructed&gt; me”.

Examples:

| Ask | You get |
| --- | --- |
| “Get Lt 70, 1891, par. 1.” | Her letter to W. C. White from Petoskey, Michigan, May 1891, {7LtMs, Lt 70, 1891, par. 1} |
| “Which compilations quote Letter 86, 1906? Then show me the letter.” | 10 paragraphs give it as their source, among them {3SM 36.3} and {10MR 344.2}; the letter is to G. I. Butler, St. Helena, March 8, 1906, 9 paragraphs |
| “Search the letters and manuscripts for *righteousness by faith* as a phrase, oldest first.” | 10 paragraphs, the first in her diary of February 27, 1891, {7LtMs, Ms 21, 1891, par. 31} |
| “Read Lt 70, 1891 in 7LtMs.” | The letter from its heading on |

## Other titles from the site’s text

79 more titles that egwwritings.org shows without an EPUB are made the same way, by `site2epub.py`, and keep the site’s references (`{CR 5.2}`):

| Library | Collection | Titles |
| --- | --- | --- |
| `EGW` | Books, pamphlets, periodicals | *Christian Service*, vol. 2; *Principles for Christian Leaders*; *The Three Angels’ Messages*; *Jesus, Name Above All Names*; *Story of Hope*; *Story of Redemption* (Easy English); *The Conflict* series (*The Attack* … *The Victory*, adaptations in today’s language); T21, T25, PH077; *The Life Boat* |
| `EGW` | Letters and manuscripts | *The Ellen G. White Letters and Manuscripts*, vol. 1, with its annotations |
| `REF` | Counsels for Youth, Adventist Beliefs, reference works | *Counsels for Youth* (11 volumes), *My Journey to Life*, *28 Fundamental Beliefs*, *The Pocket Ellen G. White Dictionary*, two *The Gift of Prophecy* books, the Letters File Index and Manuscript File Index |
| `DOC` · `HIST` | Research documents · historical works | 12 White Estate papers · Josephus, *Antiquities* and *Wars of the Jews*; *The Pilgrim’s Progress* |

The compilations’ notes are kept as each paragraph’s source, so `egw2_from_source` finds them with the other books. Dictionary entries are cited by headword (`{EGWD abstemious.2}`). The site numbers no paragraph of *The Life Boat* or of the two file indexes, so they are searchable but have no references.

Examples:

| Ask | You get |
| --- | --- |
| “Which compilations quote Letter 26, 1900?” | 12 paragraphs, among them {3SM 17.1}, {4MR 16.3} and {PCL 20.3} |
| “Count *anxiety* in Counsels for Youth.” | 215 paragraphs in all 11 volumes, 89 of them in *Counsels on Mental Health* |
| “Search the Letters File Index for Bates.” | 5 entries, each with the letter’s file number and date |
| “Get EGWD abstemious.2.” | The *Pocket Ellen G. White Dictionary*’s entry for “abstemious” |

## The Adventist Pioneers

The `APL` library holds the Words of the Adventist Pioneers from the EGW Research 2008 CD-ROM, converted to EPUB by `apl2epub.py`. Their books, pamphlets and study guides then take the newer, edited text of egwwritings.org’s Adventist Pioneer Library (`aplsite2epub.py`): curly quotes and dashes, Bible books spelled out (“Exodus 24:4, 7” for “Ex.24:4,7”), small corrections. The periodicals stay as the CD-ROM has them. Nine titles come only from the site: *Waggoner on Romans* (WOR), *Daniel and the Revelation* in its 1909 edition (DAR1909, beside the CD-ROM’s 1897 DAR), *The Divine-Human Family* (DHF), *Footprints of Faith* (FF), Butler’s *Leadership* (Ldrshp), *Lessons on Faith* (LOF_ATJ), *The Story of Our Health Message* (SHM), *Passion, Purpose & Power* (PPP) and *Communion With God* (CWG). The library is searched only when you ask for it (“in the pioneers”, “by J. N. Andrews”, “in all libraries”), so Ellen White’s own writings stay the default.

The Pioneers keep the CD-ROM’s references: the year or date, the author’s code, the work code and page.paragraph. The site’s text sits on the same pages and paragraphs, so a reference from the CD-ROM connector finds the same paragraph here.

| Reference | What it is |
| --- | --- |
| {1846 ORLC, LOM 36.1} | O. R. L. Crosier, *The Law of Moses*, 1846, page 36, paragraph 1 |
| {November 6, 1856 UrSe, ARSH 4.1} | Uriah Smith (editor), *Review and Herald*, November 6, 1856, page 4, paragraph 1 |
| {February 1851 JWe, ARSH 41.2} | An issue known only by month |
| {ND JNA, DSD 4.1} | An undated work (ND = no date) |
| {1853 SB, MWM iii.1} | A Roman front page |

You can ask for them that way, or more briefly as “LOM 36.1”. Each result names the author of the paragraph, which matters in the periodicals, where it changes from article to article. A footnote is shown at the end of its paragraph, “\[Note: …\]”. The Pioneer Library’s own dedications and author biographies, and the book indexes the CD-ROM has and the site leaves out, show as “\[no reference\]”.

Examples:

| Ask | You get |
| --- | --- |
| “Search the pioneers for *shut door*, oldest first.” | 326 paragraphs, the first from Samuel Snow’s *Jubilee Standard*, {May 22, 1845 SSSe, JUBST 81.15} |
| “Count *investigative judgment* in Ellen White and the pioneers.” | 321 paragraphs in 93 works; most are the pioneers’ (GCB, J. N. Andrews’ *The Judgment*, Haskell’s books) |
| “List the Pioneer works by Andrews.” | 26 works, from CRBJ to HSFD and JEO |
| “Get 1846 ORLC, LOM 36.1.” | Ellen White’s endorsement of Crosier’s article, as printed in the collection |
| “Get CRBJ 5.2.” | {1865 JNA, CRBJ 5.2}, J. N. Andrews in the site’s text: “The Sealed Book of Daniel Opened” in curly quotes |
| “Get WOR 4.1.” | {1896 EJW, WOR 4.1}, the opening of *Waggoner on Romans*, a title the CD-ROM lacks |

The CD-ROM itself gives the same reference to 4,740 Pioneer paragraphs more than once; asking for such a reference returns each of them. Six codes name both an Ellen White work and a Pioneer work (BTS, GCB, GCDB, PUR, SSW, WLF): their references stay apart (`GCB, April 1, 1895 par. 1` against `January 1896 LTNe, GCB 650.3`), but “in GCB” covers both until you name the library.

## Using it with egw-research and BibleWorks

All three connectors run together in Claude Desktop, so one question can draw on all of them. Say which you want when it matters (“in EGW2”, “in the CD-ROM index”, “in BibleWorks”); otherwise Claude chooses.

| Connector | Tools | Best for |
| --- | --- | --- |
| EGW2 Research | `egw2_…` | Ellen White as published today: current editions and references, post-2008 books, study guides, sources of compilation paragraphs |
| egw-research | `egw_…` | The 2008 CD-ROM: the Topical and Scripture Indexes, the Bibliography, the full Webster 1828, and the Pioneers in the CD-ROM’s own text (with the same references as EGW2) |
| BibleWorks | `bw_…` | The Bible text in its versions, Greek and Hebrew, morphology |

Workflows that use them together:

1. **Check a citation against both editions.** “Get DA 123.2 from EGW2 and from the CD-ROM index and tell me if the text differs.” Most references agree; where the White Estate has re-edited a book, you’ll see it.
2. **Topic study.** Use the CD-ROM’s Topical Index to find the pages (“Topical Index entries for *Sabbath, change of*”), then read them in their current form with EGW2.
3. **Ellen White and the pioneers.** Search a phrase in EGW2 with “in Ellen White and the pioneers, oldest first”, or count it by decade, to see who used it first.
4. **A verse in depth.** Ask BibleWorks for the Greek or Hebrew of a verse, then `egw2_scripture` for where she cites it and the CD-ROM’s Scripture Index for every page where she comments on it.
5. **Trace a reprint.** Find a compilation paragraph’s source with EGW2, then read the original article in full with `egw2_get` (“RH Jul 9 1901”).

A reference from one connector usually works in the other for Ellen White’s books and periodicals. Codes for research documents, reference works and historical works often differ: the CD-ROM’s *The Predictions of the 1856 Vision* is PRVI, EGW2’s is 1856V. When a code isn’t found, ask for the list of works matching the title.

## How references are made, and their limits

The EPUBs carry the printed page breaks, so references are rebuilt the White Estate’s way: a paragraph takes the page it *begins* on, and paragraphs are numbered within each page. A paragraph that runs from page 21 onto page 22 is still 21.n.

| Kind of work | Reference | Example |
| --- | --- | --- |
| Books, pamphlets, Manuscript Releases, biography, reference works, research papers with page numbers | code page.paragraph | {AH 21.3}, {1BIO 52.3}, {MOL 145.2} |
| Front matter | Roman page, marked editorial | {ApM iii.2} |
| Periodicals | code, date par. n, numbered within each issue | {RH, November 21, 1907 par. 3} |
| Letters and manuscripts | volume, document, par. n, numbered within each document | {7LtMs, Lt 70, 1891, par. 1} |
| The few works without page numbers | code ¶n | {IRI ¶1} |
| Dictionary entries | code headword.n | {EGWD abstemious.2} |

**Unnumbered lines.** Some lines carry no paragraph number in the printed reference system, so they show as “(unnumbered line, DA p. 282)”. They are still in the text and searchable:

- centred editorial lines such as “(Concluded.)” or “\[Reported for the Review.\]”
- letter headings (place, date, addressee) and signatures
- the reference printed under a quoted psalm or poem, e.g. “Psalm 92:4, 5.” on DA 282
- the passage line at the head of a devotional reading
- chapter headings that appear in the text, and tables

These can come first in a relevance search, because short lines rank high. Cite the numbered paragraph next to them, not the line itself.

**How accurate are the references?** For the 391 works also in the CD-ROM index, 95.0% of its 269,588 references point to the same paragraph here. The rules were checked against the references printed on egwwritings.org. Most of the remaining differences come from editions, not errors:

- the White Estate has re-edited some books since 2008
- the CD-ROM files *Present Truth* items under the code RH
- a few codes name different works in the two collections: FBM is *The First Battle of Manassas* here but *Fox’s Book of Martyrs* on the CD-ROM; SW is *The Southern Watchman* here

For a reference you will publish, check it on egwwritings.org.

**What is not in the index**

- the Topical Index, the Scripture Index and the Bibliography
- Webster’s 1828 after the letter E, unless built with `webster_from_cdrom.py`
- *IC* and Edersheim’s list of abbreviations, whose EPUBs are empty
- *Christ Our Saviour*, which on the site only points to *The Story of Jesus*, and the titles the site sells or keeps for signed-in users
- the site’s Topical Index: it is made as an EPUB but, being an index, it is not searched as text

Five pamphlets whose EPUBs came out empty were rebuilt from the White Estate’s PDFs: PH045, PH083, PH088, PH141 and PH153. Their references match the CD-ROM index for 138 of 139 paragraphs.

## Keeping it up to date

Everything lives in the project folder (for example `C:\Users\<you>\Projects\egw2-research-mcp-server`). Run these commands from that folder in a terminal.

| File | What it is |
| --- | --- |
| `data\` | The EPUBs (and the five source PDFs), named `en_CODE.epub` as downloaded, the EPUBs made from the site’s text (`en_1LtMs.epub` … `en_25LtMs.epub` and 79 others) with the site’s packages in `data\ltms_json\` and `data\site_json\`, and the Pioneer EPUBs `apl_CODE.epub`, with the site’s Pioneer packages in `data\apl_json\` and the CD-ROM’s EPUBs they replaced in `data\apl_cdrom\` |
| `works.json` | One entry per file: code, title, library, collection, year, author, and `skip` to leave a file out |
| `egw2.sqlite` | The search index the connector reads (about 1.3 GB) |
| `build_index.py` | Builds `egw2.sqlite` from `data\` and `works.json` |
| `server.py` | The connector Claude Desktop runs |
| `pdf2epub.py` | Rebuilds an EPUB from a White Estate PDF |
| `apl2epub.py` | Writes the Pioneer EPUBs from the CD-ROM connector’s index |
| `aplsite2epub.py` | Rebuilds the Pioneer books from the site’s Adventist Pioneer Library, keeping the CD-ROM’s references, and adds nine titles |
| `ltms2epub.py` | Writes the 25 Letters and Manuscripts EPUBs from the site’s packages |
| `site2epub.py` | Writes the site’s other titles without an EPUB from their packages |
| `tests\` | The test suites and the comparison with the CD-ROM index |

**Adding or replacing a book**

1. Download its EPUB from egwwritings.org into `data\`, keeping the name `en_CODE.epub`.
2. A replacement needs nothing else. For a new book, add an entry to `works.json`: copy one of the same kind and change `file`, `code`, `title` and `year`.
3. Rebuild: `python build_index.py --out egw2.sqlite.new` (about 90 seconds).
4. Restart Claude Desktop. The connector swaps in `egw2.sqlite.new` when it starts; the old index stays in use until then.

**A book whose EPUB is empty**

Download its PDF instead and run `python pdf2epub.py --reference ..\egw-research-mcp-server\egw.sqlite data\en_CODE.pdf`, then rebuild. This needs the free Poppler tools (`pdftotext`) on your PATH; Claude can also run it for you. The `--reference` part lets the CD-ROM index settle page turns the PDF leaves unclear.

**The Letters and Manuscripts EPUBs**

They are made from the packages egwwritings.org’s reader downloads: `python ltms2epub.py --download` fetches the 25 packages again (about 50 MB, each checked against the site’s hash) and rewrites the EPUBs in about 15 seconds; without `--download` it uses the packages already in `data\ltms_json\`. Then rebuild as above. If the EPUBs are missing, the index is built without them and the build says so.

The other titles the site shows without an EPUB are made the same way: `python site2epub.py --catalogue --download` reads the site’s list again, fetches the packages into `data\site_json\` and rewrites the EPUBs in about 25 seconds. Then rebuild.

**The Pioneer EPUBs**

They are made from the CD-ROM connector’s index: `python apl2epub.py ..\egw-research-mcp-server\egw.sqlite` (about 15 seconds). Then `python aplsite2epub.py --download` rebuilds the books from the site’s packages (about 57 MB into `data\apl_json\`, each checked against the site’s hash; about two minutes) and moves the CD-ROM’s EPUBs it replaces to `data\apl_cdrom\`. Run both again only if you rebuild the CD-ROM index; run `python aplsite2epub.py --catalogue --download` alone when the site’s Pioneer Library changes. Then rebuild as above. If the Pioneer EPUBs are missing, the index is built without the `APL` library and the build says so.

**Checking a build**

```
python tests\check_index.py       integrity of the index
python tests\test_tools.py        201 checks of every tool
python tests\test_performance.py  worst-case speed
python tests\compare_with_cdrom.py egw2.sqlite ..\egw-research-mcp-server\egw.sqlite
python tests\compare_apl.py ..\egw-research-mcp-server\egw.sqlite   the CD-ROM Pioneers, paragraph by paragraph
python tests\check_aplsite.py     the Pioneers rebuilt from the site’s text
python tests\check_ltms.py        the Letters and Manuscripts EPUBs against the site’s text
python tests\check_site.py        the other EPUBs made from the site’s text
```

Each prints PASS or FAIL lines and ends with the number of failures. After a change to `server.py`, restart Claude Desktop so it loads the new code.

The EPUBs, like the CD-ROM the Pioneer files come from, are licensed for your personal use: keep `data\` and `egw2.sqlite` on your own computer, and don’t share or publish them.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| Claude doesn’t seem to have the EGW2 tools | Quit Claude Desktop from the system tray (right-click the icon, **Quit**) and open it again. Then ask “Using EGW2, what does the index contain?” |
| None of your connectors load after editing the config | The config file has a JSON error, often an extra comma after the last entry. Check `%APPDATA%\Claude\claude_desktop_config.json`. |
| “Index not found” | `egw2.sqlite` is missing from the project folder: rebuild it with `python build_index.py`. |
| “not found” for a reference | Check the code with the list of works; codes for research and reference works can differ from the CD-ROM’s. A page may also start no paragraph (it holds only the end of one). |
| “No work with code …” | The code is misspelt or the book isn’t in the index; ask for the list of works matching its title. |
| “Search syntax problem” | Advanced mode was used with unbalanced brackets or quotes; ask for an ordinary words or phrase search. |
| Too many results | Add a book, collection, library or year range, or switch to phrase mode. |
| A result ends “Output cut at 60000 characters” | Ask for fewer results, a smaller range, or the next page. |
| A rebuilt index isn’t being used | The connector swaps in `egw2.sqlite.new` only when it starts: restart Claude Desktop. |

## Quick reference

| Tool | Use it to | Example request |
| --- | --- | --- |
| `egw2_search` | Find paragraphs by words | “*righteousness by faith* as a phrase, oldest first” |
| `egw2_get` | Get exact text by reference | “AH 21.3; RH Nov 21 1907 par. 3; Lt 70, 1891, par. 1” |
| `egw2_context` | Read around a reference | “SC 57.2 with three paragraphs either side” |
| `egw2_read` | Read a work in order | “read the chapter *Gethsemane* in DA” |
| `egw2_outline` | List chapters or articles | “the Review’s articles in 1888” |
| `egw2_list_works` | Find works and codes | “works by Wylie” |
| `egw2_count` | Count a word or phrase | “*health reform* by decade” |
| `egw2_scripture` | Find paragraphs citing a passage | “Daniel 8:14, references only” |
| `egw2_from_source` | Find reprints of an original | “*Ministry of Healing*, 349” |
| `egw2_define` | Webster 1828 | “define *prevent*” |
| `egw2_about` | Show what the index holds | “what does EGW2 contain?” |

Libraries: `EGW` Ellen White (default) · `BIO` biography · `REF` reference works · `DOC` research documents · `STOR` stories · `SG` study guides · `HIST` historical works · `APL` Adventist Pioneers · `all`.
