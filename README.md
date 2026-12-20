# egw2-research-mcp-server

A local [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server
that lets Claude, or any MCP client, search, read and quote Ellen G. White's
writings from the **EPUB books the Ellen G. White Estate publishes on
[egwwritings.org](https://egwwritings.org)**, together with the **Words of the
Adventist Pioneers** (James White, Joseph Bates, J. N. Andrews, Uriah Smith,
J. N. Loughborough, E. J. Waggoner, A. T. Jones and others, with the Review and
Herald and the other early periodicals), converted to EPUB from your EGW
Research 2008 CD-ROM.

It is the companion of
[egw-research-mcp-server](https://github.com/jgugalde/egw-research-mcp-server),
which is built from the EGW Research 2008 CD-ROM. Its tools are named
`egw2_*`, so both run side by side: use this one for the White Estate's
current editions and references, books published after 2008, study guides and
the sources of compilation paragraphs, and the Pioneers alongside them in one
search; use the CD-ROM connector for the Topical and Scripture Indexes and the
Bibliography.

It runs entirely on your computer and needs nothing beyond the Python standard
library.

> **No text from the books is included in this repository.** You download the
> EPUBs from egwwritings.org, make the Pioneer EPUBs from your own CD-ROM index,
> and build the index yourself, for your personal use. See [Copyright](#copyright).

## What it contains

Built from 655 White Estate EPUBs and 399 Pioneer EPUBs (1,050 works indexed,
953,309 paragraphs):

| Library | Contents | Paragraphs |
|---|---|---|
| `EGW` | Books, her comments in the *SDA Bible Commentary* (vols. 1–7A), 67 periodicals (Review and Herald, Signs of the Times, Youth's Instructor …), pamphlets, the original Testimony pamphlets, Manuscript Releases, miscellaneous collections, modern adaptations | 311,603 |
| `BIO` | A. L. White's six-volume biography, *Woman of Vision*, *Ellen G. White in Europe* | 21,772 |
| `REF` | Reference works about her ministry (*Messenger of the Lord*, *Ellen G. White and Her Critics* …) | 22,081 |
| `DOC` | White Estate research documents | 16,250 |
| `STOR` | Stories about her | 4,337 |
| `SG` | Study guides to 29 of her books | 12,081 |
| `HIST` | D'Aubigné, Edersheim, Foxe, Luther, Wylie | 22,729 |
| `APL` | Words of the Adventist Pioneers: 243 books, 106 pamphlets, 39 periodicals (the *Review and Herald* 1850–1904, Himes's *Signs of the Times* 1840–1845, *The Present Truth*, *The Signs of the Times*, the General Conference Bulletins, *American Sentinel* …), letters, a sermon and study guides | 542,456 |

Searches cover Ellen White's writings unless you name another library, so the
Pioneers appear only when you ask for them (`library: "APL"`, "pioneers", or
`all`).

Plus 120,882 Bible citations (for `egw2_scripture`) and Webster's 1828
Dictionary: the whole dictionary (70,568 entries) when you copy it from the
egw-research index with `python webster_from_cdrom.py
../egw-research-mcp-server/egw.sqlite`, otherwise A to E only (the White
Estate's EPUB ends at EXISTENCE).

## Tools

| Tool | Purpose |
|---|---|
| `egw2_search` | Full-text search: all words, phrase, any word, near, prefix or FTS5 syntax; filter by library, work, collection or year; sort by relevance, date or book order. |
| `egw2_get` | Exact text by reference: `AH 21.3`, `DA 123.2-4`, `DA 123`, `SC 57.2-58.1`, `RH, November 21, 1907 par. 3`, `RH Nov 21 1907`, `IRI ¶1`, Pioneers as the CD-ROM cites them (`1846 ORLC, LOM 36.1`, `November 6, 1856 UrSe, ARSH 4.1-3`) or simply `LOM 36.1`, or index lists such as `PP 317, 320-3; 3T 296`. |
| `egw2_context` | The paragraphs before and after a reference. |
| `egw2_read` | Read a work in order from a heading, a reference or a paragraph number. |
| `egw2_outline` | Chapters of a book, or articles of a periodical, with the reference each starts at. |
| `egw2_list_works` | Works and their codes, by library. |
| `egw2_count` | How often a word or phrase occurs, by work, collection and decade. |
| `egw2_scripture` | Paragraphs that cite a Bible passage by chapter and verse. |
| `egw2_from_source` | Compilation paragraphs drawn from a given original, e.g. `The Ministry of Healing, 349`. |
| `egw2_define` | Webster's 1828 definition of a word. |
| `egw2_about` | What the index contains. |

Every paragraph comes back with its reference, where it sits and, for
compilations, the source the book prints for it:

```
{AH 21.3} — The Adventist Home (1952) · Chapter 2—Fundamentals of True Homemaking
Clean, Neat, Orderly—Cleanliness, neatness, and order are indispensable ...
   Source: The Signs of the Times, August 5, 1875.

{1846 ORLC, LOM 36.1} — Crosier, Owen Russell Loomis · The Law of Moses [Article, February 9, 1846] (1846) · Endorsements ...
I believe the Sanctuary, to be cleansed at the end of the 2300 days ...
```

The Pioneers keep the CD-ROM's references exactly: year or date, the author's
code, the work code and page.paragraph.

## Documentation

- [docs/USER-GUIDE.md](docs/USER-GUIDE.md): how to use the connector, with tested examples
- [docs/QUICK-REFERENCE.md](docs/QUICK-REFERENCE.md): one page of tools, reference formats and options
- [docs/TOOLS.md](docs/TOOLS.md): every tool and parameter
- [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md): how the EPUBs are read, how references are made, and how they were verified
- [data/README.md](data/README.md): getting the EPUBs

## Installation

You need Python 3.9 or later with SQLite FTS5 (every python.org build has it)
and an MCP client such as [Claude Desktop](https://claude.ai/download).

1. **Get the code.**

   ```
   git clone https://github.com/jgugalde/egw2-research-mcp-server.git
   cd egw2-research-mcp-server
   ```

2. **Download the EPUBs** into `data/`, keeping their names (`en_AH.epub`,
   `en_RH.epub` …). The White Estate's full collection, with an EPUB download
   for each book, is at
   [egwwritings.org/allCollection/en](https://egwwritings.org/allCollection/en).
   `works.json` lists the 655 files the index expects;
   [data/README.md](data/README.md) explains.

3. **Make the Pioneer EPUBs** (optional). If you also have
   [egw-research-mcp-server](https://github.com/jgugalde/egw-research-mcp-server)
   built from your EGW Research 2008 CD-ROM, write its 399 Pioneer works into
   `data/` as `apl_CODE.epub` (about 15 seconds, about 100 MB):

   ```
   python apl2epub.py ../egw-research-mcp-server/egw.sqlite
   ```

   Without it the index is built without the `APL` library, and the build says
   so in one line.

4. **Build the index** (about 80 seconds and 1 GB with the Pioneers; about
   40 seconds and 450 MB without):

   ```
   python build_index.py
   ```

   It prints the paragraphs per library and any files it skipped.

5. **Add the server to Claude Desktop.** In `claude_desktop_config.json`
   (on Windows `%APPDATA%\Claude\claude_desktop_config.json`), add inside
   `"mcpServers"`:

   ```json
   "egw2-research": {
     "command": "C:\\Program Files\\Python313\\python.exe",
     "args": ["C:\\Users\\<you>\\Projects\\egw2-research-mcp-server\\server.py"]
   }
   ```

   Use your own Python and project paths. On macOS or Linux, `command` is
   `python3` and `args` the full path to `server.py`.
   [claude_desktop_config.example.json](claude_desktop_config.example.json)
   has the whole file.

6. **Restart Claude Desktop** (quit it from the system tray or menu bar) and
   ask: "Using EGW2, what does the index contain?"

## Updating

- **Add or replace a book:** put its EPUB in `data/`, add an entry to
  `works.json` for a new book, and rebuild. While Claude Desktop is running,
  build to `python build_index.py --out egw2.sqlite.new`; the server swaps it
  in at its next start.
- **A book whose EPUB is empty:** download its PDF and rebuild the EPUB with
  `python pdf2epub.py --reference ../egw-research-mcp-server/egw.sqlite data/en_CODE.pdf`.
  This needs `pdftotext` ([Poppler](https://poppler.freedesktop.org/)). Five
  pamphlets were rebuilt this way.
- **Rebuilt the CD-ROM index?** Run `apl2epub.py` again, then `build_index.py`.

## Tests

```
python tests/check_index.py        # integrity of egw2.sqlite
python tests/test_tools.py         # 145 checks over stdio: protocol, every tool, every reference format
python tests/test_quick.py         # 20 quick end-to-end checks
python tests/test_performance.py   # worst-case timings
python tests/compare_with_cdrom.py egw2.sqlite ../egw-research-mcp-server/egw.sqlite
python tests/compare_apl.py ../egw-research-mcp-server/egw.sqlite   # the Pioneers, paragraph by paragraph
```

Each prints PASS/FAIL lines and exits with the number of failures. The last
compares references with the CD-ROM index: for the 391 works in both, 95.0%
of its 269,588 references point to the same paragraph. Most of the rest are
edition differences ([details](docs/HOW-IT-WORKS.md#10-how-it-was-verified)).
`compare_apl.py` checks that all 542,456 Pioneer paragraphs, with their
references, dates, authors and headings, match the CD-ROM index exactly.

## Project layout

| Path | What it is |
|---|---|
| `server.py` | The MCP server (stdio, standard library only) |
| `build_index.py` | Builds `egw2.sqlite` from `data/` and `works.json` |
| `pdf2epub.py` | Rebuilds an EPUB from a White Estate PDF |
| `apl2epub.py` | Writes the Words of the Adventist Pioneers as EPUBs from the CD-ROM index |
| `works.json` | The catalogue: one entry per EPUB with code, title, library, collection, year, author (1,054 entries, 399 of them Pioneer works) |
| `tests/` | Test suites and the comparison with the CD-ROM index |
| `docs/` | Documentation |
| `data/` | Your EPUBs, and the `apl_*.epub` you make (git-ignored) |
| `egw2.sqlite` | The index you build (git-ignored) |

## Limitations

- No Topical Index, Scripture Index or Bibliography: use
  [egw-research-mcp-server](https://github.com/jgugalde/egw-research-mcp-server).
- The Pioneers come only from the 2008 CD-ROM, so you need that index to
  include them. The CD-ROM itself gives the same reference to 4,818 Pioneer
  paragraphs more than once; `egw2_get` returns every paragraph with that
  reference.
- Six codes belong both to an Ellen White work and to a Pioneer work (BTS,
  GCB, GCDB, PUR, SSW, WLF). Their references stay apart (`GCB, April 1, 1895
  par. 1` against `January 1896 LTNe, GCB 650.3`), but `works: ["GCB"]`
  covers both; add `library` to choose.
- Without `webster_from_cdrom.py`, Webster's 1828 covers A to E only.
- Modern adaptations (*Humble Hero*, *Steps to Jesus* …), condensations
  (*From Eternity Past* …) and devotionals with inclusive wording (*Homeward
  Bound*, *From the Heart* …) say so in brackets after their title, as their
  forewords do. Quote Ellen White from the original book.
- `IC` and Edersheim's list of abbreviations (`LTJML`) are empty on
  egwwritings.org and have no PDF; the Scripture Index EPUB (`EGWSI`) is not
  indexed.
- References follow the White Estate's current editions. Where a book was
  re-edited after 2008 they can differ from the CD-ROM and from older printed
  citations. For a reference you will publish, check it on egwwritings.org.

## Copyright

The writings of Ellen G. White and the EPUB editions are © Ellen G. White
Estate, Inc. The biographies, reference works, research documents, stories and
study guides are © their authors and publishers. The Words of the Adventist
Pioneers collection is © the Adventist Pioneer Library (aplib.org) in its form
and format, and is for your personal use like the CD-ROM it comes from; the
`apl_*.epub` files you make stay in `data/`. Each White Estate EPUB is licensed "for
use solely by you for your own personal use" and does not permit
republication or distribution.

This repository contains only code and the catalogue of codes and titles. It
includes no text, index or EPUB, and none should be committed: `data/` and
`*.sqlite` are git-ignored. Build the index from your own downloads, for your
personal research.

The code is released under the [MIT License](LICENSE).
