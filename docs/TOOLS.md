# Tool reference

The connector has 11 tools, all read-only. They are generated from `server.py`;
the [user guide](USER-GUIDE.md) shows them in use.

Every paragraph comes back with its reference and where it sits: the author
(for works not by Ellen White), the work and year, the chapter or article and
any subheading. Paragraphs of compilations add the source the book prints for
them:

```
{AH 21.3} — The Adventist Home (1952) · Chapter 2—Fundamentals of True Homemaking
Clean, Neat, Orderly—Cleanliness, neatness, and order are indispensable ...
   Source: The Signs of the Times, August 5, 1875.
{1BIO 52.3} — White, Arthur L. · Ellen G. White: The Early Years Volume 1 - 1827-1862 (1985) · ...
{RH, November 21, 1907 par. 3} — The Review and Herald · November 21, 1907 A Call to Consecration · (Reading for Sabbath, December 14)
(unnumbered line, DA p. 282) — The Desire of Ages (1898) · Chapter 29—The Sabbath
{1846 ORLC, LOM 36.1} — Crosier, Owen Russell Loomis · The Law of Moses [Article, February 9, 1846] (1846) · Endorsements ...
```

A line with no paragraph number of its own (a centred editorial line, a letter
heading or signature, the reference under a quoted poem) shows as
`(unnumbered line, CODE p. N)`. Prefaces, forewords and compilers' notes are
tagged `[editorial / not EGW text]` and left out of searches, counts and
Scripture lookups unless `include_editorial` is `true`.

Numbers and true/false values may be given as JSON values or as strings
(`5`, `"5"`, `true`, `"true"`). Results longer than 60,000 characters are cut,
with a note saying how to page on.

## Libraries

| `library` | Contents | Reference form |
|---|---|---|
| `EGW` (default) | Ellen G. White: books, periodicals, pamphlets, Manuscript Releases, letters and manuscripts (25 volumes, 1844–1915), miscellaneous collections | `{DA 123.2}`, `{RH, November 21, 1907 par. 3}`, `{7LtMs, Lt 70, 1891, par. 1}` |
| `BIO` | Biography: A. L. White's six volumes, *Woman of Vision*, *Ellen G. White in Europe*, the *Life Sketches* manuscript | `{1BIO 52.3}` |
| `REF` | Reference works about her ministry, *Counsels for Youth*, *My Journey to Life* | `{MOL 145.2}`, `{CR 5.2}`, `{EGWD abstemious.2}` |
| `DOC` | White Estate research documents | `{1856V 3.1}`, `{IRI ¶1}` |
| `STOR` | Stories about Ellen G. White | `{AOT 12.1}` |
| `SG` | Study guides to her books | `{DA-SG 5.1}` |
| `HIST` | Historical works: D'Aubigné, Edersheim, Foxe, Luther, Wylie, Josephus, Bunyan | `{FBOM 61.3}` |
| `APL` | Words of the Adventist Pioneers (from the EGW Research 2008 CD-ROM, the books in egwwritings.org's newer text), with the CD-ROM's references | `{1846 ORLC, LOM 36.1}`, `{1896 EJW, WOR 4.1}` |

`all` searches every library; several may be comma-separated (`"EGW,BIO"`).
Aliases: `white`, `writings`, `biography`, `reference works`, `documents`,
`stories`, `study guides`, `pioneers`, `historical`.

## Common filters

`egw2_search`, `egw2_count` and `egw2_scripture` accept:

| Parameter | Type | Meaning |
|---|---|---|
| `library` | string | Which writings: EGW = Ellen G. White (default; books, her SDA Bible Commentary comments, periodicals, pamphlets, Manuscript Releases, her letters and manuscripts 1844-1915 (the 25 bound volumes), the original Testimony pamphlets, the annotated Letters and Manuscripts and modern adaptations); BIO = her biography (A. L. White's 6 volumes, Woman of Vision, EGW in Europe); REF = reference works about her ministry (Messenger of the Lord, Her Critics, the Pocket EGW Dictionary, the letters and manuscripts file indexes ...), the White Estate's Adventist Beliefs studies (My Journey to Life) and Counsels for Youth; DOC = White Estate research documents (sanctuary, 1888, tithe, shut door ...); STOR = stories about her; SG = study guides to her books; APL = Words of the Adventist Pioneers (James White, Bates, Andrews, Uriah Smith, Loughborough, Waggoner, Jones and others, with the Review and Herald, Signs and other early periodicals); HIST = Historical Reference Works (D'Aubigne, Edersheim, Foxe, Luther, Wylie); or all. Several may be comma-separated, e.g. "EGW,BIO". When works are given, the default is every library those works belong to. |
| `works` | array of strings | Limit to these work codes, e.g. ["DA","GC","RH"]. |
| `section` | string | Collection within a library: BOOKS, PERIODICALS, PAMPHLETS, MANUSCRIPT RELEASES, LETTERS AND MANUSCRIPTS, MISCELLANEOUS COLLECTIONS (Ellen White); BIOGRAPHY; REFERENCE WORKS, ADVENTIST BELIEFS, COUNSELS FOR YOUTH; RESEARCH DOCUMENTS; STORIES; STUDY GUIDES; HISTORICAL WORKS; and for the pioneers BOOKS, PAMPHLETS, PERIODICALS, LETTERS, SERMONS, STUDY GUIDES. |
| `year_from` | integer | Year of a periodical issue, letter or manuscript, else the work's publication year. |
| `year_to` | integer | Up to this year (periodical issue, letter or manuscript, else the work's publication year). |
| `include_editorial` | boolean | Also search prefaces, forewords and compilers' notes (default false). |

## `egw2_search`

Full-text search of Ellen G. White's writings as published today by the White Estate (egwwritings.org EPUB editions; default) and, with library, her biography, reference works about her ministry, White Estate research documents, stories about her, study guides, the Words of the Adventist Pioneers and the Historical Reference Works. Returns paragraphs with their exact {references}, and the original source of compilation paragraphs.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `query` | string | yes | Words to find. Quote a phrase inside the query; add * for a prefix (sanctif*). |
| `mode` | `all` \| `phrase` \| `any` \| `near` \| `fts` |  | all words (default), exact phrase, any word, words near each other, or raw SQLite FTS5 syntax. |
| `distance` | integer |  | For mode=near: max words apart (default 10). |
| `sort` | `relevance` \| `chronological` \| `canonical` |  | relevance (default); chronological = oldest first by issue date or publication year; canonical = book order. |
| `full_text` | boolean |  | Return whole paragraphs instead of snippets. |
| `limit` | integer |  | 1-100, default 20. |
| `offset` | integer |  | Skip this many results, to page on (default 0). |

Also takes the [common filters](#common-filters).

## `egw2_get`

Get the exact text of paragraphs by reference: 'DA 123.2', 'DA 123.2-4', 'DA 123' (whole page), 'DA 123-125', 'DA 123.2-124.1', '1MR 45.3', 'RH, November 21, 1907 par. 3', 'ST Jan 2 1893' (whole article). Biography as '1BIO 123.4'; research documents and reference works by page too, e.g. 'MOL 145.2'; the few works without page numbers as 'IRI ¶1'; the Pocket EGW Dictionary by headword, 'EGWD abstemious.2'. Adventist Pioneers as the CD-ROM cites them, '1846 ORLC, LOM 36.1' or 'November 6, 1856 UrSe, ARSH 4.1', or simply 'LOM 36.1'. Ellen White's letters and manuscripts as 'Lt 70, 1891, par. 1', 'Ms 75, 1897, pars. 2-4' or 'Lt 70, 1891' (the whole document), with or without the volume ('7LtMs, Lt 70, 1891, par. 1'). Index-style lists such as 'PP 317, 320-3; 3T 296' work too. Separate several refs with ';'. Use this to verify a quotation.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `refs` | string | yes | One or more references separated by ';'. |

## `egw2_context`

Show the paragraphs before and after a reference, to read a quotation in context.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `ref` | string | yes | A reference, e.g. 'SC 57.2' or 'RH, November 21, 1907 par. 2'. |
| `before` | integer |  | Default 3, max 40. |
| `after` | integer |  | Default 3, max 40. |

## `egw2_read`

Read a work in order: from a chapter/article heading, from a reference, or from a paragraph number.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `work` | string | yes | Work code, e.g. DA, GC, 1T, RH. |
| `heading` | string |  | Text contained in the chapter or article heading. |
| `from_ref` | string |  | Start at this reference, e.g. 'SC 57.1'. |
| `start` | integer |  | Paragraph sequence number in the work (default 1). |
| `count` | integer |  | Paragraphs to return, max 80, default 25. |

## `egw2_outline`

List the chapters of a book, or the articles of a periodical, with the reference each starts at.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `work` | string | yes | Work code, e.g. DA or RH. |
| `year` | integer |  | Periodicals: only articles from this year. |
| `contains` | string |  | Only headings containing this text. |
| `limit` | integer |  | Headings to show, default 150. |
| `offset` | integer |  | Skip this many headings, to page on. |

## `egw2_list_works`

List works with their codes, by library: Ellen White's writings, her biography, reference works, research documents, stories, study guides, the Adventist Pioneers and the Historical Reference Works. Search by title, code or author.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `query` | string |  | Text in the title, code or author name. |

Also takes the [common filters](#common-filters).

## `egw2_count`

Count how often a word or phrase occurs, broken down by work, collection and optionally decade. Set library to compare Ellen White with the pioneers, her biography or other libraries. Compilations count under their compilation year, periodicals under the issue date.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `query` | string | yes | Word or phrase to count; same syntax as egw2_search. |
| `mode` | `all` \| `phrase` \| `any` \| `near` \| `fts` |  | As in egw2_search (default all). |
| `distance` | integer |  | For mode=near: max words apart (default 10). |
| `by_decade` | boolean |  | Add a breakdown by decade. |
| `limit` | integer |  | Works to list (default 40). |

Also takes the [common filters](#common-filters).

## `egw2_scripture`

Find the paragraphs that cite a Bible passage by chapter and verse, e.g. 'John 3:16', 'Rev 14:6-12', 'Daniel 8'. Set library for the pioneers, the biography and other libraries.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `reference` | string | yes | A Bible reference: 'John 3:16', 'Jn 3:16', 'I John 4:8', 'Rev 14:6-12', 'Daniel 8' (whole chapter). |
| `sort` | `books_first` \| `chronological` |  | books_first (default): books, then other collections; chronological: oldest first. |
| `full_text` | boolean |  | Whole paragraphs (default true) or just references. |
| `limit` | integer |  | 1-100, default 25. |
| `offset` | integer |  | Skip this many results, to page on. |

Also takes the [common filters](#common-filters).

## `egw2_from_source`

Find the paragraphs of compilations that were drawn from a given original, using the source each paragraph cites, e.g. 'The Ministry of Healing, 349', 'Review and Herald, June 10, 1902', 'Manuscript 12, 1894'. The exact citation is matched first; if none, any source note containing all its words and its numbers as written ('7:14' is volume 7, page 14, never 5:146). Shows where a passage was reprinted. A source printed at the end of the paragraph itself ('...—Testimonies for the Church 7:14 (1902).' or, as in the Bible Commentary, '... (MS 15, 1906).') counts too. A book code with a page, such as '7T 14' or 'MH 349', is read as its title. For a letter or manuscript ('Manuscript 15, 1906', 'Letter 86, 1906, 3') the original in the Letters and Manuscripts volumes is named first, with the editors' note on where it was published, and Manuscript, Ms and MS (Letter, Lt and Ltr) are taken as the same.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `source` | string | yes | Words of the source, e.g. 'Signs of the Times, August 5, 1875'. |
| `full_text` | boolean |  | Whole paragraphs (default true) or just references. |
| `limit` | integer |  | 1-100, default 30. |
| `offset` | integer |  | Skip this many results, to page on. |

Also takes the [common filters](#common-filters).

## `egw2_define`

Define a word from Noah Webster's 1828 American Dictionary, the meaning English words had in Ellen White's day (e.g. 'conversation', 'prevent', 'peculiar'). The whole dictionary when the index was built with webster_from_cdrom.py (egw2_about says which); otherwise the EPUB's letters A to E only.

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `word` | string |  | The word to define. |
| `search` | string |  | Words to find inside definitions (instead of word). |
| `mode` | `all` \| `phrase` \| `any` |  | For search: how words must match (default all). |
| `limit` | integer |  | Entries to show, default 10. |

## `egw2_about`

Describe the local index: libraries, build date and contents.

No parameters.
