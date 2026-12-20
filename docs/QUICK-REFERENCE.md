# Quick reference

## Tools

| Tool | Use it to | Example request |
|---|---|---|
| `egw2_search` | Find paragraphs by words | "*righteousness by faith* as a phrase, oldest first" |
| `egw2_get` | Get exact text by reference | "AH 21.3; RH Nov 21 1907 par. 3; Lt 70, 1891, par. 1" |
| `egw2_context` | Read around a reference | "SC 57.2 with three paragraphs either side" |
| `egw2_read` | Read a work in order | "read the chapter *Gethsemane* in DA" |
| `egw2_outline` | List chapters or articles | "the Review's articles in 1888" |
| `egw2_list_works` | Find works and codes | "works by Wylie", "Pioneer works by Andrews" |
| `egw2_count` | Count a word or phrase | "*health reform* by decade" |
| `egw2_scripture` | Find paragraphs citing a passage | "Daniel 8:14, references only" |
| `egw2_from_source` | Find reprints of an original | "*Ministry of Healing*, 349" |
| `egw2_define` | Webster 1828 | "define *prevent*" |
| `egw2_about` | Show what the index holds | "what does EGW2 contain?" |

## Libraries

`EGW` Ellen White (default) · `BIO` biography · `REF` reference works,
Counsels for Youth, Adventist Beliefs ·
`DOC` research documents · `STOR` stories · `SG` study guides ·
`HIST` historical works · `APL` Adventist Pioneers · `all`

Searches cover `EGW` unless you name a library.

## Reference formats

| Write | Means |
|---|---|
| `AH 21.3` · `{AH 21.3}` · `da 123:2` | One paragraph |
| `AH 21.2-4` | Paragraphs 2–4 of page 21 |
| `AH 21` · `SC 57-58` · `DA 281-3` | A page · pages · index shorthand (281–283) |
| `SC 57.2-58.1` | Across pages |
| `ApM iii.2` | Roman front pages |
| `RH, November 21, 1907 par. 3` · `RH Nov. 21, 1907 par 3` | A periodical paragraph |
| `RH Nov 21 1907` · `ST 1893-01-02 par 1` | A whole issue · an ISO date |
| `IRI ¶1` | Works without page numbers |
| `EGWD abstemious.2` | A dictionary entry, by headword |
| `Lt 70, 1891, par. 1` · `Ms 75, 1897, pars. 2-4` · `7LtMs, Lt 70, 1891, par. 1` | Letters and Manuscripts (the year names the volume) |
| `Letter 86, 1906` · `Letter 86, 1906, 3` | A whole letter · a compilation's page citation (returns the whole letter) |
| `PP 317, 320-1; 3T 296` | Topical-Index style lists |
| `1846 ORLC, LOM 36.1` · `November 6, 1856 UrSe, ARSH 4.1-3` | Adventist Pioneers, as the CD-ROM cites them |
| `LOM 36.1` · `ND JNA, DSD 4.1` | A Pioneer page.paragraph · an undated Pioneer work |

## Search modes

all words (default) · `phrase` · `any` · `near` (with `distance`) · prefix
`sanctif*` · `fts` (SQLite FTS5: `faith NOT works`)

Sort: `relevance` · `chronological` · `canonical` (book order).
Filters: `works`, `section`, `year_from`, `year_to`, `include_editorial`.

## Result tags

| Tag | Means |
|---|---|
| `{AH 21.3}` | The reference to cite |
| `Source: …` | Where a compilation paragraph first appeared |
| `[editorial / not EGW text]` | Preface, foreword or compilers' note |
| `(unnumbered line, DA p. 282)` | A line with no paragraph number of its own |
| `[no reference]` | A Pioneer Library note (dedication, author biography) or a CD-ROM book index |
| `[Note: …]` | A Pioneer book's footnote, at the end of its paragraph |

## Not in this index (use egw-research)

The Topical Index · the Scripture Index · the Bibliography · Webster's 1828
after E, unless the index was built with `webster_from_cdrom.py`.

Books marked in brackets after their title (adaptations, condensations,
inclusive wording) are not her exact words: quote the original.
